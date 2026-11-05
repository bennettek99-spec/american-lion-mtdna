"""Command-line orchestration for the complete modular workflow."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone
import logging
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import sys
import time
import uuid

from .acquisition import acquire_all, apply_specimen_overrides, load_local_records
from .analysis import alignment_diagnostics, align_with_mafft, diversity_rows, distance_rows, haplotype_rows, run_external, variant_rows
from .configuration import DEFAULT_CONFIG, load_config
from .extended import (cds_translation_rows, feature_track, group_divergence_rows, minimum_spanning_network,
                       near_identical_pairs, protein_alignment_rows, sliding_window_rows)
from .io import ensure_layout, inventory_files, read_fasta, sha256_file, write_csv, write_fasta, write_json
from .models import SequenceRecord
from .qc import confidence_scores, finding_summary, one_record_per_voucher, run_qc
from .reporting import write_figures
from .full_report import write_full_reports
from .facts import write_facts
from .figures import root_for_display
from .tools import resolve_tool, tool_version

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def demo_records() -> list[SequenceRecord]:
    """Return clearly labelled synthetic records for an installation smoke test only."""
    return [
        SequenceRecord("DEMO_AL_01", "Panthera atrox", "ATGCCATGCCATGCCATGCC", specimen_id="demo-1", locality="synthetic", publication="synthetic", taxon_group="american_lion"),
        SequenceRecord("DEMO_AL_02", "Panthera atrox", "ATGCCATGCTATGCCATGCC", specimen_id="demo-2", locality="synthetic", publication="synthetic", taxon_group="american_lion"),
        SequenceRecord("DEMO_CL_01", "Panthera spelaea", "ATGCCATGCTATGCAATGCC", specimen_id="demo-3", locality="synthetic", publication="synthetic", taxon_group="cave_lion"),
        SequenceRecord("DEMO_JG_01", "Panthera onca", "ATGTCATGCTATGCAATGCA", specimen_id="demo-4", locality="synthetic", publication="synthetic", taxon_group="jaguar"),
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


def software_versions(tools: dict | None = None) -> dict:
    """Capture Python, package, and external-tool versions without requiring optional packages."""
    values = {"python": sys.version.split()[0]}
    for package in ("PyYAML", "reportlab", "python-docx", "Pillow"):
        try:
            values[package] = version(package)
        except PackageNotFoundError:
            values[package] = "not installed"
    for key, info in (tools or {}).items():
        values[key] = tool_version(key, info.get("resolved"))
    return values


def coordinate_rows(records: list[SequenceRecord], groups: tuple[str, ...] | None = None) -> list[dict]:
    """Return archive-cited specimen coordinates (GenBank lat_lon or cited overrides)."""
    return [{"accession": record.accession, "taxon_group": record.taxon_group, "specimen_id": record.specimen_id,
             "locality": record.locality, "latitude": record.latitude, "longitude": record.longitude,
             "source_url": record.source_url}
            for record in records if record.latitude and record.longitude and (groups is None or record.taxon_group in groups)]


def clean_generated_outputs(root: Path) -> None:
    """Remove only known pipeline products so failed stages cannot inherit stale success files."""
    patterns = [
        "results/alignments/concatenated.*", "results/alignments/HVR1.*", "results/alignments/ATP8.*",
        "results/phylogeny/american_lion_ml.*", "results/phylogeny/tool_status.json",
        "results/phylogeny/placement_stability.csv", "results/qc/*.csv",
        "results/diversity/*.csv", "results/haplotypes/*.csv", "results/geography/*.csv",
        "results/amino_acids/*.csv", "results/haplotypes/*.json", "results/references.csv", "results/run_manifest.json",
        "results/software_versions.json", "results/output_inventory.csv", "results/key_results.json", "figures/*.svg", "reports/report.*",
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


def resolve_tools(config: dict, project_root: Path) -> dict:
    """Resolve every configured external program once, recording how each was found."""
    configured = config.get("external_tools", {})
    return {key: resolve_tool(key, configured.get(key), [project_root]) for key in ("mafft", "iqtree", "beast", "raxml")}


def execute(root: Path, config: dict, mode: str, logger: logging.Logger, project_root: Path = PROJECT_ROOT) -> dict:
    """Run all modules in dependency order and return an auditable run summary."""
    started_clock = time.perf_counter()
    started_utc = datetime.now(timezone.utc)
    run_id = str(uuid.uuid4())
    clean_generated_outputs(root)
    tools = resolve_tools(config, project_root)
    for key, info in tools.items():
        logger.info("Tool %s: %s", key, info["resolved"] or "not found (configured: %s)" % (info["configured"],))
    analyses = config["project"]["analyses"]
    threads = int(analyses.get("threads", 1))
    if mode == "demo":
        records = demo_records(); write_fasta(records, root / "data/raw/ncbi_all_sequences.fasta")
        write_csv([record.row() for record in records], root / "data/metadata/ncbi_metadata.csv")
        logger.warning("Demo mode used synthetic sequences; none of its outputs are biological results.")
    elif mode == "acquire":
        records = acquire_all(config, root, logger)
    else:
        records = load_local_records(root)
    overrides: list[dict] = []
    if mode != "demo":
        records, overrides = apply_specimen_overrides(records, project_root / "config/specimen_overrides.csv", logger)
    write_csv(overrides, root / "results/qc/metadata_overrides.csv")
    validate_records(records)
    findings = run_qc(records)
    write_csv([asdict(finding) for finding in findings], root / "results/qc/qc_findings.csv")
    write_csv(confidence_scores(records, findings), root / "results/qc/authentication_audit_scores.csv")
    write_csv(finding_summary(findings), root / "results/qc/qc_summary.csv")
    min_overlap = int(analyses.get("min_pairwise_overlap", 1))
    mafft = tools["mafft"]["resolved"]
    # The legacy 'concatenated' filename is retained for compatibility; it is one whole-mitogenome alignment, not concatenated loci.
    alignment_status = [align_with_mafft(records, root / "results/alignments/concatenated", mafft, threads)]
    alignment_status[0]["dataset"] = "whole_mtdna"
    aligned_records = read_fasta(root / "results/alignments/concatenated.fasta")
    # Restore archive metadata on aligned records (MAFFT output headers carry only accession/group/organism).
    by_accession = {record.accession: record for record in records}
    aligned_records = [replace(by_accession[record.accession], sequence=record.sequence) if record.accession in by_accession else record
                       for record in aligned_records]
    inferred = alignment_status[0].get("status") == "completed"
    fragment_records: list[SequenceRecord] = []
    for locus in ("HVR1", "ATP8"):
        path = root / f"data/raw/{locus}.fasta"
        if path.exists() and path.stat().st_size:
            locus_records = read_fasta(path)
            fragment_records.extend(locus_records)
            alignment_status.append({**align_with_mafft(locus_records, root / f"results/alignments/{locus}", mafft, threads), "dataset": locus})
            locus_aligned = read_fasta(root / f"results/alignments/{locus}.fasta")
            write_csv(variant_rows(locus_aligned), root / f"results/alignments/{locus}_variants.csv")
            write_csv(haplotype_rows(locus_aligned), root / f"results/haplotypes/{locus}_haplotypes.csv")
            write_csv(diversity_rows(locus_aligned, min_overlap=min(50, min_overlap)), root / f"results/diversity/{locus}_diversity.csv")
    variants = variant_rows(aligned_records)
    diagnostics = alignment_diagnostics(aligned_records)
    write_csv(variants, root / "results/alignments/variant_table.csv")
    write_csv(haplotype_rows(aligned_records), root / "results/haplotypes/haplotype_frequencies.csv")
    write_csv(haplotype_rows(aligned_records, method="complete_deletion"), root / "results/haplotypes/haplotypes_complete_deletion.csv")
    # Sensitivity row: shared specimen vouchers collapsed to one record each (pseudoreplication check).
    deduplicated = one_record_per_voucher(aligned_records)
    diversity = diversity_rows(aligned_records, min_overlap=min_overlap)
    if len(deduplicated) != len(aligned_records):
        diversity += diversity_rows(deduplicated, min_overlap=min_overlap, label="american_lion_one_per_voucher")
    write_csv(diversity, root / "results/diversity/diversity_summary.csv")
    distances = distance_rows(aligned_records, min_overlap=min_overlap)
    write_csv(distances, root / "results/diversity/pairwise_distances.csv")
    write_csv(near_identical_pairs(aligned_records), root / "results/diversity/near_identical_pairs.csv")
    divergence = group_divergence_rows(aligned_records, min_overlap=min_overlap) if inferred else []
    write_csv(divergence, root / "results/diversity/group_divergence.csv")
    network = minimum_spanning_network(aligned_records) if inferred else {}
    if network:
        write_json(network, root / "results/haplotypes/haplotype_network.json")
        write_csv(network["edges"], root / "results/haplotypes/haplotype_network_edges.csv")
    window_settings = analyses.get("sliding_window", {})
    features = _json_file(root / "data/metadata/genbank_features.json", {})
    reference_accession = window_settings.get("reference_accession") or next(
        (record.accession for record in aligned_records if record.taxon_group == "american_lion" and record.topology == "circular"),
        next((record.accession for record in aligned_records if record.taxon_group == "american_lion"), None))
    windows = sliding_window_rows(aligned_records, reference_accession=reference_accession,
                                  window=int(window_settings.get("window", 300)), step=int(window_settings.get("step", 100))) if inferred else []
    write_csv(windows, root / "results/diversity/sliding_window.csv")
    reference_record = next((record for record in aligned_records if record.accession == reference_accession), None)
    track = feature_track(features, replace(reference_record, sequence=reference_record.sequence.replace("-", ""))) if reference_record else []
    raw_sequences = {record.accession: record for record in read_fasta(root / "data/raw/ncbi_all_sequences.fasta")}
    translatable = [raw_sequences[accession] for accession in features if accession in raw_sequences]
    cds_rows = cds_translation_rows(translatable, features)
    write_csv(cds_rows, root / "results/amino_acids/cds_translation_check.csv")
    protein_rows = protein_alignment_rows(cds_rows, "ATP8", reference_accession=analyses.get("protein_reference_accession") or reference_accession)
    write_csv(protein_rows, root / "results/amino_acids/atp8_translation.csv")
    write_csv([{"accession": record.accession, "organism": record.organism, "publication": record.publication, "pubmed": record.pubmed,
                "source_url": record.source_url or f"https://www.ncbi.nlm.nih.gov/nuccore/{record.accession}"} for record in records],
              root / "results/references.csv")
    coordinates = coordinate_rows(records, ("american_lion", "cave_lion"))
    write_csv(coordinates, root / "results/geography/specimen_coordinates.csv")
    iqtree = tools["iqtree"]["resolved"] or tools["iqtree"]["configured"] or "iqtree2"
    if inferred and diagnostics["parsimony_informative_sites"] >= int(analyses.get("min_informative_sites", 4)):
        seed = str(analyses.get("random_seed", 20260714))
        command = [iqtree, "-s", "../alignments/concatenated.phy", "-m", "MFP", "-B", str(analyses["bootstrap_replicates"]), "-seed", seed,
                   "-ninit", "20", "-ntop", "5", "-nstop", "20", "-T", str(threads), "--prefix", "american_lion_ml", "--redo"]
        ml = run_external(command, root / "results/phylogeny",
                          expected_outputs=("american_lion_ml.contree", "american_lion_ml.iqtree", "american_lion_ml.treefile"))
        ml["random_seed"] = int(seed)
    else:
        ml = {"tool": iqtree, "status": "skipped",
              "reason": "A completed inferred alignment and the configured minimum informative sites are required"}
    phylogeny = [ml,
        {"tool": tools["beast"]["resolved"] or "beast", "status": "skipped", "reason": "requires curated BEAST XML with defensible calibrations"},
        {"method": "neighbor_joining", "status": "skipped", "reason": "pairwise distances exported for reviewed downstream analysis"},
        {"method": "maximum_parsimony", "status": "skipped", "reason": "requires a selected inference engine and character treatment"}]
    write_json(alignment_status, root / "results/alignments/tool_status.json")
    stability = [{"dataset": name, "status": "completed" if name == "whole_mtdna" and ml.get("status") == "completed" else "not run",
                  "reason": "primary whole-mitogenome ML topology" if name == "whole_mtdna" else "curated homologous input and a prespecified comparison are required"}
                 for name in ["HVR1", "ATP8", "whole_mtdna", "coding_region", "transversions_only"]]
    write_csv(stability, root / "results/phylogeny/placement_stability.csv")
    tree_path = root / "results/phylogeny/american_lion_ml.contree"
    display_newick, rooting_note = "", ""
    if ml.get("status") == "completed" and tree_path.exists():
        outgroup_sets = [(group.replace("_", " "), {record.accession for record in aligned_records if record.taxon_group == group})
                         for group in analyses.get("outgroup_groups", [])]
        display_newick, rooting_note = root_for_display(tree_path.read_text(encoding="utf-8").strip(), [item for item in outgroup_sets if item[1]])
        (root / "results/phylogeny/american_lion_ml.display_rooted.nwk").write_text(display_newick + "\n", encoding="utf-8")
        ml["display_rooting"] = rooting_note
    write_json(phylogeny, root / "results/phylogeny/tool_status.json")
    products = {"newick": display_newick, "rooting_note": rooting_note,
                "distance_rows": distances, "network": network, "window_rows": windows, "feature_track": track,
                "coordinates": coordinates, "protein_rows": protein_rows, "inferred_alignment": inferred}
    produced_figures = write_figures(root, aligned_records, products)
    ended_utc = datetime.now(timezone.utc)
    focal_diversity = diversity[0]
    american_cave = next((row for row in divergence if {row["group_a"], row["group_b"]} == {"american_lion", "cave_lion"}), {})
    cds_checked = [row for row in cds_rows if row["genbank_translation_available"]]
    summary = {"run_id": run_id, "mode": mode, "records": len(records),
               "american_lion_records": sum(r.taxon_group == "american_lion" for r in records),
               "fragment_records": len(fragment_records),
               "qc_findings": len(findings), "qc_errors": sum(f.severity == "error" for f in findings),
               "shared_voucher_records": sum(f.category == "specimen" for f in findings),
               "alignment_status": alignment_status[0].get("status"), "phylogeny_status": ml.get("status"),
               "alignment_sites": diagnostics["sites"], "variable_alignment_columns": diagnostics["variable_sites"],
               "parsimony_informative_sites": diagnostics["parsimony_informative_sites"],
               "alignment_missing_fraction": diagnostics["missing_fraction"],
               "american_lion_haplotypes_complete_deletion": focal_diversity.get("n_haplotypes_complete_deletion"),
               "american_lion_complete_deletion_sites": focal_diversity.get("complete_deletion_sites"),
               "american_lion_nucleotide_diversity": focal_diversity.get("nucleotide_diversity_p_distance"),
               "american_vs_cave_lion_dxy": american_cave.get("mean_dxy_p_distance", ""),
               "cds_translations_checked": len(cds_checked),
               "cds_translations_matching_genbank": sum(row["matches_genbank_translation"] is True for row in cds_checked),
               "figures_with_data": len(produced_figures),
               "duration_seconds": round(time.perf_counter() - started_clock, 3),
               "python": sys.version.split()[0], "platform": platform.platform()}
    input_path = root / "data/raw/whole_mtdna.fasta"
    config_path = project_root / "config/pipeline.yaml"
    manifest = {**summary, "started_at_utc": started_utc.isoformat(), "finished_at_utc": ended_utc.isoformat(),
                "random_seed": analyses.get("random_seed", 20260714),
                "input_fasta": input_path.relative_to(root).as_posix() if input_path.exists() else "synthetic demo records",
                "input_sha256": sha256_file(input_path) if input_path.exists() else None,
                "config_sha256": sha256_file(config_path) if config_path.exists() and mode != "demo" else None,
                "tools": tools, "metadata_overrides_applied": len(overrides),
                "alignment_status": alignment_status, "phylogeny_status": phylogeny, "figures_with_data": produced_figures}
    write_json(manifest, root / "results/run_manifest.json")
    write_json(software_versions(tools), root / "results/software_versions.json")
    write_full_reports(root, summary)
    write_facts(root)
    write_csv(inventory_files(root), root / "results/output_inventory.csv")
    return summary


def _json_file(path: Path, default):
    import json
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, initialise the project layout, and run the selected data mode."""
    parser = argparse.ArgumentParser(description="Animal AADR American lion mtDNA pipeline")
    parser.add_argument("--mode", choices=["analyse", "acquire", "demo"], default="analyse", help="analyse staged data (default), retrieve NCBI data, or run synthetic smoke test")
    parser.add_argument("--config", type=Path, default=Path("config/pipeline.yaml"))
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)
    project_root = PROJECT_ROOT
    # Demo mode is deliberately sandboxed so a smoke test cannot replace production inputs or reports.
    root = project_root / "demo_output" if args.mode == "demo" else project_root
    ensure_layout(root)
    logger = configure_logging(root, args.verbose)
    try:
        # The smoke test deliberately works in a bare Python environment; live and
        # staged production runs read the versioned YAML configuration.
        config = DEFAULT_CONFIG if args.mode == "demo" else load_config(project_root / args.config)
        summary = execute(root, config, args.mode, logger, project_root)
    except Exception as exc:
        logger.exception("Pipeline failed: %s", exc)
        return 2
    logger.info("Pipeline complete: %s", summary)
    return 0
