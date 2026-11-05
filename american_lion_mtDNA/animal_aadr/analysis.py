"""Alignment-independent summaries plus wrappers for external phylogenetic tools."""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import re
import shutil
import subprocess
import time

from .io import write_fasta
from .models import SequenceRecord


def normalise_alignment(records: list[SequenceRecord]) -> list[SequenceRecord]:
    """Pad staged homologous fragments to a shared length; never call this a de novo alignment."""
    if not records:
        return []
    width = max(len(record.sequence) for record in records)
    return [SequenceRecord(**{**record.__dict__, "sequence": record.sequence.ljust(width, "-")}) for record in records]


def alignment_diagnostics(records: list[SequenceRecord]) -> dict:
    """Summarise alignment completeness and information content."""
    aligned = normalise_alignment(records)
    if not aligned:
        return {"sequences": 0, "sites": 0, "variable_sites": 0, "parsimony_informative_sites": 0,
                "missing_fraction": None}
    width = len(aligned[0].sequence)
    variable = informative = missing = 0
    for column in zip(*(record.sequence for record in aligned)):
        counts = Counter(base for base in column if base in "ACGT")
        missing += sum(base not in "ACGT" for base in column)
        variable += len(counts) > 1
        informative += sum(count >= 2 for count in counts.values()) >= 2
    return {"sequences": len(aligned), "sites": width, "variable_sites": variable,
            "parsimony_informative_sites": informative,
            "missing_fraction": round(missing / (len(aligned) * width), 6) if width else None}


def validate_alignment(records: list[SequenceRecord], expected_accessions: set[str] | None = None) -> dict:
    """Fail fast on empty, ragged, duplicated, or unexpectedly altered alignments."""
    if not records:
        raise ValueError("Alignment contains no records")
    accessions = [record.accession for record in records]
    if len(accessions) != len(set(accessions)):
        duplicates = sorted({value for value in accessions if accessions.count(value) > 1})
        raise ValueError(f"Alignment contains duplicate accessions: {', '.join(duplicates)}")
    widths = {len(record.sequence) for record in records}
    if len(widths) != 1 or 0 in widths:
        raise ValueError(f"Alignment is empty or ragged; observed widths: {sorted(widths)}")
    if expected_accessions is not None and set(accessions) != expected_accessions:
        missing = sorted(expected_accessions - set(accessions))
        extra = sorted(set(accessions) - expected_accessions)
        raise ValueError(f"Alignment record mismatch; missing={missing}, extra={extra}")
    return alignment_diagnostics(records)


def _safe_identifier(value: str) -> str:
    """Create a stable relaxed-PHYLIP/NEXUS identifier without truncation."""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", value)


def write_alignment_formats(records: list[SequenceRecord], output: Path) -> None:
    """Write aligned FASTA, PHYLIP, and NEXUS representations for downstream tools."""
    aligned = normalise_alignment(records)
    write_fasta(aligned, output.with_suffix(".fasta"))
    if not aligned:
        return
    validate_alignment(aligned)
    width = len(aligned[0].sequence)
    identifiers = [_safe_identifier(record.accession) for record in aligned]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Sanitised sequence identifiers are not unique")
    with output.with_suffix(".phy").open("w", encoding="utf-8") as handle:
        handle.write(f"{len(aligned)} {width}\n")
        for identifier, record in zip(identifiers, aligned):
            handle.write(f"{identifier} {record.sequence}\n")
    with output.with_suffix(".nex").open("w", encoding="utf-8") as handle:
        handle.write("#NEXUS\nBEGIN DATA;\n")
        handle.write(f"DIMENSIONS NTAX={len(aligned)} NCHAR={width};\nFORMAT DATATYPE=DNA GAP=- MISSING=?;\nMATRIX\n")
        for identifier, record in zip(identifiers, aligned):
            handle.write(f"{identifier} {record.sequence}\n")
        handle.write(";\nEND;\n")


def _resolve_executable(executable: str | None) -> str | None:
    """Accept an already-resolved path, or look a bare name up on PATH."""
    if not executable:
        return None
    if Path(executable).is_file():
        return executable
    return shutil.which(executable)


