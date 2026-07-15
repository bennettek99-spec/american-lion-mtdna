"""Command-line orchestration for the complete modular workflow."""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import logging
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import sys
import time
import uuid

from .acquisition import acquire_all, load_local_records
from .analysis import alignment_diagnostics, align_with_mafft, diversity_rows, distance_rows, haplotype_rows, run_external, variant_rows
from .configuration import DEFAULT_CONFIG, load_config
from .io import ensure_layout, inventory_files, read_fasta, sha256_file, write_csv, write_fasta, write_json
from .models import SequenceRecord
from .qc import confidence_scores, finding_summary, run_qc
from .reporting import write_figures
from .full_report import write_full_reports


def demo_records() -> list[SequenceRecord]:
    """Return clearly labelled synthetic records for an installation smoke test only."""
    return [
        SequenceRecord("DEMO_AL_01", "Panthera atrox", "ATGCCATGCCATGCCATGCC", specimen_id="demo", locality="synthetic", publication="synthetic", taxon_group="american_lion"),
        SequenceRecord("DEMO_AL_02", "Panthera atrox", "ATGCCATGCTATGCCATGCC", specimen_id="demo", locality="synthetic", publication="synthetic", taxon_group="american_lion"),
        SequenceRecord("DEMO_CL_01", "Panthera spelaea", "ATGCCATGCTATGCAATGCC", specimen_id="demo", locality="synthetic", publication="synthetic", taxon_group="cave_lion"),
        SequenceRecord("DEMO_JG_01", "Panthera onca", "ATGTCATGCTATGCAATGCA", specimen_id="demo", locality="synthetic", publication="synthetic", taxon_group="jaguar"),
    ]


def configure_logging(root: Path, verbose: bool) -> logging.Logger:
    """Configure a durable, timestamped pipeline log."""
    logger = logging.getLogger("animal_aadr")
    logger.handlers.clear()
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    for handler in [logging.FileHandler(root / "results/pipeline.log", encoding="utf-8"), logging.StreamHandler()]:
        handler.setFormatter(formatter); logger.addHandler(handler)
    return logger


def software_versions() -> dict:
    """Capture installed Python package versions without requiring every optional package."""
    values = {"python": sys.version.split()[0]}
    for package in ("biopython", "pandas", "numpy", "scipy", "scikit-bio", "matplotlib", "plotly", "geopandas", "networkx", "PyYAML"):
        try:
            values[package] = version(package)
        except PackageNotFoundError:
            values[package] = "not installed"
    return values


def coordinate_rows(root: Path, focal_group: str = "american_lion") -> list[dict]:
    """Read cited specimen coordinates from the accession metadata table."""
    path = root / "data/metadata/ncbi_metadata.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [{"accession": row.get("accession", ""), "specimen_id": row.get("specimen_id", ""),
             "locality": row.get("locality", ""), "latitude": row.get("latitude", ""),
             "longitude": row.get("longitude", ""), "source_url": row.get("source_url", "")}
            for row in rows if row.get("taxon_group") == focal_group and row.get("latitude") and row.get("longitude")]


def clean_generated_outputs(root: Path) -> None:
    """Remove only known pipeline products so failed stages cannot inherit stale success files."""
    patterns = [
        "results/alignments/concatenated.*", "results/alignments/HVR1.*", "results/alignments/ATP8.*",
        "results/phylogeny/american_lion_ml.*", "results/phylogeny/tool_status.json",
        "results/phylogeny/placement_stability.csv", "results/qc/*.csv",
        "results/diversity/*.csv", "results/haplotypes/*.csv", "results/geography/*.csv",
        "results/amino_acids/*.csv", "results/references.csv", "results/run_manifest.json",
        "results/software_versions.json", "results/output_inventory.csv", "figures/*.svg", "reports/report.*",
    ]
    for pattern in patterns:
        for path in root.glob(pattern):
            if path.is_file():
                path.unlink()


