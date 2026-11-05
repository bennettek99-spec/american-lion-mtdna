"""Transparent QC checks; flags are never silently corrected."""
from __future__ import annotations

from collections import defaultdict
from .models import Finding, SequenceRecord

IUPAC = set("ACGTRYSWKMBDHVN-")
COMPLEMENT = str.maketrans("ACGTRYSWKMBDHVN", "TGCAYRSWMKVHDBN")


def reverse_complement(sequence: str) -> str:
    """Return a DNA reverse complement, retaining IUPAC ambiguity symbols."""
    return sequence.upper().translate(COMPLEMENT)[::-1]


def run_qc(records: list[SequenceRecord]) -> list[Finding]:
    """Flag ambiguity, duplicates, short sequences, metadata gaps, and orientation hints."""
    findings: list[Finding] = []
    seen: defaultdict[str, list[str]] = defaultdict(list)
    accession_counts: defaultdict[str, int] = defaultdict(int)
    for record in records:
        sequence = record.sequence.upper()
        accession_counts[record.accession] += 1
        if not sequence:
            findings.append(Finding(record.accession, "length", "error", "Empty sequence"))
            continue
        invalid = set(sequence) - IUPAC
        ambiguous = sum(base not in "ACGT" for base in sequence)
        if invalid:
            findings.append(Finding(record.accession, "alphabet", "error", f"Unsupported bases: {''.join(sorted(invalid))}"))
        if ambiguous:
            findings.append(Finding(record.accession, "ambiguity", "warning", f"{ambiguous}/{len(sequence)} non-ACGT positions", ambiguous / max(1, len(sequence))))
        if len(sequence) < 50:
            findings.append(Finding(record.accession, "length", "warning", f"Very short sequence ({len(sequence)} bp)"))
        if not record.specimen_id:
            findings.append(Finding(record.accession, "metadata", "warning", "No specimen identifier supplied"))
        if not record.locality:
            findings.append(Finding(record.accession, "metadata", "warning", "No locality supplied"))
        if not record.publication:
            findings.append(Finding(record.accession, "metadata", "warning", "No publication citation extracted"))
        # A low-complexity orientation warning is an explicit prompt for manual inspection,
        # not a claim that the sequence is reversed.
        if sequence == reverse_complement(sequence):
            findings.append(Finding(record.accession, "orientation", "warning", "Self reverse-complementary; orientation cannot be inferred"))
        seen[sequence].append(record.accession)
    findings.extend(shared_voucher_findings(records))
    for accession, count in accession_counts.items():
        if count > 1:
            findings.append(Finding(accession, "accession", "error", f"Accession appears {count} times; identifiers must be unique"))
    for sequence, accessions in seen.items():
        if len(accessions) > 1:
            for accession in accessions:
                findings.append(Finding(accession, "duplicate", "warning", f"Exact duplicate of {', '.join(a for a in accessions if a != accession)}"))
    return findings


def normalise_voucher(value: str) -> str:
    """Canonicalise a specimen voucher so 'KU 38992' and 'ku38992' compare equal."""
    return "".join(character for character in value.upper() if character.isalnum())


def voucher_groups(records: list[SequenceRecord]) -> dict[str, list[SequenceRecord]]:
    """Group records whose archive specimen identifiers normalise to the same voucher."""
    grouped: defaultdict[str, list[SequenceRecord]] = defaultdict(list)
    for record in records:
        key = normalise_voucher(record.specimen_id or "")
        if key:
            grouped[key].append(record)
    return {key: members for key, members in grouped.items() if len(members) > 1}


def shared_voucher_findings(records: list[SequenceRecord]) -> list[Finding]:
    """Warn when two accessions cite one specimen voucher: possibly one animal counted twice."""
    findings = []
    for members in voucher_groups(records).values():
        for record in members:
            others = ", ".join(other.accession for other in members if other is not record)
            findings.append(Finding(record.accession, "specimen", "warning",
                                    f"Shares specimen voucher '{record.specimen_id}' with {others}; "
                                    "may be the same individual (pseudoreplication risk)"))
    return findings


def one_record_per_voucher(records: list[SequenceRecord]) -> list[SequenceRecord]:
    """Keep the most complete record per shared voucher, for pseudoreplication sensitivity checks."""
    dropped = set()
    for members in voucher_groups(records).values():
        def completeness(item: SequenceRecord) -> tuple[int, str]:
            return (sum(base in "ACGT" for base in item.sequence.upper()), item.accession)
        keep = max(members, key=completeness)
        dropped.update(member.accession for member in members if member is not keep)
    return [record for record in records if record.accession not in dropped]


def confidence_scores(records: list[SequenceRecord], findings: list[Finding]) -> list[dict]:
    """Calculate a heuristic audit score, not an ancient-DNA authentication result."""
    grouped: defaultdict[str, list[Finding]] = defaultdict(list)
    for finding in findings:
        grouped[finding.accession].append(finding)
    rows = []
    for record in records:
        score = 1.0
        reasons = []
        for finding in grouped[record.accession]:
            penalty = {"error": .50, "warning": .12}.get(finding.severity, 0)
            score -= penalty
            reasons.append(finding.category)
        rows.append({"accession": record.accession, "audit_confidence_score": round(max(0, score), 2),
                     "flag_categories": ";".join(sorted(set(reasons))),
                     "interpretation": "metadata/sequence consistency score only; not molecular damage authentication"})
    return rows


def finding_summary(findings: list[Finding]) -> list[dict]:
    """Aggregate QC findings for reports and automated run gates."""
    counts: defaultdict[tuple[str, str], int] = defaultdict(int)
    for finding in findings:
        counts[(finding.category, finding.severity)] += 1
    return [{"category": category, "severity": severity, "count": count}
            for (category, severity), count in sorted(counts.items())]