def align_with_mafft(records: list[SequenceRecord], output: Path, executable: str | None, threads: int = 1) -> dict:
    """Use MAFFT when installed; otherwise emit a labelled positional-padding fallback.

    The fallback is useful for smoke tests and equally sized pre-aligned fragments,
    but the returned status makes clear it is not a substitute for MAFFT.
    """
    input_path = output.with_suffix(".input.fasta")
    if not records:
        raise ValueError(f"Cannot align empty dataset {output.stem}")
    accessions = [record.accession for record in records]
    if len(accessions) != len(set(accessions)):
        raise ValueError(f"Input dataset {output.stem} contains duplicate accessions")
    write_fasta(records, input_path)
    resolved = _resolve_executable(executable)
    executable = executable or "mafft"
    if not resolved:
        write_alignment_formats(records, output)
        diagnostics = validate_alignment(normalise_alignment(records), set(accessions))
        return {"tool": executable, "status": "fallback", "reason": "MAFFT not found; outputs are right-padded positional records, not an inferred alignment",
                "alignment": diagnostics}
    output_fasta = output.with_suffix(".fasta")
    if output_fasta.exists():
        output_fasta.unlink()
    thread_arguments = ["--thread", str(threads)] if threads and threads > 1 else []
    arguments = [resolved, *thread_arguments, "--out", str(output_fasta), "--auto", str(input_path)]
    started = time.perf_counter()
    if Path(resolved).suffix.lower() in {".bat", ".cmd"}:
        thread_text = f" --thread {threads}" if thread_arguments else ""
        command_text = f'call "{resolved}"{thread_text} --out "{output_fasta}" --auto "{input_path}"'
        command = command_text
        completed = subprocess.run(command_text, shell=True, text=True, capture_output=True, check=False)
    else:
        command = arguments
        completed = subprocess.run(arguments, text=True, capture_output=True, check=False)
    (output.parent / f"{output.stem}_mafft.stderr.log").write_text(completed.stderr, encoding="utf-8")
    duration = round(time.perf_counter() - started, 3)
    if completed.returncode != 0:
        write_alignment_formats(records, output)
        diagnostics = validate_alignment(normalise_alignment(records), set(accessions))
        return {"tool": executable, "status": "fallback", "reason": f"MAFFT exited {completed.returncode}; see stderr log",
                "duration_seconds": duration, "alignment": diagnostics}
    if not output_fasta.exists() and completed.stdout.strip().startswith(">"):
        output_fasta.write_text(completed.stdout, encoding="utf-8")
    if not output_fasta.exists():
        write_alignment_formats(records, output)
        diagnostics = validate_alignment(normalise_alignment(records), set(accessions))
        return {"tool": executable, "status": "fallback", "reason": "MAFFT did not create an alignment file; see stderr log",
                "duration_seconds": duration, "alignment": diagnostics}
    from .io import read_fasta
    aligned = read_fasta(output_fasta)
    diagnostics = validate_alignment(aligned, set(accessions))
    write_alignment_formats(aligned, output)
    return {"tool": executable, "status": "completed", "command": command if isinstance(command, str) else " ".join(command),
            "duration_seconds": duration, "alignment": diagnostics}


def pairwise_metrics(a: str, b: str) -> dict:
    """Count comparable sites and substitution classes for a sequence pair."""
    comparable = differences = transitions = transversions = 0
    transition_pairs = {frozenset(("A", "G")), frozenset(("C", "T"))}
    for left, right in zip(a, b):
        if left not in "ACGT" or right not in "ACGT":
            continue
        comparable += 1
        if left == right:
            continue
        differences += 1
        if frozenset((left, right)) in transition_pairs:
            transitions += 1
        else:
            transversions += 1
    return {"comparable_sites": comparable, "differences": differences, "transitions": transitions,
            "transversions": transversions,
            "p_distance": differences / comparable if comparable else None,
            "transversion_p_distance": transversions / comparable if comparable else None}