def validate_records(records: list[SequenceRecord]) -> None:
    """Reject structural input errors before expensive external tools are launched."""
    if len(records) < 2:
        raise ValueError("At least two sequence records are required")
    accessions = [record.accession for record in records]
    if len(accessions) != len(set(accessions)):
        raise ValueError("Input accessions must be unique")
    invalid = {record.accession: sorted(set(record.sequence.upper()) - set("ACGTRYSWKMBDHVN-"))
               for record in records if set(record.sequence.upper()) - set("ACGTRYSWKMBDHVN-")}
    if invalid:
        raise ValueError(f"Unsupported sequence characters: {invalid}")


def execute(root: Path, config: dict, mode: str, logger: logging.Logger) -> dict:
    """Run all modules in dependency order and return an auditable run summary."""
    started_clock = time.perf_counter()
    started_utc = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    clean_generated_outputs(root)
    if mode == "demo":
        records = demo_records(); write_fasta(records, root / "data/raw/ncbi_all_sequences.fasta")
        write_csv([record.row() for record in records], root / "data/metadata/ncbi_metadata.csv")
        logger.warning("Demo mode used synthetic sequences; none of its outputs are biological results.")
    elif mode == "acquire":
        records = acquire_all(config, root, logger)
    else:
        records = load_local_records(root)
    validate_records(records)
    findings = run_qc(records)
    write_csv([asdict(finding) for finding in findings], root / "results/qc/qc_findings.csv")
    write_csv(confidence_scores(records, findings), root / "results/qc/authentication_audit_scores.csv")
    write_csv(finding_summary(findings), root / "results/qc/qc_summary.csv")
    analyses = config["project"]["analyses"]
    min_overlap = int(analyses.get("min_pairwise_overlap", 1))
    # The legacy 'concatenated' filename is retained for compatibility; it is one whole-mitogenome alignment, not concatenated loci.
    alignment_status = [align_with_mafft(records, root / "results/alignments/concatenated", config["external_tools"].get("mafft", "mafft"))]
    aligned_records = read_fasta(root / "results/alignments/concatenated.fasta")
    for locus in ("HVR1", "ATP8"):
        path = root / f"data/raw/{locus}.fasta"
        if path.exists() and path.stat().st_size:
            locus_records = read_fasta(path)
            alignment_status.append(align_with_mafft(locus_records, root / f"results/alignments/{locus}", config["external_tools"].get("mafft", "mafft")))
            locus_aligned = read_fasta(root / f"results/alignments/{locus}.fasta")
            write_csv(variant_rows(locus_aligned), root / f"results/alignments/{locus}_variants.csv")
            write_csv(haplotype_rows(locus_aligned), root / f"results/haplotypes/{locus}_haplotypes.csv")
            write_csv(diversity_rows(locus_aligned, min_overlap=min(50, min_overlap)), root / f"results/diversity/{locus}_diversity.csv")
    variants = variant_rows(aligned_records)
    diagnostics = alignment_diagnostics(aligned_records)
    write_csv(variants, root / "results/alignments/variant_table.csv")
    write_csv(haplotype_rows(aligned_records), root / "results/haplotypes/haplotype_frequencies.csv")
    write_csv(diversity_rows(aligned_records, min_overlap=min_overlap), root / "results/diversity/diversity_summary.csv")
    write_csv(distance_rows(aligned_records, min_overlap=min_overlap), root / "results/diversity/pairwise_distances.csv")
    write_csv([{"accession": record.accession, "organism": record.organism, "publication": record.publication,
                "source_url": record.source_url or f"https://www.ncbi.nlm.nih.gov/nuccore/{record.accession}"} for record in records],
              root / "results/references.csv")
    write_csv(coordinate_rows(root), root / "results/geography/specimen_coordinates.csv")
    write_csv([], root / "results/amino_acids/atp8_translation.csv")
    if (alignment_status[0].get("status") == "completed" and diagnostics["parsimony_informative_sites"] >= int(analyses.get("min_informative_sites", 4))):
        seed = str(analyses.get("random_seed", 20260714))
        ml = run_external([config["external_tools"].get("iqtree", "iqtree2"), "-s", "../alignments/concatenated.phy", "-m", "MFP", "-B", str(analyses["bootstrap_replicates"]), "-seed", seed, "-ninit", "20", "-ntop", "5", "-nstop", "20", "-T", str(analyses.get("threads", 1)), "--prefix", "american_lion_ml", "--redo"],
                          root / "results/phylogeny", expected_outputs=("american_lion_ml.contree", "american_lion_ml.iqtree", "american_lion_ml.treefile"))
        ml["random_seed"] = int(seed)
    else:
        ml = {"tool": config["external_tools"].get("iqtree", "iqtree2"), "status": "skipped",
              "reason": "A completed inferred alignment and the configured minimum informative sites are required"}
    phylogeny = [ml,
        {"tool": config["external_tools"].get("beast", "beast"), "status": "skipped", "reason": "requires curated BEAST XML with defensible calibrations"},
        {"method": "neighbor_joining", "status": "skipped", "reason": "pairwise distances exported for reviewed downstream analysis"},
        {"method": "maximum_parsimony", "status": "skipped", "reason": "requires a selected inference engine and character treatment"}]
    write_json(phylogeny, root / "results/phylogeny/tool_status.json")
    write_json(alignment_status, root / "results/alignments/tool_status.json")
    stability = [{"dataset": name, "status": "completed" if name == "whole_mtdna" and ml.get("status") == "completed" else "not run",
                  "reason": "primary whole-mitogenome ML topology" if name == "whole_mtdna" else "curated homologous input and a prespecified comparison are required"}
                 for name in ["HVR1", "ATP8", "whole_mtdna", "coding_region", "transversions_only"]]
    write_csv(stability, root / "results/phylogeny/placement_stability.csv")
    write_figures(records, len(variants), root)
    ended_utc = datetime.now(timezone.utc)
    summary = {"run_id": run_id, "mode": mode, "records": len(records),
               "american_lion_records": sum(r.taxon_group == "american_lion" for r in records),
               "qc_findings": len(findings), "qc_errors": sum(f.severity == "error" for f in findings),
               "alignment_sites": diagnostics["sites"], "variable_alignment_columns": diagnostics["variable_sites"],
               "parsimony_informative_sites": diagnostics["parsimony_informative_sites"],
               "alignment_missing_fraction": diagnostics["missing_fraction"],
               "duration_seconds": round(time.perf_counter() - started_clock, 3),
               "python": sys.version.split()[0], "platform": platform.platform()}
    input_path = root / "data/raw/whole_mtdna.fasta"
    config_path = root / "config/pipeline.yaml"
    manifest = {**summary, "started_at_utc": started_utc.isoformat(), "finished_at_utc": ended_utc.isoformat(),
                "random_seed": analyses.get("random_seed", 20260714),
                "input_fasta": input_path.relative_to(root).as_posix() if input_path.exists() else "synthetic demo records",
                "input_sha256": sha256_file(input_path) if input_path.exists() else None,
                "config_sha256": sha256_file(config_path) if config_path.exists() else None,
                "alignment_status": alignment_status, "phylogeny_status": phylogeny}
    write_json(manifest, root / "results/run_manifest.json")
    write_json(software_versions(), root / "results/software_versions.json")
    write_full_reports(root, summary)
    write_csv(inventory_files(root), root / "results/output_inventory.csv")
    return summary


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, initialise the project layout, and run the selected data mode."""
    parser = argparse.ArgumentParser(description="Animal AADR American lion mtDNA pipeline")
    parser.add_argument("--mode", choices=["analyse", "acquire", "demo"], default="analyse", help="analyse staged data (default), retrieve NCBI data, or run synthetic smoke test")
    parser.add_argument("--config", type=Path, default=Path("config/pipeline.yaml"))
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    project_root = Path(__file__).resolve().parents[1]
    # Demo mode is deliberately sandboxed so a smoke test cannot replace production inputs or reports.
    root = project_root / "demo_output" if args.mode == "demo" else project_root
    ensure_layout(root)
    logger = configure_logging(root, args.verbose)
    try:
        # The smoke test deliberately works in a bare Python environment; live and
        # staged production runs read the versioned YAML configuration.
        config = DEFAULT_CONFIG if args.mode == "demo" else load_config(project_root / args.config)
        summary = execute(root, config, args.mode, logger)
    except Exception as exc:
        logger.exception("Pipeline failed: %s", exc)
        return 2
    logger.info("Pipeline complete: %s", summary)
    return 0
