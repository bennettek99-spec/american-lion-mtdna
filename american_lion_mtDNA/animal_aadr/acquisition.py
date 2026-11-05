"""NCBI E-utilities acquisition with source-preserving metadata extraction."""
from __future__ import annotations

import json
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
BATCH_SIZE = 50
WHOLE_MTDNA_MIN_LENGTH = 10_000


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


def normalise_circular_origins(records: list[SequenceRecord], anchor_length: int = 24,
                               offsets: dict[str, int] | None = None) -> list[SequenceRecord]:
    """Rotate circular mitogenomes that use a different archive origin.

    The first sequence supplies a conserved origin anchor. Only hits in the
    second half of another genome trigger rotation, avoiding changes to records
    that merely begin a few bases before or after the anchor. When ``offsets``
    is supplied it receives the number of bases moved from the front of each
    rotated record, so archive feature coordinates can be shifted consistently.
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
            if offsets is not None:
                offsets[record.accession] = hit
        else:
            normalised.append(record)
            if offsets is not None:
                offsets[record.accession] = 0
    return normalised


def parse_lat_lon(value: str) -> tuple[str, str]:
    """Convert a GenBank `lat_lon` qualifier to signed decimal coordinates."""
    match = re.search(r"([0-9.]+)\s*([NS])\s+([0-9.]+)\s*([EW])", value or "", re.I)
    if not match:
        return "", ""
    latitude = float(match.group(1)) * (-1 if match.group(2).upper() == "S" else 1)
    longitude = float(match.group(3)) * (-1 if match.group(4).upper() == "W" else 1)
    return str(latitude), str(longitude)


def _qualifiers(feature: ET.Element) -> dict[str, str]:
    return {q.findtext("GBQualifier_name", ""): q.findtext("GBQualifier_value", "")
            for q in feature.findall("GBFeature_quals/GBQualifier")}


def format_reference(gb: ET.Element) -> tuple[str, str]:
    """Return a readable citation for the first published reference, and its PubMed ID.

    GenBank "Direct Submission" references describe the depositor, not a publication,
    so they are used only when nothing else is present.
    """
    references = gb.findall("GBSeq_references/GBReference")
    published = [ref for ref in references if (ref.findtext("GBReference_title") or "").strip().lower() != "direct submission"]
    chosen = (published or references or [None])[0]
    if chosen is None:
        return "", ""
    authors = [author.text or "" for author in chosen.findall("GBReference_authors/GBAuthor")]
    author_text = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
    title = (chosen.findtext("GBReference_title") or "").strip()
    journal = (chosen.findtext("GBReference_journal") or "").strip()
    pubmed = (chosen.findtext("GBReference_pubmed") or "").strip()
    citation = ". ".join(part for part in (author_text, title, journal) if part)
    if pubmed:
        citation += f". PMID {pubmed}"
    return citation, pubmed


def parse_features(gb: ET.Element) -> list[dict]:
    """Extract archive feature intervals (1-based, inclusive) for annotation and translation checks."""
    features = []
    for feature in gb.findall("GBSeq_feature-table/GBFeature"):
        key = feature.findtext("GBFeature_key", "")
        if key == "source":
            continue
        qualifiers = _qualifiers(feature)
        intervals = []
        for interval in feature.findall("GBFeature_intervals/GBInterval"):
            start, stop = interval.findtext("GBInterval_from"), interval.findtext("GBInterval_to")
            if start and stop:
                intervals.append([int(start), int(stop)])
        if not intervals:
            continue
        location = feature.findtext("GBFeature_location", "")
        features.append({"key": key, "name": qualifiers.get("gene") or qualifiers.get("product") or key,
                         "product": qualifiers.get("product", ""), "location": location, "intervals": intervals,
                         "strand": "-" if location.startswith("complement") or "complement(" in location else "+",
                         "codon_start": int(qualifiers.get("codon_start", "1") or 1),
                         "transl_table": int(qualifiers.get("transl_table", "1") or 1),
                         "translation": qualifiers.get("translation", "")})
    return features


def parse_gbseq(gb: ET.Element, taxon_group: str) -> tuple[SequenceRecord, list[dict]]:
    """Convert one GBSeq element into a record using only source-feature annotations."""
    source = next((feature for feature in gb.findall("GBSeq_feature-table/GBFeature")
                   if feature.findtext("GBFeature_key") == "source"), None)
    qualifiers = _qualifiers(source) if source is not None else {}
    features = parse_features(gb)
    genes = sorted({feature["name"] for feature in features if feature["key"] in {"gene", "CDS"}})
    accession_version = gb.findtext("GBSeq_accession-version", "")
    citation, pubmed = format_reference(gb)
    latitude, longitude = parse_lat_lon(qualifiers.get("lat_lon", ""))
    record = SequenceRecord(
        accession=accession_version, organism=gb.findtext("GBSeq_organism", ""),
        sequence=gb.findtext("GBSeq_sequence", "").upper(), definition=gb.findtext("GBSeq_definition", ""),
        specimen_id=qualifiers.get("specimen_voucher") or qualifiers.get("isolate", ""),
        # NCBI replaced /country with /geo_loc_name in 2024; older records still carry /country.
        locality=qualifiers.get("geo_loc_name") or qualifiers.get("country") or qualifiers.get("isolation_source", ""),
        publication=citation, gene=genes[0] if len(genes) == 1 else "",
        radiocarbon_age_yr_bp=qualifiers.get("radiocarbon_age", qualifiers.get("age", "")),
        latitude=latitude, longitude=longitude,
        source_url=f"https://www.ncbi.nlm.nih.gov/nuccore/{accession_version}", taxon_group=taxon_group,
        pubmed=pubmed, tissue_type=qualifiers.get("tissue_type", ""),
        collection_date=qualifiers.get("collection_date", ""), topology=gb.findtext("GBSeq_topology", ""),
    )
    return record, features


def _credentials(email: str, api_key: str) -> dict:
    values = {"tool": "animal_aadr"}
    if email:
        values["email"] = email
    if api_key:
        values["api_key"] = api_key
    return values


def acquire_all(config: dict, root: Path, logger: logging.Logger) -> list[SequenceRecord]:
    """Query each configured taxon, fetch GenBank records, and preserve provenance.

    Records are fetched in batches; the raw GenBank XML for every batch is kept
    under ``data/raw/genbank`` so metadata extraction can be audited or redone.
    """
    email = config["project"]["ncbi"].get("email", "").strip()
    api_key_env = config["project"]["ncbi"].get("api_key_env", "NCBI_API_KEY")
    api_key = os.environ.get(api_key_env, "").strip()
    if not email:
        logger.warning("No NCBI email configured; using low-rate anonymous E-utilities requests.")
    pause = 0.11 if api_key else 0.36
    records: list[SequenceRecord] = []
    features: dict[str, list[dict]] = {}
    query_audit = []
    genbank_dir = root / "data/raw/genbank"
    genbank_dir.mkdir(parents=True, exist_ok=True)
    for taxon in config["comparison_taxa"]:
        if taxon.get("accessions"):
            # Pinned accessions make comparison sets reproducible; a live query's newest hits change over time.
            query = "pinned accessions"
            ids = [str(item) for item in taxon["accessions"]]
            logger.info("Using %d pinned accessions for %s", len(ids), taxon["label"])
        else:
            suffix = taxon.get("query_suffix", config["project"]["ncbi"]["query_suffix"])
            query = f'"{taxon["organism"]}"{suffix}'
            ids = esearch(query, email, taxon.get("max_records", config["project"]["ncbi"].get("retmax", 1000)), api_key)
            logger.info("NCBI query for %s returned %d accessions", taxon["label"], len(ids))
        fetched, failed = [], []
        for batch_number, start in enumerate(range(0, len(ids), BATCH_SIZE), 1):
            batch = ids[start:start + BATCH_SIZE]
            try:
                payload = efetch_xml(batch, email, api_key)
                (genbank_dir / f"{taxon['label']}_{batch_number:02d}.xml").write_bytes(payload)
                parsed = [parse_gbseq(gb, taxon["label"]) for gb in ET.fromstring(payload).findall("GBSeq")]
            except Exception as exc:  # preserve partial, explicitly logged data acquisition
                logger.warning("Batch fetch failed for %s (%s); no records kept from it", ", ".join(batch), exc)
                failed.extend({"id": identifier, "error": str(exc)} for identifier in batch)
                continue
            for record, record_features in parsed:
                records.append(record)
                features[record.accession] = record_features
                fetched.append(record.accession)
            if len(parsed) != len(batch):
                logger.warning("Requested %d records for %s but NCBI returned %d", len(batch), taxon["label"], len(parsed))
            time.sleep(pause)
        query_audit.append({"label": taxon["label"], "term": query, "returned_ids": ids,
                            "fetched_accessions": fetched, "failures": failed})
    unique = {}
    for record in records:
        unique.setdefault(record.accession, record)
    if len(unique) != len(records):
        logger.warning("Removed %d duplicate accession records returned across NCBI queries", len(records) - len(unique))
    records = list(unique.values())
    raw = root / "data/raw"
    write_fasta(records, raw / "ncbi_all_sequences.fasta")
    offsets: dict[str, int] = {}
    whole_mtdna = normalise_circular_origins([record for record in records if len(record.sequence) >= WHOLE_MTDNA_MIN_LENGTH], offsets=offsets)
    write_fasta(whole_mtdna, raw / "whole_mtdna.fasta")
    for locus, aliases in config["project"].get("loci", {}).items():
        # Locus datasets are built from fragments only; whole mitogenomes are aligned separately.
        selected = [record for record in records if len(record.sequence) < WHOLE_MTDNA_MIN_LENGTH
                    and any(alias.lower() in f"{record.gene} {record.definition}".lower() for alias in aliases)]
        if selected:
            write_fasta(selected, raw / f"{locus}.fasta")
    write_csv([r.row() for r in records], root / "data/metadata/ncbi_metadata.csv")
    write_json({accession: {"rotation_offset": offsets.get(accession, 0), "sequence_length": len(unique[accession].sequence),
                            "features": items} for accession, items in features.items()},
               root / "data/metadata/genbank_features.json")
    fasta_path = raw / "ncbi_all_sequences.fasta"
    write_json({"retrieved_at_utc": datetime.now(timezone.utc).isoformat(), "queries": query_audit,
                "record_count": len(records), "whole_mtdna_record_count": len(whole_mtdna), "source": NCBI,
                "api_key_used": bool(api_key), "fasta_sha256": sha256_file(fasta_path),
                "rotation_offsets": {key: value for key, value in offsets.items() if value}},
               root / "data/metadata/acquisition_provenance.json")
    return whole_mtdna


def esearch(term: str, email: str, retmax: int, api_key: str = "") -> list[str]:
    """Return accession identifiers from NCBI's documented ESearch endpoint."""
    values = {"db": "nuccore", "term": term, "retmax": retmax, "retmode": "json", **_credentials(email, api_key)}
    payload = json.loads(_get_bytes(f"{NCBI}/esearch.fcgi?{urlencode(values)}").decode("utf-8"))
    return payload["esearchresult"].get("idlist", [])


