"""Small, dependency-light IO helpers used by all stages."""
from __future__ import annotations

import csv
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Iterable

from .models import SequenceRecord


def ensure_layout(root: Path) -> None:
    """Create the standard module directories, safely and idempotently."""
    for relative in [
        "data/raw", "data/processed", "data/metadata", "results/alignments",
        "results/phylogeny", "results/haplotypes", "results/diversity",
        "results/geography", "results/amino_acids", "results/qc", "figures",
        "reports", "docs", "notebooks",
    ]:
        (root / relative).mkdir(parents=True, exist_ok=True)


def write_fasta(records: Iterable[SequenceRecord], path: Path) -> None:
    """Write source-labelled sequences in simple wrapped FASTA format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with _atomic_text_writer(path, newline="\n") as handle:
        for record in records:
            header = f">{record.accession}|{record.taxon_group}|{record.organism}".replace(" ", "_")
            handle.write(header + "\n")
            for start in range(0, len(record.sequence), 80):
                handle.write(record.sequence[start:start + 80] + "\n")


def read_fasta(path: Path) -> list[SequenceRecord]:
    """Read pipeline FASTA into minimal sequence records."""
    records, header, chunks = [], "", []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if line.startswith(">"):
            if not line[1:].strip():
                raise ValueError(f"Empty FASTA header at {path}:{line_number}")
            if header:
                records.append(_fasta_record(header, "".join(chunks)))
            header, chunks = line[1:], []
        elif line:
            if not header:
                raise ValueError(f"Sequence data precedes the first FASTA header at {path}:{line_number}")
            chunks.append(line)
    if header:
        records.append(_fasta_record(header, "".join(chunks)))
    return records


def _fasta_record(header: str, sequence: str) -> SequenceRecord:
    """Parse the pipeline's FASTA header without assuming any external library."""
    parts = header.split("|")
    accession = parts[0].strip()
    if not accession:
        raise ValueError("FASTA accession cannot be empty")
    if not sequence:
        raise ValueError(f"FASTA record {accession!r} has no sequence")
    return SequenceRecord(accession=accession, taxon_group=parts[1] if len(parts) > 1 else "unknown",
                          organism=(parts[2] if len(parts) > 2 else "unknown").replace("_", " "),
                          sequence=sequence.upper())


class _atomic_text_writer:
    """Context manager that replaces a text file only after a complete write."""

    def __init__(self, path: Path, newline: str | None = None):
        self.path = path
        self.newline = newline
        self.handle = None
        self.temp_path = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent)
        os.close(descriptor)
        self.temp_path = Path(name)
        self.handle = self.temp_path.open("w", encoding="utf-8", newline=self.newline)
        return self.handle

    def __exit__(self, exc_type, exc, traceback):
        if self.handle:
            self.handle.close()
        if exc_type is None:
            self.temp_path.replace(self.path)
        elif self.temp_path and self.temp_path.exists():
            self.temp_path.unlink()
        return False


def write_csv(rows: list[dict], path: Path) -> None:
    """Write a list of mappings as UTF-8 CSV, including a valid empty result."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row)) or ["status"]
    with _atomic_text_writer(path, newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(value: object, path: Path) -> None:
    """Write stable, human-readable JSON for provenance and machines."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with _atomic_text_writer(path, newline="\n") as handle:
        handle.write(json.dumps(value, indent=2, sort_keys=True) + "\n")


def sha256_file(path: Path) -> str:
    """Return a streaming SHA-256 digest for an auditable input or output."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inventory_files(root: Path, directories: tuple[str, ...] = ("results", "figures")) -> list[dict]:
    """Inventory generated files without hashing transient logs while they are open."""
    rows = []
    for directory in directories:
        base = root / directory
        if not base.exists():
            continue
        for path in sorted(item for item in base.rglob("*")
                           if item.is_file() and item.name not in {".gitkeep", "output_inventory.csv", "pipeline.log"}
                           and "validation" not in item.name):
            rows.append({"path": path.relative_to(root).as_posix(), "bytes": path.stat().st_size,
                         "sha256": sha256_file(path)})
    return rows
