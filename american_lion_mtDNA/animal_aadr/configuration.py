"""Configuration loading with a dependency-free default for smoke tests."""
from __future__ import annotations

from pathlib import Path


DEFAULT_CONFIG = {
    "project": {"name": "american_lion_mtdna", "reference_taxon": "Panthera leo atrox",
                "ncbi": {"email": "", "retmax": 1000, "query_suffix": "[Organism] AND (mitochondrion[Title] OR mitochondrial[Title] OR mitochondrion[Filter])"},
                "analyses": {"bootstrap_replicates": 1000, "random_seed": 20260714, "threads": 1,
                             "min_informative_sites": 4, "min_pairwise_overlap": 1000,
                             "min_mantel_samples": 5, "confidence_threshold": .60,
                             "outgroup_groups": ["tiger", "snow_leopard"],
                             "sliding_window": {"window": 300, "step": 100, "reference_accession": ""}}},
    "comparison_taxa": [
        {"label": "american_lion", "organism": "Panthera leo atrox", "max_records": 100}, {"label": "cave_lion", "organism": "Panthera spelaea", "max_records": 2},
        {"label": "african_lion", "organism": "Panthera leo"}, {"label": "asiatic_lion", "organism": "Panthera leo persica"},
        {"label": "leopard", "organism": "Panthera pardus"}, {"label": "jaguar", "organism": "Panthera onca"},
        {"label": "tiger", "organism": "Panthera tigris"}, {"label": "snow_leopard", "organism": "Panthera uncia"}],
    "external_tools": {"mafft": "mafft", "iqtree": "iqtree2", "beast": "beast", "raxml": "raxml-ng"},
}


def load_config(path: Path) -> dict:
    """Load YAML using PyYAML; defaults permit a dependency-free demo run."""
    if not path.exists():
        return DEFAULT_CONFIG
    try:
        import yaml
    except ImportError as exc:
        raise RuntimeError("Install requirements.txt to load YAML configuration (pip install -r requirements.txt).") from exc
    with path.open(encoding="utf-8") as handle:
        loaded = yaml.safe_load(handle)
    return loaded or DEFAULT_CONFIG