def efetch_xml(identifiers: list[str], email: str, api_key: str = "") -> bytes:
    """Fetch GenBank XML for a batch of identifiers in a single E-utilities request."""
    values = {"db": "nuccore", "id": ",".join(identifiers), "rettype": "gb", "retmode": "xml", **_credentials(email, api_key)}
    return _get_bytes(f"{NCBI}/efetch.fcgi?{urlencode(values)}")


def fetch_record(accession: str, taxon_group: str, email: str, api_key: str = "") -> SequenceRecord:
    """Fetch one GenBank XML record and extract only source-supported annotations."""
    gb = ET.fromstring(efetch_xml([accession], email, api_key)).find(".//GBSeq")
    if gb is None:
        raise ValueError("No GBSeq returned")
    return parse_gbseq(gb, taxon_group)[0]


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
    fields = {"definition", "specimen_id", "locality", "publication", "gene", "radiocarbon_age_yr_bp", "latitude", "longitude",
              "source_url", "pubmed", "tissue_type", "collection_date", "topology"}
    for record in records:
        row = metadata.get(record.accession, {})
        values = {field: row.get(field, getattr(record, field)) for field in fields}
        enriched.append(replace(record, **values))
    return enriched


OVERRIDE_FIELDS = ("specimen_id", "locality", "latitude", "longitude", "radiocarbon_age_yr_bp", "publication")


