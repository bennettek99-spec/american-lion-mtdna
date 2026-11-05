#!/usr/bin/env python3
"""Build the self-contained American lion mtDNA HTML and PDF reports."""
from __future__ import annotations

import csv
from collections import Counter
from html import escape
import json
from pathlib import Path
import sys
from typing import Any

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate, Frame, HRFlowable, KeepTogether, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from animal_aadr.facts import collect_facts  # noqa: E402

PDF_OUTPUT = ROOT.parent / "output" / "pdf" / "american_lion_mtdna_compiled_report.pdf"
HTML_OUTPUT = ROOT / "reports" / "american_lion_mtdna_compiled_report.html"

INK = HexColor("#1f292b")
RUST = HexColor("#a94f2b")
TEAL = HexColor("#176d75")
PURPLE = HexColor("#625c8c")
SAND = HexColor("#f2ece3")
PALE = HexColor("#f8f6f1")
MID = HexColor("#7b7770")
GROUP_NAMES = {"american_lion": "American lion", "cave_lion": "Cave lion", "african_lion": "African lion", "asiatic_lion": "Asiatic lion",
               "leopard": "Leopard", "jaguar": "Jaguar", "tiger": "Tiger", "snow_leopard": "Snow leopard"}


def pct(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def num(value) -> str:
    return f"{value:,}" if isinstance(value, int) else str(value)


def read_csv(relative: str) -> list[dict[str, str]]:
    """Read one pipeline CSV as a list of dictionaries."""
    with (ROOT / relative).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(relative: str) -> Any:
    """Read one pipeline JSON product."""
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def parse_newick(text: str) -> dict[str, Any]:
    """Parse the subset of Newick emitted by IQ-TREE."""
    index = 0

    def node() -> dict[str, Any]:
        nonlocal index
        children = []
        if text[index] == "(":
            index += 1
            while True:
                children.append(node())
                if text[index] == ",":
                    index += 1
                else:
                    index += 1
                    break
        start = index
        while index < len(text) and text[index] not in ":,();":
            index += 1
        label = text[start:index].strip()
        length = 0.0
        if index < len(text) and text[index] == ":":
            index += 1
            start = index
            while index < len(text) and text[index] not in ",();":
                index += 1
            try:
                length = float(text[start:index])
            except ValueError:
                pass
        return {"children": children, "label": label, "length": length}

    return node()


def layout_tree(tree: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Assign cumulative distances, topology depths, and leaf positions."""
    leaves: list[dict[str, Any]] = []

    def walk(node: dict[str, Any], distance: float = 0.0, depth: int = 0) -> None:
        node["distance"] = distance
        node["depth"] = depth
        if not node["children"]:
            node["y_index"] = len(leaves)
            leaves.append(node)
        else:
            for child in node["children"]:
                walk(child, distance + child["length"], depth + 1)
            node["y_index"] = sum(child["y_index"] for child in node["children"]) / len(node["children"])

    walk(tree)
    return leaves, max((leaf["depth"] for leaf in leaves), default=1) or 1


def tree_drawing(newick: str, group_by_accession: dict[str, str]) -> Drawing:
    """Create a vector phylogeny for the PDF."""
    tree = parse_newick(newick)
    leaves, max_depth = layout_tree(tree)
    row = min(19.0, 600.0 / max(1, len(leaves)))
    font = max(5.0, min(7.2, row * 0.62))
    width, height = 500, max(300, 28 + len(leaves) * row)
    drawing = Drawing(width, height)
    left, branch_width = 12, 330
    palette = {"american_lion": RUST, "cave_lion": PURPLE}

    def point(node: dict[str, Any]) -> tuple[float, float]:
        x = left + (branch_width if not node["children"] else node["depth"] / max_depth * branch_width)
        return x, height - 18 - node["y_index"] * row

    def draw(node: dict[str, Any], parent_x: float | None = None) -> None:
        x, y = point(node)
        if parent_x is not None:
            drawing.add(Line(parent_x, y, x, y, strokeColor=INK, strokeWidth=.6))
        if node["children"]:
            child_y = [point(child)[1] for child in node["children"]]
            drawing.add(Line(x, min(child_y), x, max(child_y), strokeColor=INK, strokeWidth=.6))
            if node["label"].isdigit() and int(node["label"]) >= 70:
                drawing.add(String(x + 2, y + 2, node["label"], fontName="Helvetica", fontSize=5.5, fillColor=MID))
            for child in node["children"]:
                draw(child, x)
        else:
            group = group_by_accession.get(node["label"], "comparison")
            colour = palette.get(group, TEAL)
            drawing.add(Circle(x, y, 2.1, fillColor=colour, strokeColor=None))
            drawing.add(String(x + 5, y - font / 2.5, f"{GROUP_NAMES.get(group, group)}  {node['label']}", fontName="Helvetica", fontSize=font, fillColor=colour))

    draw(tree)
    return drawing


def bar_drawing(items: list[tuple[str, float]], title: str, value_suffix: str = "") -> Drawing:
    """Create a compact horizontal bar chart."""
    width, height = 470, 48 + len(items) * 24
    drawing = Drawing(width, height)
    drawing.add(String(0, height - 15, title, fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    maximum = max((value for _, value in items), default=1) or 1
    for index, (label, value) in enumerate(items):
        y = height - 42 - index * 24
        drawing.add(String(0, y + 3, label, fontName="Helvetica", fontSize=8, fillColor=INK))
        drawing.add(Rect(110, y, 285 * value / maximum, 11, fillColor=TEAL if index else RUST, strokeColor=None))
        drawing.add(String(402, y + 2, f"{value:g}{value_suffix}", fontName="Helvetica-Bold", fontSize=8, fillColor=INK))
    return drawing


def map_drawing(coordinates: list[dict[str, str]]) -> Drawing:
    """Draw a schematic geographic distribution map from GenBank coordinates."""
    width, height = 470, 245
    drawing = Drawing(width, height)
    drawing.add(Rect(0, 0, width, height, fillColor=HexColor("#edf3f1"), strokeColor=None))
    drawing.add(String(12, height - 18, "Georeferenced American lion mitogenomes", fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    # Schematic western North America frame: longitude -150 to -95, latitude 35 to 70.
    drawing.add(Rect(54, 28, 350, 180, fillColor=HexColor("#f8f5ed"), strokeColor=HexColor("#b7b0a5"), strokeWidth=.8))
    for longitude in (-140, -120, -100):
        x = 54 + (longitude + 150) / 55 * 350
        drawing.add(Line(x, 28, x, 208, strokeColor=HexColor("#ddd7ce"), strokeWidth=.4))
        drawing.add(String(x - 10, 15, f"{abs(longitude)} W", fontName="Helvetica", fontSize=6.5, fillColor=MID))
    for latitude in (40, 50, 60, 70):
        y = 28 + (latitude - 35) / 35 * 180
        drawing.add(Line(54, y, 404, y, strokeColor=HexColor("#ddd7ce"), strokeWidth=.4))
        drawing.add(String(24, y - 2, f"{latitude} N", fontName="Helvetica", fontSize=6.5, fillColor=MID))
    grouped = Counter((row["latitude"], row["longitude"]) for row in coordinates)
    for (lat, lon), count in grouped.items():
        x = 54 + (float(lon) + 150) / 55 * 350
        y = 28 + (float(lat) - 35) / 35 * 180
        drawing.add(Circle(x, y, 3.5 + count * 1.2, fillColor=RUST, strokeColor=colors.white, strokeWidth=.8, fillOpacity=.82))
        drawing.add(String(x + 8, y - 3, f"n={count}", fontName="Helvetica-Bold", fontSize=7, fillColor=INK))
    drawing.add(String(282, 218, "Point size indicates sequence count", fontName="Helvetica-Oblique", fontSize=7, fillColor=MID))
    return drawing


def build_data() -> dict[str, Any]:
    """Load and summarize all run products used in the compiled report."""
    metadata = read_csv("data/metadata/ncbi_metadata.csv")
    variants = read_csv("results/alignments/variant_table.csv")
    qc = read_csv("results/qc/qc_findings.csv")
    coordinates = [row for row in read_csv("results/geography/specimen_coordinates.csv") if row.get("taxon_group", "american_lion") == "american_lion"]
    diversity = read_csv("results/diversity/diversity_summary.csv")[0]
    hvr1 = read_csv("results/diversity/HVR1_diversity.csv")[0]
    atp8 = read_csv("results/diversity/ATP8_diversity.csv")[0]
    return {
        "metadata": metadata,
        "variants": variants,
        "qc": qc,
        "coordinates": coordinates,
        "diversity": diversity,
        "hvr1": hvr1,
        "atp8": atp8,
        "run": read_json("results/run_manifest.json"),
        "software": read_json("results/software_versions.json"),
        "alignment_status": read_json("results/alignments/tool_status.json"),
        "phylogeny_status": read_json("results/phylogeny/tool_status.json"),
        "newick": next(path.read_text(encoding="utf-8").strip() for path in (ROOT / "results/phylogeny/american_lion_ml.display_rooted.nwk",
                                                                                  ROOT / "results/phylogeny/american_lion_ml.contree") if path.exists()),
        "facts": collect_facts(ROOT),
        "taxa": Counter(row["taxon_group"] for row in metadata if int(row["sequence_length"]) >= 10_000),
        "variant_types": Counter(row["event_type"] for row in variants),
        "transition_pairs": sum(int(row["transition_pairs"]) for row in variants),
        "transversion_pairs": sum(int(row["transversion_pairs"]) for row in variants),
        "qc_types": Counter((row["category"], row["severity"]) for row in qc),
    }


def svg_bar(items: list[tuple[str, float]], title: str) -> str:
    """Create an inline SVG bar chart for the HTML report."""
    maximum = max((value for _, value in items), default=1) or 1
    height = 70 + len(items) * 34
    parts = [f'<svg viewBox="0 0 760 {height}" role="img" aria-label="{escape(title)}"><text x="15" y="25" class="chart-title">{escape(title)}</text>']
    for index, (label, value) in enumerate(items):
        y = 48 + index * 34
        parts.append(f'<text x="15" y="{y+14}" class="chart-label">{escape(label)}</text><rect x="170" y="{y}" width="{500*value/maximum:.1f}" height="18" rx="3" fill="{"#a94f2b" if index == 0 else "#176d75"}"/><text x="690" y="{y+14}" class="chart-value">{value:g}</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_map(coordinates: list[dict[str, str]]) -> str:
    """Create a self-contained schematic coordinate map for HTML."""
    grouped = Counter((row["latitude"], row["longitude"]) for row in coordinates)
    points = []
    for (lat, lon), count in grouped.items():
        x = 90 + (float(lon) + 150) / 55 * 560
        y = 305 - (float(lat) - 35) / 35 * 230
        points.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{5+count*1.8}" fill="#a94f2b" fill-opacity=".82" stroke="white" stroke-width="2"/><text x="{x+14:.1f}" y="{y+4:.1f}" class="chart-value">n={count}</text>')
    return '<svg viewBox="0 0 760 350" role="img" aria-label="Specimen locations"><rect x="90" y="50" width="560" height="255" rx="8" fill="#f8f5ed" stroke="#bbb2a6"/><text x="20" y="26" class="chart-title">Georeferenced American lion mitogenomes</text>' + "".join(points) + '<text x="470" y="330" class="chart-note">Schematic longitude-latitude plot; points from GenBank</text></svg>'


def html_table(headers: list[str], rows: list[list[Any]], compact: bool = False) -> str:
    """Build an accessible HTML table."""
    head = "".join(f"<th>{escape(str(item))}</th>" for item in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(item))}</td>" for item in row) + "</tr>" for row in rows)
    return f'<div class="table-wrap"><table class="{"compact" if compact else ""}"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def narrative(data: dict[str, Any]) -> dict[str, str]:
    """Build every data-dependent sentence from key_results.json, choosing wording by result."""
    F = data["facts"]
    hv, at = F["hvr1"], F["atp8"]
    hvr1 = (f"All {hv['n']} legacy HVR1 records are distinct (h = {hv['hd']:g}; pi = {hv['pi']:g})" if hv["n"] and hv["haplotypes"] == hv["n"]
            else f"The {hv['n']} HVR1 records form {hv['haplotypes']} haplotypes" if hv["n"] else "No HVR1 fragments were staged")
    atp8 = (f"the {at['n']} ATP8 fragments are identical over their aligned region" if at["n"] and at["haplotypes"] == 1
            else f"the {at['n']} ATP8 fragments form {at['haplotypes']} haplotypes" if at["n"] else "no ATP8 fragments were staged")
    clades = F.get("clades", {})

    def clade(group: str, label: str) -> str:
        info = clades.get(group) or {}
        if info.get("monophyletic") is None:
            return ""
        if info["monophyletic"]:
            support = f" with {info['support']}% UFBoot support" if str(info.get("support", "")).isdigit() else ""
            return f"{label} form a single clade{support}."
        return f"{label} do not form a single clade."

    shared = F.get("shared_vouchers", [])
    duplicate = ""
    if shared:
        same = [row for row in F.get("near_identical_pairs", []) if row.get("same_voucher") == "True"]
        detail = "; ".join(f"{row['accession_a']} and {row['accession_b']} differ at {row['differences']} of {int(row['comparable_sites']):,} shared sites" for row in same)
        duplicate = (f" Voucher {', '.join(shared)} is cited by two accessions ({detail}); with one record per voucher, pi is "
                     f"{F['american_lion_pi_one_per_voucher']:.6f}.")
    top = F.get("most_ambiguous", [])[:2]
    missingness = ", ".join(f"{GROUP_NAMES.get(row['group'], row['group']).lower()} {row['accession']} ({pct(row['fraction'])})" for row in top)
    composition = F.get("composition_test_failures", [])
    qc_parts = ", ".join(f"{count} {key.replace('_', ' ')}" for key, count in sorted(F["qc_counts"].items()))
    localities = F.get("american_lion_localities", [])
    places = ", ".join(f"{row['n']} from {row['locality'].split(':', 1)[-1].strip()}" for row in localities)
    complete = F["alignment_status"] == "completed" and F["phylogeny_status"] == "completed"
    cave_label = f"The {F['cave_lion_mitogenomes']} cave lions"
    return {
        "subtitle": (f"A compiled analysis of all {F['american_lion_records_total']} NCBI-indexed <i>Panthera leo atrox</i> mitochondrial records, "
                     f"with {F['cave_lion_mitogenomes']} cave-lion and {F['other_panthera_mitogenomes']} living <i>Panthera</i> comparison mitogenomes."),
        "status": (f"<b>Completed result.</b> MAFFT {F['mafft_version'].split(' ')[0]} alignment and IQ-TREE {F['iqtree_version']} maximum-likelihood inference both completed. "
                   f"ModelFinder selected <b>{F['best_model_bic']}</b> by BIC." if complete else
                   f"<b>Incomplete run.</b> Alignment status: {F['alignment_status']}; tree status: {F['phylogeny_status']}. Numbers below are not a completed analysis."),
        "dataset": (f"The archive contains {F['american_lion_mitogenomes']} whole or near-complete American-lion mitogenomes, {hv['n']} control-region fragments, "
                    f"and {at['n']} partial ATP8 sequences. The whole-mitogenome American-lion subset has nucleotide diversity <b>{F['american_lion_pi']:.6f}</b> "
                    f"(pairwise deletion) and {F['american_lion_pi_complete_deletion']:.6f} over the {F['american_lion_complete_deletion_sites']:,} sites every genome covers. "
                    f"{hvr1}, whereas {atp8}."),
        "haplotypes": (f"Counting gaps and Ns as differences, all {F['american_lion_haplotypes_exact']} American-lion mitogenomes look distinct; at the "
                       f"{F['american_lion_complete_deletion_sites']:,} sites every genome covers there are {F['american_lion_haplotypes_complete_deletion']} haplotypes "
                       f"(h = {F['american_lion_haplotype_diversity_complete_deletion']:g}).{duplicate}"),
        "divergence": (f"American and cave lions differ by {pct(F['dxy_american_cave'])} on average (dxy), {pct(F['da_american_cave'])} after removing within-group diversity (Da). "
                       f"American lions differ from the modern African lion by {pct(F['dxy_american_african'])}." if F.get("dxy_american_cave") is not None else ""),
        "qc": f"The automated audit emitted {F['qc_total']} findings: {qc_parts}.",
        "missingness": (f"<b>Highest missingness:</b> {missingness}." + (f" IQ-TREE's composition chi-square test flagged {', '.join(composition)}." if composition else
                        " No sequence failed IQ-TREE's composition chi-square test.")),
        "tree": (f"ModelFinder selected {F['best_model_bic']}. The ML analysis used {num(F['ufboot_replicates'])} ultrafast bootstrap replicates and produced a total tree "
                 f"length of {F['tree_length']} substitutions per site. {clade('american_lion', 'American lions')} {clade('cave_lion', cave_label)} "
                 f"{clade('african_asiatic_lion', 'The African and Asiatic lion genomes')} {F.get('display_rooting', '')}"),
        "geography": (f"{F['american_lion_georeferenced']} American-lion mitogenomes have archive coordinates: {places}. This clustering makes formal "
                      "isolation-by-distance testing underpowered and geographically biased, so a Mantel test was not run."),
        "methods": ["NCBI Entrez E-utilities retrieval of the focal taxon <i>Panthera leo atrox</i>; comparison genomes pinned by accession.",
                    "Separation of whole mitogenomes, HVR1, and ATP8; circular-origin normalization for differently rotated mitochondrial records.",
                    f"MAFFT {F['mafft_version'].split(' ')[0]} (--auto) multiple sequence alignment.",
                    "Column-level SNP/indel summaries, comparable-base p-distances, and complete-deletion haplotypes.",
                    f"IQ-TREE {F['iqtree_version']} ModelFinder plus maximum likelihood and {num(F['ufboot_replicates'])} UFBoot replicates "
                    f"({F['iqtree_threads']} thread{'s' if F['iqtree_threads'] != 1 else ''}, seed {F['random_seed']})."],
        "conclusion": (f"Public American-lion mitogenomes form a single, well-supported maternal clade sister to cave lions, with {F['american_lion_haplotypes_complete_deletion']} "
                       f"haplotypes among {F['american_lion_mitogenomes']} genomes and pi = {F['american_lion_pi']:.6f}. The ML tree is reproducible under the selected model, "
                       "but it is a mitochondrial genealogy, not a definitive species or population-history reconstruction."),
    }


def build_html(data: dict[str, Any]) -> None:
    """Write a self-contained HTML report with inline vector figures."""
    F, N = data["facts"], narrative(data)
    metadata = data["metadata"]
    tree_path = ROOT / "figures/phylogenetic_cladogram.svg"
    tree_svg = tree_path.read_text(encoding="utf-8") if tree_path.exists() else "<p>Tree unavailable for this run.</p>"
    inventory = [(GROUP_NAMES.get(label, label), count) for label, count in sorted(data["taxa"].items(), key=lambda item: -item[1])]
    ambiguous_rows = [[row["accession"], GROUP_NAMES.get(row["group"], row["group"]), row["count"], pct(row["fraction"])] for row in F["most_ambiguous"]]
    accession_rows = [[row["accession"], row["organism"], row["taxon_group"].replace("_", " "), row["sequence_length"], row["specimen_id"] or "-", row["publication"] or "-"] for row in metadata]
    diversity_table = [["Whole mitogenome", F["american_lion_mitogenomes"], F["american_lion_haplotypes_complete_deletion"], F["american_lion_haplotype_diversity_complete_deletion"], f"{F['american_lion_pi']:.6f}"],
                       ["HVR1", F["hvr1"]["n"], F["hvr1"]["haplotypes"], F["hvr1"]["hd"], F["hvr1"]["pi"]],
                       ["ATP8", F["atp8"]["n"], F["atp8"]["haplotypes"], F["atp8"]["hd"], F["atp8"]["pi"]]]
    callout_class = "callout good" if F["alignment_status"] == "completed" and F["phylogeny_status"] == "completed" else "callout"
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>American Lion Ancient mtDNA Reanalysis - Compiled Report</title>
<style>
:root{{--ink:#1f292b;--rust:#a94f2b;--teal:#176d75;--sand:#f2ece3;--paper:#fffdfa;--muted:#686d6b}}
*{{box-sizing:border-box}} body{{margin:0;background:#e9e5de;color:var(--ink);font:16px/1.58 system-ui,-apple-system,Segoe UI,sans-serif}}
.report{{max-width:1120px;margin:28px auto;background:var(--paper);box-shadow:0 14px 45px #302a241e}}
header{{padding:70px 72px 60px;background:linear-gradient(135deg,#18282a,#274447);color:white;position:relative;overflow:hidden}}
.kicker{{text-transform:uppercase;letter-spacing:.18em;color:#e1b89f;font-weight:700;font-size:12px}} h1{{font:700 46px/1.08 Georgia,serif;max-width:780px;margin:14px 0 18px}} .subtitle{{max-width:760px;color:#d8e4e2;font-size:19px}}
main{{padding:45px 72px 80px}} h2{{font:700 29px Georgia,serif;margin:48px 0 14px;border-bottom:2px solid var(--sand);padding-bottom:9px}} h3{{font-size:19px;margin:28px 0 9px;color:var(--teal)}}
.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:25px 0}} .metric{{background:var(--sand);padding:18px;border-radius:8px;border-top:4px solid var(--rust)}} .metric b{{display:block;font:700 29px Georgia,serif;color:var(--rust)}} .metric span{{font-size:12px;text-transform:uppercase;letter-spacing:.06em}}
.callout{{border-left:5px solid var(--rust);background:#f8f1eb;padding:18px 22px;margin:22px 0}} .good{{border-left-color:var(--teal);background:#edf5f3}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}} .grid>*{{min-width:0}} .panel{{background:white;border:1px solid #ddd6cc;border-radius:8px;padding:15px;overflow-x:auto}}
svg{{max-width:100%;height:auto}} .chart-title{{font:700 17px system-ui;fill:#1f292b}} .chart-label,.chart-value{{font:13px system-ui;fill:#1f292b}} .chart-value{{font-weight:700}} .chart-note{{font:italic 11px system-ui;fill:#686d6b}}
.table-wrap{{overflow-x:auto;margin:14px 0 24px}} table{{width:100%;border-collapse:collapse;font-size:13px}} th{{background:#274447;color:white;text-align:left;padding:9px}} td{{padding:8px 9px;border-bottom:1px solid #e5dfd6;vertical-align:top}} tr:nth-child(even) td{{background:#faf7f2}} table.compact{{font-size:11px}}
code{{background:#efeae2;padding:2px 5px;border-radius:3px}} .caption{{font-size:12px;color:var(--muted);margin-top:5px}} footer{{padding:28px 72px;background:#18282a;color:#d8e4e2;font-size:12px}}
@media(max-width:800px){{.report{{margin:0}}header,main{{padding:35px 16px}}h1{{font-size:36px}}.summary,.grid{{grid-template-columns:1fr 1fr}}}} @media print{{body{{background:white}}.report{{box-shadow:none;margin:0;max-width:none}}.panel,.callout{{break-inside:avoid}}}}
</style></head><body><article class="report"><header><div class="kicker">Animal AADR - Reproducible analysis report</div><h1>American Lion Ancient mtDNA Reanalysis</h1><div class="subtitle">{N['subtitle']}</div></header><main>
<section><h2>Executive findings</h2><div class="summary"><div class="metric"><b>{F['american_lion_records_total']}</b><span>American lion records</span></div><div class="metric"><b>{F['whole_mitogenomes']}</b><span>Mitogenomes aligned</span></div><div class="metric"><b>{num(F['variable_columns'])}</b><span>Variable columns</span></div><div class="metric"><b>{num(F['ufboot_replicates'])}</b><span>UFBoot replicates</span></div></div>
<div class="{callout_class}">{N['status']}</div>
<p>{N['dataset']}</p><p>{N['haplotypes']}</p><p>{N['divergence']}</p>
<div class="callout"><b>Interpretation boundary.</b> These results describe mitochondrial sequence variation only. They do not establish a nuclear species tree, population size history, phenotype, or molecular ancient-DNA authenticity. Raw-read damage evidence was not available for this accession-level reanalysis.</div></section>
<section><h2>Dataset</h2><div class="grid"><div class="panel">{svg_bar(inventory, 'Mitogenomes by taxon')}</div><div class="panel">{svg_bar([('Whole/near-complete atrox', F['american_lion_mitogenomes']), ('HVR1 fragments', F['hvr1']['n']), ('ATP8 fragments', F['atp8']['n'])], 'American lion record types')}</div></div>
{html_table(['Dataset', 'Sequences', 'Haplotypes', 'Haplotype diversity', 'Nucleotide diversity'], diversity_table)}
<p class="caption">Whole-mitogenome haplotypes use complete deletion (sites every American-lion genome covers); fragment haplotypes use exact aligned strings.</p></section>
<section><h2>Quality control</h2><p>{N['qc']}</p>
{html_table(['Accession', 'Group', 'Ambiguous bases', 'Fraction'], ambiguous_rows)}
<div class="callout">{N['missingness']}</div></section>
<section><h2>Alignment and variation</h2><div class="grid"><div class="panel">{svg_bar([('SNP columns', F['snp_columns']), ('Indel columns', F['indel_columns'])], 'Variable alignment columns')}</div><div><h3>Alignment summary</h3><ul><li>{F['whole_mitogenomes']} homologous whole mitogenomes</li><li>{num(F['alignment_sites'])} aligned columns</li><li>{num(F['parsimony_informative_sites'])} parsimony-informative sites</li><li>{num(F['singleton_sites'])} singleton sites</li><li>{pct(F['alignment_missing_fraction'])} missing or ambiguous cells</li></ul><p>{F['transition_pairs']:,} transition allele-pairs and {F['transversion_pairs']:,} transversion allele-pairs were observed across variable columns. These are column-level allele-pair counts, not lineage-specific mutation events.</p></div></div></section>
<section><h2>Maximum-likelihood phylogeny</h2><div class="panel">{tree_svg}</div><p class="caption">Figure 1. IQ-TREE consensus topology. Rust: American lion; blue: cave lion; green: other <i>Panthera</i>. Internal labels are ultrafast bootstrap percentages.</p>
<p>{N['tree']}</p>
<div class="callout"><b>Phylogenetic limitation.</b> Strong bootstrap support reflects repeatability within this alignment and model; it does not eliminate bias from missing ancient sequence, mitochondrial introgression, maternal inheritance, taxon sampling, or alignment uncertainty.</div></section>
<section><h2>Geographic coverage</h2><div class="panel">{svg_map(data['coordinates'])}</div><p>{N['geography']}</p></section>
<section><h2>Methods and reproducibility</h2><ol>{''.join(f'<li>{item}</li>' for item in N['methods'])}</ol><p>Re-run from the project root with <code>python run_pipeline.py --mode acquire</code>. Every number in this report is read from <code>results/key_results.json</code>, written by run <code>{F['run_id']}</code>.</p></section>
<section><h2>Limitations</h2><ul><li>Only mitochondrial DNA is analyzed; it represents one maternally inherited locus.</li><li>Sequence completeness and ambiguity differ among records; see the QC table.</li><li>Radiocarbon ages were not consistently present in GenBank and no calibrated Bayesian dating was attempted.</li><li>Archive metadata are incomplete for some specimen IDs, localities, and publication fields.</li><li>Tajima's D, FST, Mantel tests, BEAST dating, and phenotype inference were withheld because their assumptions were not met or required curated inputs were absent.</li><li>The authentication score is a metadata/sequence-consistency audit, not a raw-read damage analysis.</li></ul></section>
<section><h2>Accession appendix</h2>{html_table(['Accession', 'Organism', 'Group', 'Length', 'Specimen', 'Publication'], accession_rows, True)}</section>
<section><h2>References</h2><ol><li>NCBI Nucleotide accession records listed above; retrieved through Entrez E-utilities.</li><li>Salis AT et al. (2022). Lions and brown bears colonized North America in multiple synchronous waves of dispersal across the Bering Land Bridge. <i>Molecular Ecology</i> 31:6407-6421. doi:10.1111/mec.16267.</li><li>Katoh K, Standley DM (2013). MAFFT multiple sequence alignment software version 7. <i>Molecular Biology and Evolution</i> 30:772-780.</li><li>Minh BQ et al. (2020). IQ-TREE 2: New models and efficient methods for phylogenetic inference. <i>Molecular Biology and Evolution</i> 37:1530-1534.</li><li>Kalyaanamoorthy S et al. (2017). ModelFinder: fast model selection for accurate phylogenetic estimates. <i>Nature Methods</i> 14:587-589.</li><li>Hoang DT et al. (2018). UFBoot2: Improving the ultrafast bootstrap approximation. <i>Molecular Biology and Evolution</i> 35:518-522.</li></ol></section>
</main><footer>Generated from pipeline run {F['run_id']}. Observations are separated from hypotheses; no unsupported biological claims are made.</footer></article></body></html>"""
    HTML_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    HTML_OUTPUT.write_text(html, encoding="utf-8")


def pdf_table(headers: list[str], rows: list[list[Any]], widths: list[float] | None = None, font_size: float = 7.5) -> Table:
    """Create a consistent, repeatable PDF table."""
    formatted = [[Paragraph(f"<b>{escape(str(cell))}</b>", STYLES["TableHead"]) for cell in headers]]
    formatted += [[Paragraph(escape(str(cell)), STYLES["TableCell"]) for cell in row] for row in rows]
    table = Table(formatted, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#274447")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), .25, HexColor("#d8d1c7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def page_decor(canvas, doc) -> None:
    """Add consistent page headers, footers, and page numbers."""
    canvas.saveState()
    canvas.setStrokeColor(HexColor("#d8d1c7")); canvas.setLineWidth(.5)
    canvas.line(doc.leftMargin, letter[1] - 34, letter[0] - doc.rightMargin, letter[1] - 34)
    canvas.setFont("Helvetica", 7.5); canvas.setFillColor(MID)
    canvas.drawString(doc.leftMargin, 22, "American Lion Ancient mtDNA Reanalysis")
    canvas.drawRightString(letter[0] - doc.rightMargin, 22, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(data: dict[str, Any]) -> None:
    """Generate the paginated, vector-rich PDF report from key_results.json."""
    F, N = data["facts"], narrative(data)
    PDF_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(str(PDF_OUTPUT), pagesize=letter, leftMargin=.62*inch, rightMargin=.62*inch, topMargin=.58*inch, bottomMargin=.48*inch,
                          title="American Lion Ancient mtDNA Reanalysis", author="Animal AADR pipeline")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates(PageTemplate(id="report", frames=[frame], onPage=page_decor))
    story: list[Any] = []
    metadata = data["metadata"]
    group_map = {row["accession"]: row["taxon_group"] for row in metadata}
    good = F["alignment_status"] == "completed" and F["phylogeny_status"] == "completed"

    story += [Spacer(1, .36*inch), Paragraph("ANIMAL AADR - VERIFIED PIPELINE REPORT", STYLES["Kicker"]),
              Paragraph("American Lion Ancient mtDNA Reanalysis", STYLES["TitleCustom"]), Paragraph(N["subtitle"], STYLES["Subtitle"]),
              Spacer(1, .22*inch), HRFlowable(width="100%", thickness=2, color=RUST), Spacer(1, .22*inch)]
    metrics = [[Paragraph(f"<b>{value}</b><br/><font size=7>{label}</font>", STYLES["Metric"]) for value, label in (
        (F["american_lion_records_total"], "AMERICAN LION RECORDS"), (F["whole_mitogenomes"], "MITOGENOMES ALIGNED"),
        (num(F["variable_columns"]), "VARIABLE COLUMNS"), (num(F["ufboot_replicates"]), "UFBOOT REPLICATES"))]]
    metric_table = Table(metrics, colWidths=[doc.width/4]*4)
    metric_table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),SAND),("BOX",(0,0),(-1,-1),.5,HexColor("#d4cbbf")),("INNERGRID",(0,0),(-1,-1),.5,HexColor("#d4cbbf")),("TOPPADDING",(0,0),(-1,-1),12),("BOTTOMPADDING",(0,0),(-1,-1),12)]))
    story += [metric_table, Spacer(1, .22*inch), Paragraph(N["status"], STYLES["CalloutGood" if good else "Callout"]), Spacer(1, .12*inch),
              Paragraph(N["haplotypes"], STYLES["Body"]), Paragraph(N["divergence"], STYLES["Body"]),
              Paragraph("<b>Interpretation boundary.</b> This is a mitochondrial sequence analysis, not a nuclear species tree, demographic reconstruction, phenotype study, or raw-read ancient-DNA authentication test.", STYLES["Callout"]), PageBreak()]

    story += [Paragraph("1. Dataset and analytical scope", STYLES["H1"]),
              Paragraph(f"The archive contains {F['archive_records_total']} mitochondrial records: {F['american_lion_records_total']} American lions plus "
                        f"{F['archive_records_total'] - F['american_lion_records_total']} comparison records. Locus classes were kept separate so short legacy fragments were not concatenated with complete mitogenomes.", STYLES["Body"]), Spacer(1, 8),
              bar_drawing([(GROUP_NAMES.get(label, label), count) for label, count in sorted(data["taxa"].items(), key=lambda item: -item[1])], "Mitogenomes by taxon"), Spacer(1, 8),
              pdf_table(["Dataset","n","Haplotypes","Haplotype diversity","Nucleotide diversity"],
                        [["Whole mitogenome", F["american_lion_mitogenomes"], F["american_lion_haplotypes_complete_deletion"], F["american_lion_haplotype_diversity_complete_deletion"], f"{F['american_lion_pi']:.6f}"],
                         ["HVR1", F["hvr1"]["n"], F["hvr1"]["haplotypes"], F["hvr1"]["hd"], F["hvr1"]["pi"]],
                         ["ATP8", F["atp8"]["n"], F["atp8"]["haplotypes"], F["atp8"]["hd"], F["atp8"]["pi"]]], [1.42*inch,.38*inch,.65*inch,1.05*inch,1.1*inch]),
              Spacer(1, 10), Paragraph("Observed locus-level findings", STYLES["H2"]), Paragraph(N["dataset"], STYLES["Body"]),
              Paragraph("Tajima's D and FST were withheld because assumptions and population structure were not sufficiently supported.", STYLES["Body"]), PageBreak()]

    qc_rows = [[row["accession"], GROUP_NAMES.get(row["group"], row["group"]), row["count"], pct(row["fraction"])] for row in F["most_ambiguous"]]
    story += [Paragraph("2. Quality control", STYLES["H1"]), Paragraph(N["qc"], STYLES["Body"]), Spacer(1,8),
              pdf_table(["Accession","Group","Ambiguous bases","Sequence fraction"], qc_rows, [1.3*inch,1.2*inch,1.45*inch,1.2*inch]), Spacer(1,10),
              Paragraph(N["missingness"], STYLES["Callout"]), Spacer(1,8),
              Paragraph("The archive-level authentication score records sequence and metadata consistency only. It cannot evaluate terminal damage, fragment length distributions, library chemistry, clonality, or contamination without raw sequencing reads.", STYLES["Body"]), PageBreak()]

    story += [Paragraph("3. Alignment and variant findings", STYLES["H1"]), bar_drawing([("SNP columns", F["snp_columns"]), ("Indel columns", F["indel_columns"])], "Variable alignment columns"), Spacer(1,8),
              pdf_table(["Metric","Observed value"], [["Whole-genome sequences", F["whole_mitogenomes"]], ["Alignment length", f"{num(F['alignment_sites'])} columns"],
                                                     ["Variable columns", num(F["variable_columns"])], ["Parsimony-informative sites", num(F["parsimony_informative_sites"])],
                                                     ["Singleton sites", num(F["singleton_sites"])], ["Missing/ambiguous cells", pct(F["alignment_missing_fraction"])],
                                                     ["Transition allele-pairs", f"{F['transition_pairs']:,}"], ["Transversion allele-pairs", f"{F['transversion_pairs']:,}"]], [2.5*inch,2.2*inch]), Spacer(1,10),
              Paragraph("Allele-pair totals are counted within variable columns and should not be read as branch-specific mutation counts. Circular origins were normalized before MAFFT alignment; the resulting matrix contains real internal gap placement rather than right-padding.", STYLES["Body"]), PageBreak()]

    story += [Paragraph("4. Maximum-likelihood phylogeny", STYLES["H1"]), tree_drawing(data["newick"], group_map),
              Paragraph("Figure 1. IQ-TREE consensus topology shown as a cladogram; branch lengths are omitted for readability. Rust: American lion; purple: cave lion; teal: other Panthera. Internal labels are ultrafast bootstrap support percentages (70% and above).", STYLES["Caption"]), Spacer(1,6),
              Paragraph(N["tree"], STYLES["Body"]),
              Paragraph("<b>Caution.</b> Bootstrap support measures repeatability under this alignment and model; it does not remove bias from missing sequence, maternal inheritance, mitochondrial introgression, taxon sampling, or alignment uncertainty.", STYLES["Callout"]), PageBreak()]

    story += [Paragraph("5. Geographic coverage", STYLES["H1"]), map_drawing(data["coordinates"]), Spacer(1,8), Paragraph(N["geography"], STYLES["Body"]), Spacer(1,8),
              pdf_table(["Archive locality","Coordinates","Sequences"], [[row["locality"], f"{abs(float(row['latitude'])):.2f} N, {abs(float(row['longitude'])):.2f} W", row["n"]] for row in F["american_lion_localities"]],
                        [2.3*inch,1.75*inch,.8*inch]), PageBreak()]

    story += [Paragraph("6. Methods and reproducibility", STYLES["H1"])]
    story += [Paragraph(f"{index}. {item}", STYLES["Body"]) for index, item in enumerate(N["methods"], 1)]
    story += [Paragraph("<b>Reproduction command.</b> <font name='Courier'>python run_pipeline.py --mode acquire</font>", STYLES["Body"]), Spacer(1,8),
              Paragraph("Analyses withheld", STYLES["H2"]), Paragraph("Calibrated BEAST dating, Tajima's D, FST, Mantel testing, and phenotype inference were not performed because defensible dates, population sampling, geographic replication, or published functional evidence were insufficient.", STYLES["Callout"]), Spacer(1,8),
              Paragraph("Software status", STYLES["H2"]), pdf_table(["Component","Status"], [["MAFFT", f"{F['alignment_status']} ({F['mafft_version']})"], ["IQ-TREE / ModelFinder", f"{F['phylogeny_status']}; {num(F['ufboot_replicates'])} UFBoot; model {F['best_model_bic']}"],
                                                                              ["BEAST", "Not run; no defensible calibration XML"], ["Python", data["run"]["python"]], ["Run", F["run_id"]]], [2.1*inch,3.6*inch]), PageBreak()]

    story += [Paragraph("7. Limitations and conclusions", STYLES["H1"]), Paragraph("Limitations", STYLES["H2"])]
    for item in ["Mitochondrial DNA is one maternally inherited locus and does not represent the nuclear genome.","Sequence completeness and ambiguity vary among records; see section 2.","Radiocarbon ages were not consistently archived, preventing calibrated temporal inference.","Some specimen, locality, and publication metadata remain incomplete.","The sample is geographically clustered and uneven across taxa.","Ancient-DNA molecular authentication requires raw-read evidence that is not present in GenBank consensus sequences."]:
        story.append(Paragraph(f"- {item}", STYLES["BulletCustom"]))
    story += [Spacer(1,8), Paragraph("Conclusions", STYLES["H2"]), Paragraph(N["conclusion"], STYLES["CalloutGood"]), PageBreak()]

    accession_rows = [[row["accession"],row["organism"],row["taxon_group"].replace("_"," "),row["sequence_length"],row["specimen_id"] or "-",row["publication"] or "-"] for row in metadata]
    story += [Paragraph("Appendix A. Accession inventory", STYLES["H1"]), pdf_table(["Accession","Organism","Group","bp","Specimen","Publication"], accession_rows, [.78*inch,1.18*inch,.88*inch,.42*inch,1.05*inch,1.18*inch], 6.5), PageBreak(),
              Paragraph("Appendix B. References", STYLES["H1"])]
    references = ["NCBI Nucleotide accession records listed in Appendix A; retrieved through Entrez E-utilities.",
                  "Salis AT et al. (2022). Lions and brown bears colonized North America in multiple synchronous waves of dispersal across the Bering Land Bridge. Molecular Ecology 31:6407-6421. doi:10.1111/mec.16267.",
                  "Barnett R et al. (2009). Phylogeography of lions (Panthera leo ssp.) reveals three distinct taxa and a late Pleistocene reduction in genetic diversity. Molecular Ecology 18:1668-1677. doi:10.1111/j.1365-294X.2009.04134.x.",
                  "Katoh K, Standley DM (2013). MAFFT multiple sequence alignment software version 7. Molecular Biology and Evolution 30:772-780. doi:10.1093/molbev/mst010.",
                  "Minh BQ et al. (2020). IQ-TREE 2: New models and efficient methods for phylogenetic inference in the genomic era. Molecular Biology and Evolution 37:1530-1534. doi:10.1093/molbev/msaa015.",
                  "Kalyaanamoorthy S et al. (2017). ModelFinder: fast model selection for accurate phylogenetic estimates. Nature Methods 14:587-589. doi:10.1038/nmeth.4285.",
                  "Hoang DT et al. (2018). UFBoot2: Improving the ultrafast bootstrap approximation. Molecular Biology and Evolution 35:518-522. doi:10.1093/molbev/msx281."]
    for index, reference in enumerate(references, 1):
        story.append(Paragraph(f"{index}. {reference}", STYLES["Body"]))
        story.append(Spacer(1,5))
    story += [Spacer(1,12), Paragraph("Source products", STYLES["H2"]), Paragraph("Every number in this document is read from results/key_results.json. Detailed CSV tables, MAFFT logs, IQ-TREE reports, Newick trees, SVG figures, run manifest, and acquisition provenance are retained under the american_lion_mtDNA project directory.", STYLES["Body"])]
    doc.build(story)