def pairwise_distance(a: str, b: str, transversions_only: bool = False) -> float | None:
    """Return p-distance across comparable A/C/G/T bases, or None if none overlap."""
    metrics = pairwise_metrics(a, b)
    return metrics["transversion_p_distance" if transversions_only else "p_distance"]


def variant_rows(records: list[SequenceRecord]) -> list[dict]:
    """Identify SNP and indel columns in an aligned dataset with per-position counts."""
    aligned = normalise_alignment(records)
    rows = []
    if not aligned:
        return rows
    for index, bases in enumerate(zip(*(record.sequence for record in aligned)), 1):
        counts = Counter(bases)
        calls = {base for base in counts if base in "ACGT"}
        if len(calls) > 1 or "-" in counts and len(counts) > 1:
            substitutions = [a + ">" + b for a, b in combinations(sorted(calls), 2)]
            transitions = sum(1 for event in substitutions if event in {"A>G", "C>T"})
            canonical_total = sum(counts[base] for base in calls)
            sorted_counts = sorted((counts[base] for base in calls), reverse=True)
            rows.append({"position_aligned": index, "alleles": ";".join(sorted(counts)), "counts": ";".join(f"{b}:{n}" for b, n in sorted(counts.items())),
                         "event_type": "indel" if "-" in counts else "snp", "transition_pairs": transitions,
                         "transversion_pairs": len(substitutions) - transitions,
                         "canonical_calls": canonical_total, "missing_or_gap_calls": len(bases) - canonical_total,
                         "minor_allele_frequency": round(sorted_counts[1] / canonical_total, 6) if len(sorted_counts) > 1 and canonical_total else "",
                         "parsimony_informative": sum(counts[base] >= 2 for base in calls) >= 2})
    return rows


def complete_deletion_columns(sequences: list[str]) -> list[int]:
    """Return alignment columns where every sequence has an unambiguous A/C/G/T call."""
    if not sequences:
        return []
    width = min(len(sequence) for sequence in sequences)
    return [index for index in range(width) if all(sequence[index] in "ACGT" for sequence in sequences)]


def complete_deletion_haplotypes(records: list[SequenceRecord]) -> tuple[dict[str, str], list[int]]:
    """Map each accession to its sequence over complete-deletion columns.

    Exact-string haplotypes treat a gap or N as a difference, so two identical
    genomes with different missing-data patterns look distinct. Restricting the
    comparison to columns that every sequence covers removes that artefact.
    """
    columns = complete_deletion_columns([record.sequence for record in records])
    return {record.accession: "".join(record.sequence[index] for index in columns) for record in records}, columns


def _haplotype_diversity(keys: list[str]) -> float:
    n = len(keys)
    if n < 2:
        return 0.0
    counts = Counter(keys)
    return n / (n - 1) * (1 - sum((count / n) ** 2 for count in counts.values()))


def diversity_rows(records: list[SequenceRecord], focal_group: str = "american_lion", min_overlap: int = 1,
                   label: str | None = None) -> list[dict]:
    """Calculate descriptive haplotype and nucleotide diversity for the focal group.

    Two missing-data treatments are reported side by side: pairwise deletion
    (each pair uses every column both sequences cover) and complete deletion
    (only columns every focal sequence covers). Their agreement is a direct
    check that missing data are not driving the result.
    """
    focal = [record for record in records if record.taxon_group == focal_group]
    sequences = [record.sequence for record in focal]
    n = len(sequences)
    metrics = [pairwise_metrics(a, b) for a, b in combinations(sequences, 2)]
    usable = [item for item in metrics if item["comparable_sites"] >= min_overlap]
    overlaps = [item["comparable_sites"] for item in usable]
    keys, columns = complete_deletion_haplotypes(focal)
    complete = list(keys.values())
    segregating = sum(len({sequence[i] for sequence in complete}) > 1 for i in range(len(columns)))
    differences = [sum(x != y for x, y in zip(a, b)) for a, b in combinations(complete, 2)]
    mean_k = sum(differences) / len(differences) if differences else None
    harmonic = sum(1 / i for i in range(1, n)) if n > 1 else 0
    return [{"group": label or focal_group, "n_sequences": n, "n_haplotypes": len(set(sequences)),
             "haplotype_diversity": round(_haplotype_diversity(sequences), 6),
             "nucleotide_diversity_p_distance": round(sum(item["p_distance"] for item in usable) / len(usable), 6) if usable else "",
             "usable_pairs": len(usable), "minimum_pairwise_overlap": min(overlaps) if overlaps else "",
             "mean_pairwise_overlap": round(sum(overlaps) / len(overlaps), 1) if overlaps else "",
             "complete_deletion_sites": len(columns), "segregating_sites_complete_deletion": segregating,
             "n_haplotypes_complete_deletion": len(set(complete)),
             "haplotype_diversity_complete_deletion": round(_haplotype_diversity(complete), 6),
             "mean_pairwise_differences_complete_deletion": round(mean_k, 3) if mean_k is not None else "",
             "nucleotide_diversity_complete_deletion": round(mean_k / len(columns), 6) if mean_k is not None and columns else "",
             "watterson_theta_per_site": round(segregating / harmonic / len(columns), 6) if harmonic and columns else "",
             "tajimas_d": "not estimated: fragment lengths/sample size may be unsuitable; use a validated population-genetic method after review"}]