def apply_specimen_overrides(records: list[SequenceRecord], path: Path,
                             logger: logging.Logger | None = None) -> tuple[list[SequenceRecord], list[dict]]:
    """Merge cited, accession-keyed metadata corrections and return an audit row per changed field.

    Rows must name a source in ``publication``; uncited rows are skipped, because
    an override without a citation would silently replace archive evidence.
    Lines starting with '#' are comments.
    """
    if not path.exists():
        return records, []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        lines = [line for line in handle if line.strip() and not line.lstrip().startswith("#")]
    rows = list(csv.DictReader(lines))
    by_accession = {record.accession: record for record in records}
    audit, updated = [], dict(by_accession)
    for row in rows:
        accession = (row.get("accession") or "").strip()
        citation = (row.get("publication") or "").strip()
        if accession not in by_accession:
            if logger:
                logger.warning("Override for unknown accession %r ignored", accession)
            continue
        if not citation:
            if logger:
                logger.warning("Override for %s has no publication citation; skipped", accession)
            continue
        record = updated[accession]
        changes = {}
        for field in OVERRIDE_FIELDS:
            value = (row.get(field) or "").strip()
            if field == "publication" or not value or value == getattr(record, field):
                continue
            changes[field] = value
            audit.append({"accession": accession, "field": field, "archive_value": getattr(record, field),
                          "override_value": value, "citation": citation, "notes": (row.get("notes") or "").strip()})
        if changes:
            updated[accession] = replace(record, **changes)
    return [updated[record.accession] for record in records], audit
