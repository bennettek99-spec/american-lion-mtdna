"""NCBI E-utilities acquisition with source-preserving metadata extraction."""
from __future__ import annotations

import logging
from pathlib import Path
import time
import csv
from datetime import datetime, timezone
import os
import re
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET
from dataclasses import replace

from .io import sha256_file, write_csv, write_fasta, write_json
from .models import SequenceRecord

NCBI = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _get_bytes(url: str, attempts: int = 5) -> bytes:
    """Read an NCBI response with bounded exponential retry for throttling/transient errors."""
    for attempt in range(attempts):
        try:
            with urlopen(url, timeout=60) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code not in {429, 500, 502, 503, 504} or attempt == attempts - 1:
                raise
            time.sleep(1.5 * (2 ** attempt))
        except (URLError, ConnectionError, TimeoutError):
            if attempt == attempts - 1:
                raise
            time.sleep(1.5 * (2 ** attempt))
    raise RuntimeError("NCBI request retry loop exhausted")


def normalise_circular_origins(records: list[SequenceRecord], anchor_length: int = 24) -> list[SequenceRecord]:
    """Rotate circular mitogenomes that use a different archive origin.

    The first sequence supplies a conserved origin anchor. Only hits in the
    second half of another genome trigger rotation, avoiding changes to records
    that merely begin a few bases before or after the anchor.
    """
    if not records:
        return []
    anchor = records[0].sequence[:anchor_length]
    normalised = []
    for record in records:
        hit = record.sequence.find(anchor)
        if hit > len(record.sequence) // 2:
            sequence = record.sequence[hit:] + record.sequence[:hit]
            normalised.append(replace(record, sequence=sequence))
        else:
            normalised.append(record)
    return normalised


def parse_lat_lon(value: str) -> tuple[str, str]:
    """Convert a GenBank `lat_lon` qualifier to signed decimal coordinates."""
    match = re.search(r"([0-9.]+)\s*([NS])\s+([0-9.]+)\s*([EW])", value or "", re.I)
    if not match:
        return "", ""
    latitude = float(match.group(1)) * (-1 if match.group(2).upper() == "S" else 1)
    longitude = float(match.group(3)) * (-1 if match.group(4).upper() == "W" else 1)
    return str(latitude), str(longitude)


def acquire_all(config: dict, root: Path, logger: logging.Logger) -> list[SequenceRecord]:
    """Query each configured taxon, fetch GenBank records, and preserve provenance.

    A configured email is passed through when available. Requests are throttled
    conservatively when no API key is in use.
    """
    email = config["project"]["ncbi"].get("email", "").strip()
    api_key_env = config["project"]["ncbi"].get("api_key_env", "NCBI_API_KEY")
    api_key = os.environ.get(api_key_env, "").strip()
    if not email:
        logger.warning("No NCBI email configured; using low-rate anonymous E-utilities requests.")
    records: list[SequenceRecord] = []
    query_audit = []
    for taxon in config["comparison_taxa"]:
        suffix = taxon.get("query_suffix", config["project"]["ncbi"]["query_suffix"])
        query = f'"{taxon["organism"]}"{suffix}'
        ids = esearch(query, email, taxon.get("max_records", config["project"]["ncbi"].get("retmax", 1000)), api_key)
        logger.info("NCBI query for %s returned %d accessions", taxon["label"], len(ids))
        fetched, failed = [], []
        for accession in ids:
            try:
                records.append(fetch_record(accession, taxon["label"], email, api_key))
                fetched.append(accession)
                time.sleep(0.11 if api_key else 0.36)
            except Exception as exc:  # preserve partial, explicitly logged data acquisition
                logger.warning("Skipping %s: %s", accession, exc)
                failed.append({"accession": accession, "error": str(exc)})
        query_audit.append({"label": taxon["label"], "term": query, "returned_ids": ids,
                            "fetched_ids": fetched, "failures": failed})
    unique = {}
    for record in records:
        unique.setdefault(record.accession, record)
    if len(unique) != len(records):
        logger.warning("Removed %d duplicate accession records returned across NCBI queries", len(records) - len(unique))
    records = list(unique.values())
    raw = root / "data/raw"
    write_fasta(records, raw / "ncbi_all_sequences.fasta")
    whole_mtdna = normalise_circular_origins([record for record in records if len(record.sequence) >= 10_000])
    write_fasta(whole_mtdna, raw / "whole_mtdna.fasta")
    for locus, aliases in config["project"].get("loci", {}).items():
        selected = [record for record in records if any(alias.lower() in f"{record.gene} {record.definition}".lower() for alias in aliases)]
        if selected:
            write_fasta(selected, raw / f"{locus}.fasta")
    write_csv([r.row() for r in records], root / "data/metadata/ncbi_metadata.csv")
    fasta_path = raw / "ncbi_all_sequences.fasta"
    write_json({"retrieved_at_utc": datetime.now(timezone.utc).isoformat(), "queries": query_audit,
                "record_count": len(records), "whole_mtdna_record_count": len(whole_mtdna), "source": NCBI,
                "api_key_used": bool(api_key), "fasta_sha256": sha256_file(fasta_path)},
               root / "data/metadata/acquisition_provenance.json")
    return whole_mtdna


