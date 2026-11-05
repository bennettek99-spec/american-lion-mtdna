"""One flat, citable dictionary of headline results, computed only from run products.

Downstream documents (compiled PDF, field guide, prospectus) read
``results/key_results.json`` instead of hard-coding numbers, so a rerun on new
data or software can never leave a stale figure in a report.
"""
from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
import re

from .figures import clade_support


def _csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _float(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def collect_facts(root: Path) -> dict:
    """Assemble headline numbers from the files a pipeline run wrote under ``root``."""
    metadata = _csv(root / "data/metadata/ncbi_metadata.csv")
    manifest = _json(root / "results/run_manifest.json", {})
    versions = _json(root / "results/software_versions.json", {})
    alignment_status = _json(root / "results/alignments/tool_status.json", [])
    phylogeny_status = _json(root / "results/phylogeny/tool_status.json", [{}])
    variants = _csv(root / "results/alignments/variant_table.csv")
    diversity = _csv(root / "results/diversity/diversity_summary.csv")
    divergence = _csv(root / "results/diversity/group_divergence.csv")
    near = _csv(root / "results/diversity/near_identical_pairs.csv")
    qc = _csv(root / "results/qc/qc_findings.csv")
    coordinates = _csv(root / "results/geography/specimen_coordinates.csv")
    cds = _csv(root / "results/amino_acids/cds_translation_check.csv")
    iqtree_text = (root / "results/phylogeny/american_lion_ml.iqtree").read_text(encoding="utf-8", errors="replace") \
        if (root / "results/phylogeny/american_lion_ml.iqtree").exists() else ""
    log_path = root / "results/phylogeny/american_lion_ml.log"
    iqtree_log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    newick_path = root / "results/phylogeny/american_lion_ml.contree"
    newick = newick_path.read_text(encoding="utf-8").strip() if newick_path.exists() else ""

    whole = [row for row in metadata if int(row.get("sequence_length") or 0) >= 10_000]
    fragments = [row for row in metadata if int(row.get("sequence_length") or 0) < 10_000]
    groups = Counter(row["taxon_group"] for row in whole)
    focal_fragments = Counter("HVR1" if "control region" in row.get("definition", "") else (row.get("gene") or "other")
                              for row in fragments if row.get("taxon_group") == "american_lion")

    def match(pattern: str) -> str:
        found = re.search(pattern, iqtree_text)
        return found.group(1) if found else ""

    ml = phylogeny_status[0] if phylogeny_status else {}
    whole_alignment = next((item for item in alignment_status if item.get("dataset", "whole_mtdna") == "whole_mtdna"), {})
    focal = next((row for row in diversity if row.get("group") == "american_lion"), {})
    per_voucher = next((row for row in diversity if row.get("group") == "american_lion_one_per_voucher"), {})
    locus = {name: (_csv(root / f"results/diversity/{name}_diversity.csv") or [{}])[0] for name in ("HVR1", "ATP8")}

    def pair(a: str, b: str) -> dict:
        return next((row for row in divergence if {row["group_a"], row["group_b"]} == {a, b}), {})

    snp = sum(row.get("event_type") == "snp" for row in variants)
    indel = sum(row.get("event_type") == "indel" for row in variants)
    ambiguity = sorted(((row["accession"], _float(row.get("score"), 0.0), row["message"].split(" ")[0]) for row in qc if row.get("category") == "ambiguity"),
                       key=lambda item: -item[1])
    group_by_accession = {row["accession"]: row["taxon_group"] for row in metadata}
    clades = {}
    if newick:
        for group in ("american_lion", "cave_lion"):
            clades[group] = clade_support(newick, {row["accession"] for row in whole if row["taxon_group"] == group})
        modern = {row["accession"] for row in whole if row["taxon_group"] in ("african_lion", "asiatic_lion")}
        clades["african_asiatic_lion"] = clade_support(newick, modern)
    localities = Counter((row.get("locality") or "unknown", row.get("latitude"), row.get("longitude"))
                         for row in coordinates if row.get("taxon_group", "american_lion") == "american_lion")
    shared = sorted({row["message"].split("'")[1] for row in qc if row.get("category") == "specimen" and "'" in row.get("message", "")})
    cds_checked = [row for row in cds if row.get("genbank_translation_available") == "True"]
    return {
        "run_id": manifest.get("run_id"), "run_mode": manifest.get("mode"), "finished_at_utc": manifest.get("finished_at_utc"),
        "alignment_status": whole_alignment.get("status"), "phylogeny_status": ml.get("status"),
        "archive_records_total": len(metadata), "whole_mitogenomes": len(whole),
        "american_lion_records_total": sum(row.get("taxon_group") == "american_lion" for row in metadata),
        "american_lion_mitogenomes": groups.get("american_lion", 0),
        "american_lion_hvr1_fragments": focal_fragments.get("HVR1", 0), "american_lion_atp8_fragments": focal_fragments.get("ATP8", 0),
        "cave_lion_mitogenomes": groups.get("cave_lion", 0),
        "other_panthera_mitogenomes": sum(count for group, count in groups.items() if group not in ("american_lion", "cave_lion")),
        "comparison_groups": sorted(group for group in groups if group != "american_lion"),
        "alignment_sites": manifest.get("alignment_sites"), "variable_columns": manifest.get("variable_alignment_columns"),
        "parsimony_informative_sites": manifest.get("parsimony_informative_sites"),
        "singleton_sites": (manifest.get("variable_alignment_columns") or 0) - (manifest.get("parsimony_informative_sites") or 0),
        "snp_columns": snp, "indel_columns": indel,
        "transition_pairs": sum(int(row.get("transition_pairs") or 0) for row in variants),
        "transversion_pairs": sum(int(row.get("transversion_pairs") or 0) for row in variants),
        "alignment_missing_fraction": manifest.get("alignment_missing_fraction"),
        "mafft_version": versions.get("mafft", ""), "iqtree_version": match(r"IQ-TREE (?:multicore version )?([0-9][0-9.]+)") or versions.get("iqtree", ""),
        "best_model_bic": match(r"Best-fit model according to BIC:\s*(\S+)"),
        "log_likelihood": match(r"Log-likelihood of the tree:\s*([-0-9.]+)"),
        "tree_length": match(r"Total tree length \(sum of branch lengths\):\s*([0-9.]+)"),
        "ufboot_replicates": int(re.search(r"-B\s+(\d+)", ml.get("command", "")).group(1)) if re.search(r"-B\s+(\d+)", ml.get("command", "")) else None,
        "iqtree_threads": int(re.search(r"-T\s+(\d+)", ml.get("command", "")).group(1)) if re.search(r"-T\s+(\d+)", ml.get("command", "")) else None,
        "random_seed": ml.get("random_seed"), "display_rooting": ml.get("display_rooting", ""),
        "composition_test_failures": re.findall(r"^\s*\d+\s+(\S+)\s+[0-9.]+%\s+failed", iqtree_log, re.M),
        "american_lion_pi": _float(focal.get("nucleotide_diversity_p_distance")),
        "american_lion_pi_complete_deletion": _float(focal.get("nucleotide_diversity_complete_deletion")),
        "american_lion_complete_deletion_sites": int(focal.get("complete_deletion_sites") or 0),
        "american_lion_haplotypes_exact": int(focal.get("n_haplotypes") or 0),
        "american_lion_haplotypes_complete_deletion": int(focal.get("n_haplotypes_complete_deletion") or 0),
        "american_lion_haplotype_diversity_complete_deletion": _float(focal.get("haplotype_diversity_complete_deletion")),
        "american_lion_pi_one_per_voucher": _float(per_voucher.get("nucleotide_diversity_p_distance")),
        "hvr1": {"n": int(locus["HVR1"].get("n_sequences") or 0), "haplotypes": int(locus["HVR1"].get("n_haplotypes") or 0),
                 "hd": _float(locus["HVR1"].get("haplotype_diversity")), "pi": _float(locus["HVR1"].get("nucleotide_diversity_p_distance"))},
        "atp8": {"n": int(locus["ATP8"].get("n_sequences") or 0), "haplotypes": int(locus["ATP8"].get("n_haplotypes") or 0),
                 "hd": _float(locus["ATP8"].get("haplotype_diversity")), "pi": _float(locus["ATP8"].get("nucleotide_diversity_p_distance"))},
        "dxy_american_cave": _float(pair("american_lion", "cave_lion").get("mean_dxy_p_distance")),
        "da_american_cave": _float(pair("american_lion", "cave_lion").get("net_divergence_da")),
        "dxy_american_african": _float(pair("american_lion", "african_lion").get("mean_dxy_p_distance")),
        "cave_lion_pi": _float(pair("american_lion", "cave_lion").get("within_b_p_distance") if pair("american_lion", "cave_lion").get("group_b") == "cave_lion" else pair("american_lion", "cave_lion").get("within_a_p_distance")),
        "clades": clades,
        "shared_vouchers": shared,
        "near_identical_pairs": [{key: row[key] for key in ("accession_a", "accession_b", "differences", "comparable_sites", "same_voucher")} for row in near],
        "qc_counts": dict(Counter(f"{row['category']}_{row['severity']}" for row in qc)),
        "qc_total": len(qc),
        "most_ambiguous": [{"accession": accession, "group": group_by_accession.get(accession, ""), "fraction": fraction, "count": count}
                           for accession, fraction, count in ambiguity[:6]],
        "american_lion_localities": [{"locality": name, "latitude": lat, "longitude": lon, "n": n}
                                     for (name, lat, lon), n in localities.most_common()],
        "american_lion_georeferenced": sum(localities.values()),
        "cds_checked": len(cds_checked), "cds_matching": sum(row.get("matches_genbank_translation") == "True" for row in cds_checked),
    }


def write_facts(root: Path) -> dict:
    facts = collect_facts(root)
    path = root / "results/key_results.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(facts, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return facts
