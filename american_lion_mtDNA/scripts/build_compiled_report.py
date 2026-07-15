#!/usr/bin/env python3
"""Build the self-contained American lion mtDNA HTML and PDF reports."""
from __future__ import annotations

import csv
from collections import Counter
from html import escape
import json
from pathlib import Path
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
PDF_OUTPUT = ROOT.parent / "output" / "pdf" / "american_lion_mtdna_compiled_report.pdf"
HTML_OUTPUT = ROOT / "reports" / "american_lion_mtdna_compiled_report.html"

INK = HexColor("#1f292b")
RUST = HexColor("#a94f2b")
TEAL = HexColor("#176d75")
PURPLE = HexColor("#625c8c")
SAND = HexColor("#f2ece3")
PALE = HexColor("#f8f6f1")
MID = HexColor("#7b7770")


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
    width, height = 500, max(300, 28 + len(leaves) * 19)
    drawing = Drawing(width, height)
    left, branch_width = 12, 330
    palette = {"american_lion": RUST, "cave_lion": PURPLE}

    def point(node: dict[str, Any]) -> tuple[float, float]:
        x = left + (branch_width if not node["children"] else node["depth"] / max_depth * branch_width)
        return x, height - 18 - node["y_index"] * 19

    def draw(node: dict[str, Any], parent_x: float | None = None) -> None:
        x, y = point(node)
        if parent_x is not None:
            drawing.add(Line(parent_x, y, x, y, strokeColor=INK, strokeWidth=.6))
        if node["children"]:
            child_y = [point(child)[1] for child in node["children"]]
            drawing.add(Line(x, min(child_y), x, max(child_y), strokeColor=INK, strokeWidth=.6))
            if node["label"].isdigit():
                drawing.add(String(x + 2, y + 2, node["label"], fontName="Helvetica", fontSize=6.5, fillColor=MID))
            for child in node["children"]:
                draw(child, x)
        else:
            group = group_by_accession.get(node["label"][:10], "comparison")
            colour = palette.get(group, TEAL)
            drawing.add(Circle(x, y, 2.1, fillColor=colour, strokeColor=None))
            drawing.add(String(x + 5, y - 3, node["label"], fontName="Helvetica", fontSize=7.2, fillColor=colour))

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
    coordinates = read_csv("results/geography/specimen_coordinates.csv")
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
        "newick": (ROOT / "results/phylogeny/american_lion_ml.contree").read_text(encoding="utf-8").strip(),
        "taxa": Counter(row["taxon_group"] for row in metadata),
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