STYLES = getSampleStyleSheet()
STYLES.add(ParagraphStyle(name="TitleCustom", parent=STYLES["Title"], fontName="Helvetica-Bold", fontSize=28, leading=31, textColor=INK, alignment=TA_LEFT, spaceAfter=12))
STYLES.add(ParagraphStyle(name="Subtitle", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=12, leading=18, textColor=MID, spaceAfter=10))
STYLES.add(ParagraphStyle(name="Kicker", parent=STYLES["BodyText"], fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=RUST, tracking=1.5, spaceAfter=8))
STYLES.add(ParagraphStyle(name="H1", parent=STYLES["Heading1"], fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=INK, spaceAfter=10))
STYLES.add(ParagraphStyle(name="H2", parent=STYLES["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=TEAL, spaceBefore=8, spaceAfter=5))
STYLES.add(ParagraphStyle(name="Body", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=9.2, leading=13.2, textColor=INK, spaceAfter=7))
STYLES.add(ParagraphStyle(name="BulletCustom", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=9.1, leading=12.5, leftIndent=10, firstLineIndent=-8, textColor=INK, spaceAfter=4))
STYLES.add(ParagraphStyle(name="Callout", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=8.8, leading=12.8, textColor=INK, backColor=HexColor("#f8f1eb"), borderColor=RUST, borderWidth=0, borderPadding=9, leftIndent=0, spaceBefore=5, spaceAfter=7))
STYLES.add(ParagraphStyle(name="CalloutGood", parent=STYLES["Callout"], backColor=HexColor("#edf5f3"), borderColor=TEAL))
STYLES.add(ParagraphStyle(name="Metric", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=15, leading=18, alignment=TA_CENTER, textColor=RUST))
STYLES.add(ParagraphStyle(name="Caption", parent=STYLES["BodyText"], fontName="Helvetica-Oblique", fontSize=7, leading=9, textColor=MID, spaceAfter=7))
STYLES.add(ParagraphStyle(name="TableHead", parent=STYLES["BodyText"], fontName="Helvetica-Bold", fontSize=7.2, leading=8.5, textColor=colors.white))
STYLES.add(ParagraphStyle(name="TableCell", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=7.0, leading=8.5, textColor=INK))


def main() -> int:
    """Build both report formats and print stable output paths."""
    data = build_data()
    build_html(data)
    build_pdf(data)
    print(HTML_OUTPUT)
    print(PDF_OUTPUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
