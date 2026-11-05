"""Figure orchestration and a dependency-free compact PDF writer."""
from __future__ import annotations

from html import escape
from pathlib import Path

from . import figures


PLACEHOLDERS = {
    "haplotype_network.svg": "Haplotype network awaiting at least two focal mitogenomes",
    "geographic_distribution.svg": "Geographic distribution awaiting cited coordinates",
    "temporal_distribution.svg": "Temporal distribution awaiting cited radiocarbon ages",
    "sequence_logo.svg": "Sequence logo awaiting curated homologous alignment",
    "protein_alignment.svg": "Protein alignment awaiting annotated ATP8 coding sequence",
    "bootstrap_support.svg": "Bootstrap support awaiting a completed ML inference",
    "phylogenetic_tree.svg": "Phylogeny awaiting a completed MAFFT alignment and IQ-TREE inference",
    "phylogenetic_cladogram.svg": "Phylogeny awaiting a completed MAFFT alignment and IQ-TREE inference",
    "distance_heatmap.svg": "Distance matrix awaiting an aligned dataset",
    "sliding_window_diversity.svg": "Sliding-window diversity awaiting an inferred alignment with focal and comparison taxa",
}


def _placeholder(label: str, path: Path) -> None:
    content = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 150" width="760" height="150" font-family="{figures.FONT}">'
               f'<rect width="100%" height="100%" fill="{figures.SURFACE}" stroke="{figures.AXIS}"/>'
               f'<text x="25" y="65" font-size="18" fill="{figures.INK}">{escape(label)}</text>'
               f'<text x="25" y="100" font-size="13" fill="{figures.INK2}">This deliberate no-data panel prevents unsupported visual conclusions.</text></svg>\n')
    path.write_text(content, encoding="utf-8")


def write_figures(root: Path, aligned_records: list, products: dict) -> list[str]:
    """Write every figure the available products support, and a labelled placeholder for the rest.

    ``products`` may contain: newick, rooting_note, distance_rows, network, window_rows,
    feature_track, coordinates, protein_rows, inferred_alignment (bool).
    Returns the list of figure filenames that contain real data.
    """
    out = root / "figures"
    out.mkdir(parents=True, exist_ok=True)
    produced: list[str] = []
    metadata = {record.accession: {"taxon_group": record.taxon_group, "specimen_id": record.specimen_id,
                                   "locality": record.locality} for record in aligned_records}
    figures.completeness_svg(aligned_records, out / "alignment_overview.svg")
    produced.append("alignment_overview.svg")
    order = sorted(metadata, key=lambda accession: (metadata[accession]["taxon_group"] != "american_lion",
                                                    metadata[accession]["taxon_group"], accession))
    newick = products.get("newick")
    if newick:
        order = figures.tree_svg(newick, metadata, out / "phylogenetic_tree.svg", "phylogram", products.get("rooting_note", ""))
        figures.tree_svg(newick, metadata, out / "phylogenetic_cladogram.svg", "cladogram", products.get("rooting_note", ""))
        figures.bootstrap_svg(newick, out / "bootstrap_support.svg")
        produced += ["phylogenetic_tree.svg", "phylogenetic_cladogram.svg", "bootstrap_support.svg"]
    if products.get("inferred_alignment") and products.get("distance_rows"):
        figures.distance_heatmap_svg(products["distance_rows"], order, metadata, out / "distance_heatmap.svg")
        produced.append("distance_heatmap.svg")
    network = products.get("network")
    if products.get("inferred_alignment") and network and len(network.get("nodes", [])) >= 2:
        figures.network_svg(network, out / "haplotype_network.svg")
        produced.append("haplotype_network.svg")
    if products.get("inferred_alignment") and products.get("window_rows"):
        rows = products["window_rows"]
        focal_key = next(key for key in rows[0] if key.endswith("_pi"))
        dxy_key = next(key for key in rows[0] if key.endswith("_dxy"))
        figures.sliding_window_svg(rows, products.get("feature_track", []), out / "sliding_window_diversity.svg", focal_key, dxy_key)
        produced.append("sliding_window_diversity.svg")
    if products.get("coordinates"):
        figures.map_svg(products["coordinates"], Path(__file__).resolve().parents[1] / "assets/basemap/north_america_land.json",
                        out / "geographic_distribution.svg")
        produced.append("geographic_distribution.svg")
    if products.get("protein_rows"):
        figures.protein_alignment_svg(products["protein_rows"], out / "protein_alignment.svg")
        produced.append("protein_alignment.svg")
    for filename, label in PLACEHOLDERS.items():
        if filename not in produced:
            _placeholder(label, out / filename)
    return produced


def write_simple_pdf(text: str, path: Path) -> None:
    """Write a small valid PDF without making reportlab a mandatory dependency."""
    lines = [line.encode("latin-1", "replace").decode("latin-1")[:110] for line in text.splitlines() if line.strip()]
    commands = ["BT", "/F1 10 Tf", "50 760 Td"]
    for index, line in enumerate(lines[:60]):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        commands.append(f"({escaped}) Tj")
        if index < len(lines) - 1:
            commands.append("0 -12 Td")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1")
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"]
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(output)); output.extend(f"{number} 0 obj\n".encode()); output.extend(obj); output.extend(b"\nendobj\n")
    xref = len(output); output.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    output.extend(b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:]))
    output.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(output)
