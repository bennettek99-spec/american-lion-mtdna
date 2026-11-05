"""Typed records shared by Animal AADR modules."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class SequenceRecord:
    """A sequence and auditable metadata retrieved from a source archive."""

    accession: str
    organism: str
    sequence: str
    definition: str = ""
    specimen_id: str = ""
    locality: str = ""
    publication: str = ""
    gene: str = ""
    radiocarbon_age_yr_bp: str = ""
    latitude: str = ""
    longitude: str = ""
    source_url: str = ""
    taxon_group: str = ""
    pubmed: str = ""
    tissue_type: str = ""
    collection_date: str = ""
    topology: str = ""

    def row(self) -> dict[str, Any]:
        """Return a serializable metadata row without the nucleotide sequence."""
        value = asdict(self)
        value["sequence_length"] = len(self.sequence)
        value.pop("sequence")
        return value


@dataclass
class Finding:
    """A machine-readable QC or analytical finding."""

    accession: str
    category: str
    severity: str
    message: str
    score: float | None = None