def build_html(data: dict[str, Any]) -> None:
    """Write a self-contained HTML report with inline vector figures."""
    metadata = data["metadata"]
    american = [row for row in metadata if row["taxon_group"] == "american_lion"]
    ambiguous = sorted((row for row in data["qc"] if row["category"] == "ambiguity"), key=lambda row: float(row["score"] or 0), reverse=True)
    tree_svg = (ROOT / "figures/phylogenetic_tree.svg").read_text(encoding="utf-8")
    inventory = [(label.replace("_", " ").title(), count) for label, count in data["taxa"].items()]
    accession_rows = [[row["accession"], row["organism"], row["taxon_group"].replace("_", " "), row["sequence_length"], row["specimen_id"] or "-", row["publication"] or "-"] for row in metadata]
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>American Lion Ancient mtDNA Reanalysis - Compiled Report</title>
<style>
:root{{--ink:#1f292b;--rust:#a94f2b;--teal:#176d75;--sand:#f2ece3;--paper:#fffdfa;--muted:#686d6b}}
*{{box-sizing:border-box}} body{{margin:0;background:#e9e5de;color:var(--ink);font:16px/1.58 system-ui,-apple-system,Segoe UI,sans-serif}}
.report{{max-width:1120px;margin:28px auto;background:var(--paper);box-shadow:0 14px 45px #302a241e}}
header{{padding:70px 72px 60px;background:linear-gradient(135deg,#18282a,#274447);color:white;position:relative;overflow:hidden}}
header:after{{content:"";position:absolute;width:340px;height:340px;border:60px solid #ffffff10;border-radius:50%;right:-110px;top:-140px}}
.kicker{{text-transform:uppercase;letter-spacing:.18em;color:#e1b89f;font-weight:700;font-size:12px}} h1{{font:700 46px/1.08 Georgia,serif;max-width:780px;margin:14px 0 18px}} .subtitle{{max-width:760px;color:#d8e4e2;font-size:19px}}
main{{padding:45px 72px 80px}} h2{{font:700 29px Georgia,serif;margin:48px 0 14px;border-bottom:2px solid var(--sand);padding-bottom:9px}} h3{{font-size:19px;margin:28px 0 9px;color:var(--teal)}}
.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:25px 0}} .metric{{background:var(--sand);padding:18px;border-radius:8px;border-top:4px solid var(--rust)}} .metric b{{display:block;font:700 29px Georgia,serif;color:var(--rust)}} .metric span{{font-size:12px;text-transform:uppercase;letter-spacing:.06em}}
.callout{{border-left:5px solid var(--rust);background:#f8f1eb;padding:18px 22px;margin:22px 0}} .good{{border-left-color:var(--teal);background:#edf5f3}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-items:start}} .panel{{background:white;border:1px solid #ddd6cc;border-radius:8px;padding:15px}}
svg{{width:100%;height:auto}} .chart-title{{font:700 17px system-ui;fill:#1f292b}} .chart-label,.chart-value{{font:13px system-ui;fill:#1f292b}} .chart-value{{font-weight:700}} .chart-note{{font:italic 11px system-ui;fill:#686d6b}}
.table-wrap{{overflow-x:auto;margin:14px 0 24px}} table{{width:100%;border-collapse:collapse;font-size:13px}} th{{background:#274447;color:white;text-align:left;padding:9px}} td{{padding:8px 9px;border-bottom:1px solid #e5dfd6;vertical-align:top}} tr:nth-child(even) td{{background:#faf7f2}} table.compact{{font-size:11px}}
code{{background:#efeae2;padding:2px 5px;border-radius:3px}} .caption{{font-size:12px;color:var(--muted);margin-top:5px}} footer{{padding:28px 72px;background:#18282a;color:#d8e4e2;font-size:12px}}
@media(max-width:800px){{.report{{margin:0}}header,main{{padding:35px 24px}}h1{{font-size:36px}}.summary,.grid{{grid-template-columns:1fr 1fr}}}} @media print{{body{{background:white}}.report{{box-shadow:none;margin:0;max-width:none}}.panel,.callout{{break-inside:avoid}}}}
</style></head><body><article class="report"><header><div class="kicker">Animal AADR - Reproducible analysis report</div><h1>American Lion Ancient mtDNA Reanalysis</h1><div class="subtitle">A compiled analysis of all 18 NCBI-indexed <i>Panthera leo atrox</i> mitochondrial records, with cave-lion and living <i>Panthera</i> comparisons.</div></header><main>
<section><h2>Executive findings</h2><div class="summary"><div class="metric"><b>18</b><span>American lion records</span></div><div class="metric"><b>19</b><span>Whole genomes aligned</span></div><div class="metric"><b>3,763</b><span>Variable columns</span></div><div class="metric"><b>1,000</b><span>UFBoot replicates</span></div></div>
<div class="callout good"><b>Completed result.</b> MAFFT alignment and IQ-TREE maximum-likelihood inference both completed successfully. ModelFinder selected <b>TPM2u+F+G4</b> according to BIC.</div>
<p>The archive contains 11 whole or near-complete American-lion mitogenomes, four control-region haplotypes, and three partial ATP8 sequences. The whole-mitogenome American-lion subset has nucleotide diversity <b>{data['diversity']['nucleotide_diversity_p_distance']}</b>. All four legacy HVR1 records are distinct, whereas the three 143-bp ATP8 fragments are identical over their aligned region.</p>
<div class="callout"><b>Interpretation boundary.</b> These results describe mitochondrial sequence variation only. They do not establish a nuclear species tree, population size history, phenotype, or molecular ancient-DNA authenticity. Raw-read damage evidence was not available for this accession-level reanalysis.</div></section>
<section><h2>Dataset</h2><div class="grid"><div class="panel">{svg_bar(inventory,'NCBI records by taxon')}</div><div class="panel">{svg_bar([('Whole/near-complete atrox',11),('HVR1 fragments',4),('ATP8 fragments',3)],'American lion record types')}</div></div>
{html_table(['Dataset','Sequences','Haplotypes','Haplotype diversity','Nucleotide diversity'],[['Whole mitogenome',data['diversity']['n_sequences'],data['diversity']['n_haplotypes'],data['diversity']['haplotype_diversity'],data['diversity']['nucleotide_diversity_p_distance']],['HVR1',data['hvr1']['n_sequences'],data['hvr1']['n_haplotypes'],data['hvr1']['haplotype_diversity'],data['hvr1']['nucleotide_diversity_p_distance']],['ATP8',data['atp8']['n_sequences'],data['atp8']['n_haplotypes'],data['atp8']['haplotype_diversity'],data['atp8']['nucleotide_diversity_p_distance']]])}</section>
<section><h2>Quality control</h2><p>The automated audit emitted {len(data['qc'])} warnings: {data['qc_types'][('ambiguity','warning')]} ambiguity warnings and {data['qc_types'][('metadata','warning')]} missing-metadata warnings. No unsupported alphabet characters or exact-sequence duplicates were found in the whole-mitogenome matrix.</p>
{html_table(['Accession','Ambiguous bases','Fraction'],[[row['accession'],row['message'].split(' ')[0],f"{float(row['score'])*100:.2f}%"] for row in ambiguous[:10]])}
<div class="callout"><b>Highest missingness:</b> cave-lion accessions PV930010.1 (23.07%) and PV930009.1 (14.95%). IQ-TREE's composition chi-square test also flagged PV930010.1. One near-zero internal branch was reported and should be treated cautiously.</div></section>
<section><h2>Alignment and variation</h2><div class="grid"><div class="panel">{svg_bar([('SNP columns',data['variant_types']['snp']),('Indel columns',data['variant_types']['indel'])],'Variable alignment columns')}</div><div><h3>Alignment summary</h3><ul><li>19 homologous whole mitogenomes</li><li>17,392 aligned columns</li><li>234 all-gap or ambiguity-only sites</li><li>1,463 parsimony-informative sites</li><li>1,504 singleton sites</li></ul><p>{data['transition_pairs']:,} transition allele-pairs and {data['transversion_pairs']:,} transversion allele-pairs were observed across variable columns. These are column-level allele-pair counts, not lineage-specific mutation events.</p></div></div></section>
<section><h2>Maximum-likelihood phylogeny</h2><div class="panel">{tree_svg}</div><p class="caption">Figure 1. Unrooted IQ-TREE consensus topology. Orange: American lion; purple: cave lion; teal: other <i>Panthera</i>. Internal labels are ultrafast bootstrap percentages.</p>
<p>ModelFinder selected TPM2u+F+G4. The ML analysis used 1,000 ultrafast bootstrap replicates and produced a total tree length of 0.3035 substitutions per site. The two cave-lion records cluster together with 100% UFBoot support; the African- and Asiatic-lion comparison genomes also form a 100%-supported pair. American-lion mitogenomes occupy several mitochondrial sublineages in this unrooted analysis.</p>
<div class="callout"><b>Phylogenetic limitation.</b> Strong bootstrap support reflects repeatability within this alignment and model; it does not eliminate bias from missing ancient sequence, mitochondrial introgression, maternal inheritance, taxon sampling, or alignment uncertainty.</div></section>
<section><h2>Geographic coverage</h2><div class="panel">{svg_map(data['coordinates'])}</div><p>Eleven American-lion mitogenomes have archive coordinates: six from Natural Trap Cave, Wyoming (44.97 N, 108.19 W), four from the Edmonton-area Consolidated Pit 48 (53.64 N, 113.28 W), and one from Sixtymile, Canada (63.99 N, 140.78 W). This clustering makes formal isolation-by-distance testing underpowered and geographically biased.</p></section>
<section><h2>Methods and reproducibility</h2><ol><li>NCBI Entrez E-utilities retrieval using the archive taxon name <i>Panthera leo atrox</i>.</li><li>Separation of whole mitogenomes, HVR1, and ATP8; circular-origin normalization for differently rotated mitochondrial records.</li><li>MAFFT 7.526 FFT-NS-2 multiple sequence alignment.</li><li>Column-level SNP/indel summaries and comparable-base p-distances.</li><li>IQ-TREE 2.4.0 ModelFinder plus maximum likelihood and 1,000 UFBoot replicates using four threads.</li></ol><p>Re-run from the project root with <code>python run_pipeline.py --mode acquire</code>. Downloaded data, logs, matrices, trees, and machine-readable results remain in their standard project directories.</p></section>
<section><h2>Limitations</h2><ul><li>Only mitochondrial DNA is analyzed; it represents one maternally inherited locus.</li><li>Sequence completeness and ambiguity differ sharply among records, especially the two cave-lion genomes.</li><li>Radiocarbon ages were not consistently present in GenBank and no calibrated Bayesian dating was attempted.</li><li>Archive metadata are incomplete for some specimen IDs, localities, and publication fields.</li><li>Tajima's D, FST, Mantel tests, BEAST dating, and phenotype inference were withheld because their assumptions were not met or required curated inputs were absent.</li><li>The authentication score is a metadata/sequence-consistency audit, not a raw-read damage analysis.</li></ul></section>
<section><h2>Accession appendix</h2>{html_table(['Accession','Organism','Group','Length','Specimen','Publication'],accession_rows,True)}</section>
<section><h2>References</h2><ol><li>NCBI Nucleotide accession records listed above; retrieved through Entrez E-utilities.</li><li>Katoh K, Standley DM (2013). MAFFT multiple sequence alignment software version 7. <i>Molecular Biology and Evolution</i> 30:772-780.</li><li>Minh BQ et al. (2020). IQ-TREE 2: New models and efficient methods for phylogenetic inference. <i>Molecular Biology and Evolution</i> 37:1530-1534.</li><li>Kalyaanamoorthy S et al. (2017). ModelFinder: fast model selection for accurate phylogenetic estimates. <i>Nature Methods</i> 14:587-589.</li><li>Hoang DT et al. (2018). UFBoot2: Improving the ultrafast bootstrap approximation. <i>Molecular Biology and Evolution</i> 35:518-522.</li></ol></section>
</main><footer>Generated from the verified local pipeline run. Observations are separated from hypotheses; no unsupported biological claims are made.</footer></article></body></html>"""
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
    """Generate the paginated, vector-rich PDF report."""
    PDF_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(str(PDF_OUTPUT), pagesize=letter, leftMargin=.62*inch, rightMargin=.62*inch, topMargin=.58*inch, bottomMargin=.48*inch,
                          title="American Lion Ancient mtDNA Reanalysis", author="Animal AADR pipeline")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates(PageTemplate(id="report", frames=[frame], onPage=page_decor))
    story: list[Any] = []
    metadata = data["metadata"]
    ambiguous = sorted((row for row in data["qc"] if row["category"] == "ambiguity"), key=lambda row: float(row["score"] or 0), reverse=True)
    group_map = {row["accession"][:10]: row["taxon_group"] for row in metadata}

    story += [Spacer(1, .36*inch), Paragraph("ANIMAL AADR - VERIFIED PIPELINE REPORT", STYLES["Kicker"]),
              Paragraph("American Lion Ancient mtDNA Reanalysis", STYLES["TitleCustom"]),
              Paragraph("A compiled analysis of all 18 NCBI-indexed <i>Panthera leo atrox</i> mitochondrial records, with cave-lion and living <i>Panthera</i> comparisons.", STYLES["Subtitle"]),
              Spacer(1, .22*inch), HRFlowable(width="100%", thickness=2, color=RUST), Spacer(1, .22*inch)]
    metrics = [[Paragraph("<b>18</b><br/><font size=7>AMERICAN LION RECORDS</font>", STYLES["Metric"]), Paragraph("<b>19</b><br/><font size=7>WHOLE GENOMES ALIGNED</font>", STYLES["Metric"]), Paragraph("<b>3,763</b><br/><font size=7>VARIABLE COLUMNS</font>", STYLES["Metric"]), Paragraph("<b>1,000</b><br/><font size=7>UFBOOT REPLICATES</font>", STYLES["Metric"])]]
    metric_table = Table(metrics, colWidths=[doc.width/4]*4)
    metric_table.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),SAND),("BOX",(0,0),(-1,-1),.5,HexColor("#d4cbbf")),("INNERGRID",(0,0),(-1,-1),.5,HexColor("#d4cbbf")),("TOPPADDING",(0,0),(-1,-1),12),("BOTTOMPADDING",(0,0),(-1,-1),12)]))
    story += [metric_table, Spacer(1, .22*inch), Paragraph("<b>Completed result.</b> MAFFT and IQ-TREE both completed successfully. ModelFinder selected <b>TPM2u+F+G4</b> by BIC. The whole-mitogenome American-lion subset has nucleotide diversity <b>0.003514</b>.", STYLES["CalloutGood"]),
              Spacer(1, .12*inch), Paragraph("<b>Interpretation boundary.</b> This is a mitochondrial sequence analysis, not a nuclear species tree, demographic reconstruction, phenotype study, or raw-read ancient-DNA authentication test.", STYLES["Callout"]), PageBreak()]

    story += [Paragraph("1. Dataset and analytical scope", STYLES["H1"]), Paragraph("The archive contains 26 mitochondrial records: 18 American lions plus eight comparison records. Locus classes were kept separate so short legacy fragments were not concatenated with complete mitogenomes.", STYLES["Body"]), Spacer(1, 8),
              bar_drawing([(label.replace("_"," ").title(), count) for label,count in data["taxa"].items()], "NCBI records by taxon"), Spacer(1, 8),
              pdf_table(["Dataset","n","Haplotypes","Haplotype diversity","Nucleotide diversity"], [["Whole mitogenome",data['diversity']['n_sequences'],data['diversity']['n_haplotypes'],data['diversity']['haplotype_diversity'],data['diversity']['nucleotide_diversity_p_distance']],["HVR1",data['hvr1']['n_sequences'],data['hvr1']['n_haplotypes'],data['hvr1']['haplotype_diversity'],data['hvr1']['nucleotide_diversity_p_distance']],["ATP8",data['atp8']['n_sequences'],data['atp8']['n_haplotypes'],data['atp8']['haplotype_diversity'],data['atp8']['nucleotide_diversity_p_distance']]], [1.42*inch,.38*inch,.65*inch,1.05*inch,1.1*inch]),
              Spacer(1, 10), Paragraph("Observed locus-level findings", STYLES["H2"]), Paragraph("All 11 whole or near-complete American-lion mitogenomes are distinct in the gapped alignment. All four HVR1 records are distinct (h = 1.0; pi = 0.018388). The three 143-bp ATP8 fragments are identical over their aligned region (h = 0; pi = 0). Tajima's D and FST were withheld because assumptions and population structure were not sufficiently supported.", STYLES["Body"]), PageBreak()]

    qc_rows = [[row["accession"], row["message"].split(" ")[0], f"{float(row['score'])*100:.2f}%"] for row in ambiguous[:12]]
    story += [Paragraph("2. Quality control", STYLES["H1"]), Paragraph(f"The automated audit emitted {len(data['qc'])} warnings: 14 ambiguity warnings and 20 missing-metadata warnings. No unsupported alphabet characters or exact-sequence duplicates were found in the whole-mitogenome matrix.", STYLES["Body"]), Spacer(1,8),
              pdf_table(["Accession","Ambiguous bases","Sequence fraction"], qc_rows, [1.45*inch,1.45*inch,1.2*inch]), Spacer(1,10),
              Paragraph("<b>Key concern.</b> Cave-lion PV930010.1 contains 3,864 non-ACGT positions (23.07%) and failed IQ-TREE's composition chi-square test. PV930009.1 contains 2,506 non-ACGT positions (14.95%). These records remain informative but their placement and branch support need conservative interpretation.", STYLES["Callout"]), Spacer(1,8),
              Paragraph("The archive-level authentication score records sequence and metadata consistency only. It cannot evaluate terminal damage, fragment length distributions, library chemistry, clonality, or contamination without raw sequencing reads.", STYLES["Body"]), PageBreak()]

    story += [Paragraph("3. Alignment and variant findings", STYLES["H1"]), bar_drawing([("SNP columns",data['variant_types']['snp']),("Indel columns",data['variant_types']['indel'])],"Variable alignment columns"), Spacer(1,8),
              pdf_table(["Metric","Observed value"], [["Whole-genome sequences","19"],["Alignment length","17,392 columns"],["Variable columns","3,763"],["Parsimony-informative sites","1,463"],["Singleton sites","1,504"],["All-gap/ambiguity-only sites","234"],["Transition allele-pairs",f"{data['transition_pairs']:,}"],["Transversion allele-pairs",f"{data['transversion_pairs']:,}"]], [2.5*inch,2.2*inch]), Spacer(1,10),
              Paragraph("Allele-pair totals are counted within variable columns and should not be read as branch-specific mutation counts. Circular origins were normalized before MAFFT alignment; the resulting matrix contains real internal gap placement rather than right-padding.", STYLES["Body"]), PageBreak()]

    story += [Paragraph("4. Maximum-likelihood phylogeny", STYLES["H1"]), tree_drawing(data["newick"], group_map), Paragraph("Figure 1. Unrooted IQ-TREE consensus topology shown as a cladogram; branch lengths are omitted for readability. Orange: American lion; purple: cave lion; teal: other Panthera. Internal labels are 1,000-replicate ultrafast bootstrap support percentages.", STYLES["Caption"]), Spacer(1,6),
              Paragraph("ModelFinder selected TPM2u+F+G4. The inferred tree has total length 0.3035 substitutions per site. The two cave-lion records cluster with 100% UFBoot support; the African- and Asiatic-lion genomes also form a 100%-supported pair. American-lion mitogenomes occupy several mitochondrial sublineages in this unrooted alignment.", STYLES["Body"]),
              Paragraph("<b>Caution.</b> One near-zero internal branch was reported. Bootstrap support measures repeatability under this alignment and model; it does not remove bias from missing sequence, maternal inheritance, mitochondrial introgression, taxon sampling, or alignment uncertainty.", STYLES["Callout"]), PageBreak()]

    story += [Paragraph("5. Geographic coverage", STYLES["H1"]), map_drawing(data["coordinates"]), Spacer(1,8), Paragraph("Eleven American-lion mitogenomes have GenBank coordinates: six from Natural Trap Cave, Wyoming; four from Consolidated Pit 48 near Edmonton; and one from Sixtymile, Canada. The strong geographic clustering makes a Mantel isolation-by-distance analysis underpowered and potentially misleading, so it was not run.", STYLES["Body"]), Spacer(1,8),
              pdf_table(["Archive locality","Coordinates","Sequences"], [["Natural Trap Cave, Wyoming","44.97 N, 108.19 W","6"],["Consolidated Pit 48, Edmonton","53.64 N, 113.28 W","4"],["Sixtymile, Canada","63.99 N, 140.78 W","1"]], [2.3*inch,1.75*inch,.8*inch]), PageBreak()]

    story += [Paragraph("6. Methods and reproducibility", STYLES["H1"]), Paragraph("<b>Acquisition.</b> NCBI Entrez E-utilities using the archive taxon name <i>Panthera leo atrox</i>. All accession-level source URLs and metadata were retained.", STYLES["Body"]), Paragraph("<b>Preparation.</b> Whole mitogenomes, HVR1, and ATP8 were separated. Differently rotated circular genomes were normalized to a shared conserved origin.", STYLES["Body"]), Paragraph("<b>Alignment.</b> MAFFT 7.526, FFT-NS-2 strategy. FASTA, PHYLIP, and NEXUS matrices were emitted.", STYLES["Body"]), Paragraph("<b>Inference.</b> IQ-TREE 2.4.0, ModelFinder, 1,000 UFBoot replicates, four threads. Best-fit model by BIC: TPM2u+F+G4.", STYLES["Body"]), Paragraph("<b>Reproduction command.</b> <font name='Courier'>python run_pipeline.py --mode acquire</font>", STYLES["Body"]), Spacer(1,8),
              Paragraph("Analyses withheld", STYLES["H2"]), Paragraph("Calibrated BEAST dating, Tajima's D, FST, Mantel testing, and phenotype inference were not performed because defensible dates, population sampling, geographic replication, or published functional evidence were insufficient.", STYLES["Callout"]), Spacer(1,8),
              Paragraph("Software status", STYLES["H2"]), pdf_table(["Component","Status"], [["MAFFT","Completed for whole mtDNA, HVR1, and ATP8"],["IQ-TREE / ModelFinder","Completed; 1,000 UFBoot"],["BEAST","Not run; no defensible calibration XML"],["Python",data['run']['python']]], [2.1*inch,3.2*inch]), PageBreak()]

    story += [Paragraph("7. Limitations and conclusions", STYLES["H1"]), Paragraph("Limitations", STYLES["H2"])]
    for item in ["Mitochondrial DNA is one maternally inherited locus and does not represent the nuclear genome.","Sequence completeness and ambiguity vary markedly, especially in the cave-lion comparison records.","Radiocarbon ages were not consistently archived, preventing calibrated temporal inference.","Some specimen, locality, and publication metadata remain incomplete.","The sample is geographically clustered and uneven across taxa.","Ancient-DNA molecular authentication requires raw-read evidence that is not present in GenBank consensus sequences."]:
        story.append(Paragraph(f"- {item}", STYLES["BulletCustom"]))
    story += [Spacer(1,8), Paragraph("Conclusions", STYLES["H2"]), Paragraph("The verified run demonstrates substantial, structured mitochondrial variation among public American-lion records while preserving strong analytical limits. Whole-mitogenome pi is 0.003514; all four legacy HVR1 records are distinct; and the three available ATP8 fragments are identical. The ML tree is reproducible under the selected model, but it should be treated as a mitochondrial genealogy, not a definitive species or population-history reconstruction.", STYLES["CalloutGood"]), PageBreak()]

    accession_rows = [[row["accession"],row["organism"],row["taxon_group"].replace("_"," "),row["sequence_length"],row["specimen_id"] or "-",row["publication"] or "-"] for row in metadata]
    story += [Paragraph("Appendix A. Accession inventory", STYLES["H1"]), pdf_table(["Accession","Organism","Group","bp","Specimen","Publication"], accession_rows, [.78*inch,1.18*inch,.88*inch,.42*inch,1.05*inch,1.18*inch], 6.5), PageBreak(),
              Paragraph("Appendix B. References", STYLES["H1"])]
    references = ["NCBI Nucleotide accession records listed in Appendix A; retrieved through Entrez E-utilities.","Katoh K, Standley DM (2013). MAFFT multiple sequence alignment software version 7. Molecular Biology and Evolution 30:772-780. doi:10.1093/molbev/mst010.","Minh BQ et al. (2020). IQ-TREE 2: New models and efficient methods for phylogenetic inference in the genomic era. Molecular Biology and Evolution 37:1530-1534. doi:10.1093/molbev/msaa015.","Kalyaanamoorthy S et al. (2017). ModelFinder: fast model selection for accurate phylogenetic estimates. Nature Methods 14:587-589. doi:10.1038/nmeth.4285.","Hoang DT et al. (2018). UFBoot2: Improving the ultrafast bootstrap approximation. Molecular Biology and Evolution 35:518-522. doi:10.1093/molbev/msx281."]
    for index, reference in enumerate(references, 1):
        story.append(Paragraph(f"{index}. {reference}", STYLES["Body"]))
        story.append(Spacer(1,5))
    story += [Spacer(1,12), Paragraph("Source products", STYLES["H2"]), Paragraph("Detailed CSV tables, MAFFT logs, IQ-TREE reports, Newick trees, SVG figures, run manifest, and acquisition provenance are retained under the local american_lion_mtDNA project directory.", STYLES["Body"])]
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