def esearch(term: str, email: str, retmax: int, api_key: str = "") -> list[str]:
    """Return accession identifiers from NCBI's documented ESearch endpoint."""
    values = {"db": "nuccore", "term": term, "retmax": retmax, "retmode": "json", "tool": "animal_aadr"}
    if email:
        values["email"] = email
    if api_key:
        values["api_key"] = api_key
    params = urlencode(values)
    payload = __import__("json").loads(_get_bytes(f"{NCBI}/esearch.fcgi?{params}").decode("utf-8"))
    return payload["esearchresult"].get("idlist", [])


def fetch_record(accession: str, taxon_group: str, email: str, api_key: str = "") -> SequenceRecord:
    """Fetch one GenBank XML record and extract only source-supported annotations."""
    values = {"db": "nuccore", "id": accession, "rettype": "gb", "retmode": "xml", "tool": "animal_aadr"}
    if email:
        values["email"] = email
    if api_key:
        values["api_key"] = api_key
    params = urlencode(values)
    root = ET.fromstring(_get_bytes(f"{NCBI}/efetch.fcgi?{params}"))
    gb = root.find(".//GBSeq")
    if gb is None:
        raise ValueError("No GBSeq returned")
    qualifiers = {q.findtext("GBQualifier_name", ""): q.findtext("GBQualifier_value", "")
                  for q in gb.findall(".//GBFeature_quals/GBQualifier")}
    sequence = gb.findtext("GBSeq_sequence", "").upper()
    organism = gb.findtext("GBSeq_organism", "")
    definition = gb.findtext("GBSeq_definition", "")
    accession_version = gb.findtext("GBSeq_accession-version", accession)
    reference = gb.findtext(".//GBReference_journal", "")
    latitude, longitude = parse_lat_lon(qualifiers.get("lat_lon", ""))
    return SequenceRecord(
        accession=accession_version, organism=organism, sequence=sequence, definition=definition,
        specimen_id=qualifiers.get("specimen_voucher", qualifiers.get("isolate", "")),
        locality=qualifiers.get("country", qualifiers.get("isolation_source", "")),
        publication=reference, gene=qualifiers.get("gene", ""),
        radiocarbon_age_yr_bp=qualifiers.get("radiocarbon_age", qualifiers.get("age", "")),
        latitude=latitude, longitude=longitude,
        source_url=f"https://www.ncbi.nlm.nih.gov/nuccore/{accession}", taxon_group=taxon_group,
    )


def load_local_records(root: Path) -> list[SequenceRecord]:
    """Load a staged FASTA so analyses can be repeated without contacting NCBI."""
    from .io import read_fasta
    preferred = root / "data/raw/whole_mtdna.fasta"
    path = preferred if preferred.exists() and preferred.stat().st_size > 0 else root / "data/raw/ncbi_all_sequences.fasta"
    if not path.exists():
        raise FileNotFoundError("No raw FASTA. Run with --acquire after configuring NCBI email, or stage the FASTA.")
    records = read_fasta(path)
    metadata_path = root / "data/metadata/ncbi_metadata.csv"
    if not metadata_path.exists():
        return records
    with metadata_path.open(encoding="utf-8", newline="") as handle:
        metadata = {row["accession"]: row for row in csv.DictReader(handle)}
    enriched = []
    fields = {"definition", "specimen_id", "locality", "publication", "gene", "radiocarbon_age_yr_bp", "latitude", "longitude", "source_url"}
    for record in records:
        row = metadata.get(record.accession, {})
        values = {field: row.get(field, getattr(record, field)) for field in fields}
        enriched.append(replace(record, **values))
    return enriched