def haplotype_rows(records: list[SequenceRecord], focal_group: str = "american_lion", method: str = "exact") -> list[dict]:
    """Assign stable local haplotype identifiers and observed frequencies.

    ``method="exact"`` groups identical aligned strings (gaps and Ns included);
    ``method="complete_deletion"`` groups sequences identical at every column all focal sequences cover.
    """
    focal = [record for record in records if record.taxon_group == focal_group]
    if method == "complete_deletion":
        keys, columns = complete_deletion_haplotypes(focal)
    elif method == "exact":
        keys, columns = {record.accession: record.sequence for record in focal}, None
    else:
        raise ValueError(f"Unknown haplotype method {method!r}")
    grouped: defaultdict[str, list[SequenceRecord]] = defaultdict(list)
    for record in focal:
        grouped[keys[record.accession]].append(record)
    prefix = "ALH" if method == "exact" else "ALC"
    return [{"haplotype": f"{prefix}{index:03d}", "frequency": len(group), "accessions": ";".join(x.accession for x in group),
             "sequence_length": len(sequence) if columns is None else len(columns), "method": method}
            for index, (sequence, group) in enumerate(sorted(grouped.items()), 1)]


def distance_rows(records: list[SequenceRecord], min_overlap: int = 1) -> list[dict]:
    """Build a long-form pairwise distance table suitable for matrix conversion and plotting."""
    rows = []
    for left, right in combinations(records, 2):
        metrics = pairwise_metrics(left.sequence, right.sequence)
        rows.append({"accession_a": left.accession, "accession_b": right.accession, "group_a": left.taxon_group, "group_b": right.taxon_group,
                     **metrics, "passes_minimum_overlap": metrics["comparable_sites"] >= min_overlap})
    return rows


def run_external(command: list[str], destination: Path, expected_outputs: tuple[str, ...] = ()) -> dict:
    """Run an optional external program and record an auditable skip/failure/success status."""
    executable = command[0]
    resolved = _resolve_executable(executable)
    if not resolved:
        return {"tool": executable, "status": "skipped", "reason": "not found on PATH", "command": " ".join(command)}
    resolved_command = [resolved, *command[1:]]
    started = time.perf_counter()
    completed = subprocess.run(resolved_command, cwd=destination, text=True, capture_output=True, check=False)
    duration = round(time.perf_counter() - started, 3)
    safe_name = Path(executable).stem
    (destination / f"{safe_name}_stdout.log").write_text(completed.stdout, encoding="utf-8")
    (destination / f"{safe_name}_stderr.log").write_text(completed.stderr, encoding="utf-8")
    missing_outputs = [name for name in expected_outputs if not (destination / name).exists()]
    status = "completed" if completed.returncode == 0 and not missing_outputs else "failed"
    return {"tool": executable, "status": status, "return_code": completed.returncode, "duration_seconds": duration,
            "missing_expected_outputs": missing_outputs, "command": " ".join(resolved_command)}
