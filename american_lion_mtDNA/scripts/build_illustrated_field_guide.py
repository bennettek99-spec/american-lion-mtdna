#!/usr/bin/env python3
"""Create an illustrated field guide that joins the completed mtDNA run to fossil evidence.

All biological statements distinguish direct fossil evidence, comparative inference,
and artistic reconstruction.  Image sources and licences are printed in the PDF.
"""
from __future__ import annotations

import csv
import json
from html import escape
from pathlib import Path
import sys
from typing import Any

from reportlab.lib import colors
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    BaseDocTemplate, Frame, HRFlowable, Image, PageBreak, PageTemplate,
    Paragraph, Spacer, Table, TableStyle,
)
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
OUT = WORKSPACE / "output" / "pdf" / "american_lion_illustrated_field_guide.pdf"
ASSETS = ROOT / "assets" / "illustrated_report"
sys.path.insert(0, str(ROOT))
from animal_aadr.facts import collect_facts  # noqa: E402

# Every molecular number in this guide comes from the latest pipeline run.
F = collect_facts(ROOT)


QC_PARTS = ", ".join(f"{count} {key.replace('_', ' ')}" for key, count in sorted(F["qc_counts"].items()))


def pct(value, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value * 100:.{digits}f}%"


def n(value) -> str:
    return f"{value:,}" if isinstance(value, int) else str(value)


def clade_text(group: str) -> str:
    info = F.get("clades", {}).get(group) or {}
    if info.get("monophyletic") and str(info.get("support", "")).isdigit():
        return f"{info['support']}% UFBoot"
    return "monophyletic" if info.get("monophyletic") else "not monophyletic"

INK = HexColor("#17252a")
FOREST = HexColor("#23564e")
OCHRE = HexColor("#a8552d")
SAND = HexColor("#efe9de")
PALE = HexColor("#faf8f3")
MUTED = HexColor("#65706c")
VIOLET = HexColor("#695c8f")


def csv_rows(relative: str) -> list[dict[str, str]]:
    with (ROOT / relative).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def json_data(relative: str) -> Any:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def photo(filename: str, width: float, height: float) -> Image:
    """Fit a source-credited raster image inside an allotted rectangle."""
    path = ASSETS / filename
    image = ImageReader(str(path))
    iw, ih = image.getSize()
    scale = min(width / iw, height / ih)
    item = Image(str(path), iw * scale, ih * scale)
    item.hAlign = "CENTER"
    return item


def card(items: list[tuple[str, str]], width: float) -> Table:
    cells = [[Paragraph(f"<b>{value}</b><br/><font size='6.5'>{label.upper()}</font>", STYLES["Metric"])
              for label, value in items]]
    table = Table(cells, colWidths=[width / len(items)] * len(items))
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SAND), ("BOX", (0, 0), (-1, -1), .4, HexColor("#d5cbbb")),
        ("INNERGRID", (0, 0), (-1, -1), .4, HexColor("#d5cbbb")),
        ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
    ]))
    return table


def table(headers: list[str], rows: list[list[Any]], widths: list[float]) -> Table:
    data = [[Paragraph(f"<b>{escape(str(x))}</b>", STYLES["TableHead"]) for x in headers]]
    data += [[Paragraph(escape(str(x)), STYLES["TableCell"]) for x in row] for row in rows]
    item = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    item.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), FOREST), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), .25, HexColor("#d9d1c5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, PALE]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return item


def caption(text: str) -> Paragraph:
    return Paragraph(text, STYLES["Caption"])


def labelled_image(filename: str, label: str, width: float = 6.3 * inch, height: float = 3.45 * inch) -> list[Any]:
    return [photo(filename, width, height), Spacer(1, 3), caption(label), Spacer(1, 5)]


def timeline() -> Drawing:
    draw = Drawing(490, 175)
    draw.add(String(0, 160, "A Late-Pleistocene animal, viewed on a deep-time scale", fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    draw.add(Line(35, 87, 455, 87, strokeColor=INK, strokeWidth=1.2))
    points = [(45, "340 ka", "maternal-line divergence\nproposal (not a calendar date\nfrom this analysis)"),
              (255, "35 ka", "one notably complete\nAmerican-lion skeleton\nused in reconstruction"),
              (430, "~13–10 ka", "terminal Pleistocene\nloss; timing and causes\nremain debated")]
    for x, date, desc in points:
        draw.add(Circle(x, 87, 5, fillColor=OCHRE, strokeColor=None))
        draw.add(String(x - 15, 108, date, fontName="Helvetica-Bold", fontSize=8, fillColor=OCHRE))
        for idx, line in enumerate(desc.split("\n")):
            draw.add(String(x - 36, 65 - idx * 10, line, fontName="Helvetica", fontSize=7, fillColor=INK))
    draw.add(String(0, 13, "Dates are contextual literature values; the local mtDNA pipeline deliberately did not run a calibrated molecular clock.", fontName="Helvetica-Oblique", fontSize=7.3, fillColor=MUTED))
    return draw


def range_map() -> Drawing:
    draw = Drawing(490, 265)
    draw.add(Rect(0, 0, 490, 265, fillColor=HexColor("#f1f4ee"), strokeColor=None))
    draw.add(String(14, 244, "Fossil distribution and the genomic sample are not the same thing", fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    draw.add(Rect(52, 35, 380, 175, fillColor=HexColor("#f9f5ed"), strokeColor=HexColor("#bfb8ad"), strokeWidth=.6))
    for lon in (-140, -120, -100):
        x = 52 + (lon + 150) / 55 * 380
        draw.add(Line(x, 35, x, 210, strokeColor=HexColor("#ded8ce"), strokeWidth=.35))
        draw.add(String(x - 9, 22, f"{abs(lon)}W", fontName="Helvetica", fontSize=6, fillColor=MUTED))
    for lat in (40, 50, 60, 70):
        y = 35 + (lat - 35) / 35 * 175
        draw.add(Line(52, y, 432, y, strokeColor=HexColor("#ded8ce"), strokeWidth=.35))
        draw.add(String(24, y - 2, f"{lat}N", fontName="Helvetica", fontSize=6, fillColor=MUTED))
    # Contextual distribution envelope, intentionally schematic rather than a range reconstruction.
    draw.add(Rect(105, 55, 280, 115, fillColor=HexColor("#e4ceb7"), fillOpacity=.45, strokeColor=OCHRE, strokeWidth=.7))
    draw.add(String(117, 154, "documented continental fossil span", fontName="Helvetica-Oblique", fontSize=7, fillColor=OCHRE))
    sites = [(float(row["latitude"]), float(row["longitude"]), row["n"], row["locality"].split(":", 1)[-1].split(",")[0].strip())
             for row in F["american_lion_localities"]]
    for lat, lon, n, name in sites:
        x = 52 + (lon + 150) / 55 * 380; y = 35 + (lat - 35) / 35 * 175
        draw.add(Circle(x, y, 3 + n * .65, fillColor=FOREST, strokeColor=colors.white, strokeWidth=.7))
        draw.add(String(x + 7, y - 2, f"{name} (n={n})", fontName="Helvetica", fontSize=6.3, fillColor=INK))
    draw.add(String(15, 10, f"Tan envelope: qualitative continental context (Canada to Chiapas reported by NPS); green points: this report's {F['american_lion_georeferenced']} georeferenced mitogenomes.", fontName="Helvetica-Oblique", fontSize=6.7, fillColor=MUTED))
    return draw


def diet_web() -> Drawing:
    draw = Drawing(490, 215)
    draw.add(String(0, 197, "Diet evidence points to a flexible large-prey predator", fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    draw.add(Circle(245, 104, 36, fillColor=OCHRE, strokeColor=None))
    draw.add(String(220, 108, "American", fontName="Helvetica-Bold", fontSize=8, fillColor=colors.white))
    draw.add(String(229, 97, "lion", fontName="Helvetica-Bold", fontSize=8, fillColor=colors.white))
    nodes = [(75, 145, "bison", "tooth wear / isotopes"), (75, 55, "horses", "tooth wear / isotopes"), (414, 145, "camelids", "tooth wear / isotopes"), (414, 55, "young mammoths", "ecological inference")]
    for x, y, name, basis in nodes:
        draw.add(Line(245, 104, x, y, strokeColor=FOREST, strokeWidth=1.1))
        draw.add(Circle(x, y, 26, fillColor=HexColor("#dce8e2"), strokeColor=FOREST, strokeWidth=.5))
        draw.add(String(x - len(name) * 2.1, y + 2, name, fontName="Helvetica-Bold", fontSize=7.5, fillColor=INK))
        draw.add(String(x - 39, y - 40, basis, fontName="Helvetica-Oblique", fontSize=6.4, fillColor=MUTED))
    draw.add(String(0, 15, "Direct dietary observations do not survive. This diagram separates La Brea tooth-wear/isotope evidence from broader ecological inference.", fontName="Helvetica-Oblique", fontSize=7.1, fillColor=MUTED))
    return draw


def tree_diagram() -> Drawing:
    draw = Drawing(490, 225)
    draw.add(String(0, 208, "Completed whole-mitogenome reanalysis: a mitochondrial genealogy", fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    x0, x1, x2, x3 = 25, 125, 245, 345
    y = [175, 157, 139, 121, 103, 85, 67, 49, 31]
    # Simplified topology faithfully communicates the groups rather than reproducing every accession.
    draw.add(Line(x0, 99, x1, 99, strokeColor=INK, strokeWidth=.9)); draw.add(Line(x1, 58, x1, 157, strokeColor=INK, strokeWidth=.9))
    draw.add(Line(x1, 148, x2, 148, strokeColor=INK, strokeWidth=.9)); draw.add(Line(x2, 121, x2, 175, strokeColor=INK, strokeWidth=.9))
    draw.add(Line(x1, 91, x2, 91, strokeColor=INK, strokeWidth=.9)); draw.add(Line(x2, 67, x2, 103, strokeColor=INK, strokeWidth=.9))
    draw.add(Line(x1, 58, x2, 58, strokeColor=INK, strokeWidth=.9)); draw.add(Line(x2, 31, x2, 67, strokeColor=INK, strokeWidth=.9))
    labels = [(175, f"American lion mitogenomes ({F['american_lion_mitogenomes']})", OCHRE), (157, "American lion mitogenomes", OCHRE), (139, "American lion mitogenomes", OCHRE), (121, "American lion mitogenomes", OCHRE), (103, f"Cave lions ({F['cave_lion_mitogenomes']})", VIOLET), (85, "African + Asiatic lions", FOREST), (67, "Leopard / jaguar", FOREST), (49, "Tiger", FOREST), (31, "Snow leopard", FOREST)]
    for yy, label, color in labels:
        draw.add(Line(x2 if yy >= 121 or yy <= 67 else x2, yy, x3, yy, strokeColor=INK, strokeWidth=.75))
        draw.add(Circle(x3, yy, 2.4, fillColor=color, strokeColor=None))
        draw.add(String(x3 + 7, yy - 2.6, label, fontName="Helvetica", fontSize=7.1, fillColor=color))
    draw.add(String(0, 9, f"Based on the {F['whole_mitogenomes']}-mitogenome MAFFT/IQ-TREE run ({F['best_model_bic']}; {n(F['ufboot_replicates'])} UFBoot). Schematic grouping, not a rooted species tree.", fontName="Helvetica-Oblique", fontSize=6.7, fillColor=MUTED))
    return draw


def qc_drawing() -> Drawing:
    draw = Drawing(490, 185)
    draw.add(String(0, 168, "What the mtDNA results can and cannot answer", fontName="Helvetica-Bold", fontSize=11, fillColor=INK))
    rows = [(136, "Supported by this run", "sequence diversity, mitochondrial clustering, archive provenance", FOREST),
            (96, "Not resolved", "nuclear species history, population size, migration, admixture", OCHRE),
            (56, "Not measured", "diet, coat, mane, sociality, raw-read ancient-DNA damage", VIOLET)]
    for yy, head, detail, color in rows:
        draw.add(Rect(0, yy - 11, 112, 24, fillColor=color, strokeColor=None))
        draw.add(String(7, yy - 2, head, fontName="Helvetica-Bold", fontSize=7.5, fillColor=colors.white))
        draw.add(String(127, yy - 2, detail, fontName="Helvetica", fontSize=7.6, fillColor=INK))
    draw.add(String(0, 13, "This boundary is deliberate: consensus GenBank sequences are not raw ancient-DNA read data and mtDNA is maternally inherited.", fontName="Helvetica-Oblique", fontSize=7.2, fillColor=MUTED))
    return draw


def page_decor(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(HexColor("#d9d2c6")); canvas.setLineWidth(.5)
    canvas.line(doc.leftMargin, letter[1] - 34, letter[0] - doc.rightMargin, letter[1] - 34)
    canvas.setFont("Helvetica", 7.4); canvas.setFillColor(MUTED)
    canvas.drawString(doc.leftMargin, 21, "American Lion | illustrated field guide and verified mtDNA reanalysis")
    canvas.drawRightString(letter[0] - doc.rightMargin, 21, f"{doc.page}")
    canvas.restoreState()


def build() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = BaseDocTemplate(str(OUT), pagesize=letter, leftMargin=.62*inch, rightMargin=.62*inch,
                          topMargin=.57*inch, bottomMargin=.47*inch,
                          title="American Lion: Illustrated Field Guide and mtDNA Reanalysis",
                          author="American Lion mtDNA Reanalysis Pipeline")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates(PageTemplate(id="report", frames=[frame], onPage=page_decor))
    w = doc.width
    story: list[Any] = []

    # 1 — Cover
    story += [Spacer(1, .20*inch), Paragraph("ILLUSTRATED SCIENCE REPORT", STYLES["Kicker"]),
              Paragraph("American Lion", STYLES["CoverTitle"]),
              Paragraph("<i>Panthera atrox</i> — ecology, anatomy, extinction, and a verified ancient mitochondrial-DNA reanalysis", STYLES["CoverSub"]),
              Spacer(1, .08*inch)]
    story += labelled_image("sergiodlarosa_reconstruction.jpg", "Scientific reconstruction, not a photograph: artist Sergiodlarosa based this 2008 rendering on skeletal structure and palaeontological texts. Soft tissues, color, and mane status remain unpreserved and uncertain. CC BY-SA 3.0.", w, 3.65*inch)
    story += [card([("Late Pleistocene", "~126–10 ka"), ("Fossil span", "Canada–Mexico"), ("Whole mtDNA", f"{F['american_lion_mitogenomes']} atrox"), ("Model", F["best_model_bic"])], w), Spacer(1, 9),
              Paragraph("A field-guide-style synthesis built from current museum and literature sources, paired with the completed local public-accession mtDNA reanalysis. Evidence types are labelled throughout: fossil observation, geochemical/dental evidence, comparative inference, artwork, and mitochondrial result.", STYLES["Body"]), PageBreak()]

    # 2 — evidence/read-this-first
    story += [Paragraph("How to read this report", STYLES["H1"]),
              Paragraph("American lions are known from bones, teeth, localities, and molecular sequences—not from direct observations. A good reconstruction therefore has to keep certainty visible. The animal is conventionally called <i>Panthera atrox</i>; GenBank uses the synonym-style archive label <i>Panthera leo atrox</i>, which is why that name appears in the pipeline files.", STYLES["Body"]),
              table(["Evidence type", "What it can say", "What it cannot say"], [["Fossils", "body proportions, local occurrence, injury/pathology", "fur, mane, exact behavior"], ["Teeth / isotopes", "aspects of prey use and trophic ecology", "a complete menu or hunting scene"], ["Ancient mtDNA", "maternal-line variation and mitochondrial relationships", "nuclear ancestry, phenotype, sociality"], ["Palaeoart", "a testable visual hypothesis", "direct observation"]], [1.12*inch, 2.55*inch, 2.55*inch]), Spacer(1, 9),
              Paragraph("Key takeaways", STYLES["H2"]),
              Paragraph("The American lion was one of North America's largest late-Pleistocene cats, but a single exact ‘typical weight’ is not defensible. It occupied a wide geographic span, likely used large herbivore prey, and disappeared during the terminal Pleistocene amid intersecting climate, prey-community, and human pressures. The completed public mtDNA reanalysis detects real maternal-line variation but is deliberately not overinterpreted as a full species history.", STYLES["CalloutGood"]), Spacer(1, 8), timeline(), PageBreak()]

    # 3 — anatomy museum photographs
    story += [Paragraph("A big cat built from bones", STYLES["H1"]),
              Paragraph("Skulls, limb bones, vertebrae, and articulated mounts establish the American lion as a large-bodied <i>Panthera</i> cat. They are the foundation for muscular and postural reconstructions. They do not preserve pigmentation, mane development, or a social display repertoire.", STYLES["Body"])]
    story += labelled_image("skeleton_white.jpg", "Museum skeletal mount. The pose and mounting are curatorial reconstruction; the bones document the animal’s broad skeletal architecture. Photo: daryl_mitchell, CC BY-SA 2.0.", w, 3.35*inch)
    story += [table(["Trait", "Evidence-aware reading"], [["Size", "Large estimates vary between specimens and methods. Cuff et al. review values reaching 350–420 kg for the largest individuals; these are not a population average."], ["Limbs", "Comparative reconstructions depict long, powerful legs. Functional details remain partly inferential."], ["Skull", "A robust skull and dental apparatus are directly observable in fossils and casts."], ["Coat / mane", "No American-lion soft tissue is known. Any mane or coloration is reconstruction, not fossil fact."]], [1.1*inch, 5.12*inch]), PageBreak()]

    # 4 fossil/cast photo
    story += [Paragraph("The fossil record: specimens, casts, and context", STYLES["H1"]),
              Paragraph("Fossil and cast photographs supply a useful antidote to the misleading certainty of a finished animal rendering. Museum objects have their own history—preparation, casting, restoration, lighting, and mount—but they preserve the physical basis for anatomical claims.", STYLES["Body"])]
    story += labelled_image("atrox_cast.jpg", "Cast of an American-lion skull / head region. A cast is a faithful physical replica of a specimen, not an original bone. Photo: Claire H., CC BY-SA 2.0.", w, 3.30*inch)
    story += [Paragraph("Range and sampling", STYLES["H2"]), range_map(), Paragraph("The broad fossil record should not be conflated with this reanalysis’s DNA sample. The current whole-mitogenome data are concentrated at three northern localities; they are not a continent-wide random sample.", STYLES["Callout"]), PageBreak()]

    # 5 size and reconstruction
    story += [Paragraph("Size: impressive, but not a single settled number", STYLES["H1"]),
              Paragraph("Popular descriptions often turn a range of fossil estimates into one dramatic figure. The responsible conclusion is simpler: American lions were exceptionally large cats, with pronounced individual and probably sex-related variation. Published mass estimates differ because body mass is inferred from different bones, comparative datasets, and allometric assumptions.", STYLES["Body"])]
    story += labelled_image("page_museum_mount.jpg", "Mounted American-lion skeleton at the Page Museum / La Brea context. A mount is valuable for proportion and posture, while exact living mass and silhouette require additional modelling. Photo: Jonathan Chen, CC BY-SA 4.0.", w, 3.20*inch)
    story += [card([("Largest published estimates", "350–420 kg"), ("Cuff exemplar", "~207 kg"), ("La Brea description", "males ~25% larger")], w), Spacer(1, 8),
              Paragraph("These figures are intentionally presented with their qualifiers. The 350–420 kg values are literature estimates for the largest specimens summarized by Cuff et al. (2017), whereas their reconstructed individual LACMP 23-555 was estimated near 207 kg. La Brea’s public interpretation describes males as roughly 25% larger than modern African lions; neither statement yields a precise species-wide average.", STYLES["Callout"]), PageBreak()]

    # 6 landscape and habitat
    story += [Paragraph("Landscape and geographic breadth", STYLES["H1"]),
              Paragraph("The American lion lived across a large part of Pleistocene North America. The National Park Service summarizes fossils from Canada south to Chiapas, Mexico. Across that span, habitats and prey communities varied greatly; a single habitat label such as ‘grassland cat’ is too narrow.", STYLES["Body"])]
    story += labelled_image("knight_camelops.jpg", "Historical palaeoart showing an American lion with <i>Camelops</i> at Rancho La Brea. This is a visual interpretation of an Ice Age food web, not a witnessed event. Charles R. Knight; public domain via AMNH Digital Collections.", w, 3.35*inch)
    story += [Paragraph("Ecological setting", STYLES["H2"]), Paragraph("American lions shared landscapes with bison, horses, camelids, proboscideans, ground sloths, dire wolves, Smilodon, and bears. Co-occurrence does not by itself demonstrate competition or predation. The best-supported ecological picture comes from combining local fossil associations with dental and isotopic evidence.", STYLES["Body"]), PageBreak()]

    # 7 diet
    story += [Paragraph("Diet and predation", STYLES["H1"]),
              Paragraph("Large prey dominate the plausible menu. The La Brea Tar Pits & Museum describes tooth wear and enamel-isotope evidence consistent with consumption of horses, bison, and camels. The National Park Service also lists camelids, giant ground sloths, bison, and young mammoths as likely prey. Such lists should be treated as evidence-weighted ecology, not a fixed diet roster.", STYLES["Body"]), diet_web(), Spacer(1, 10),
              Paragraph("How much bone did it consume?", STYLES["H2"]), Paragraph("Dental microwear analyses are especially useful because they register wear-related feeding behavior rather than merely putting predator and prey in the same deposit. They cannot reconstruct every meal. American lions likely had flexible access to large herbivore carcasses and kills, with dietary choices varying by locality, season, competition, and prey abundance.", STYLES["Body"]),
              Paragraph("Avoiding anachronism", STYLES["H2"]), Paragraph("Modern lions offer a comparative frame for large-carnivore ecology, but the American lion lived in a distinct Pleistocene guild. Similarity to African lions is not a license to copy modern lion behavior wholesale.", STYLES["Callout"]), PageBreak()]

    # 8 interactions
    story += [Paragraph("A crowded carnivore guild", STYLES["H1"]),
              Paragraph("At La Brea and elsewhere, American lions were not alone at the top of the food web. Other formidable carnivores included Smilodon, dire wolves, and short-faced bears. Fossil co-occurrence establishes a shared community; direct records of particular fights, kills, or dominance hierarchies are rare.", STYLES["Body"])]
    story += labelled_image("atrox_smilodon.jpg", "Museum display juxtaposing American lion and <i>Smilodon fatalis</i>. It illustrates co-occurrence and contrasts in skeletal design, not a documented encounter. Photo: Jonathan Chen, CC BY-SA 4.0.", w, 3.35*inch)
    story += [Paragraph("Sociality and behavior", STYLES["H2"]), Paragraph("There is no direct observation of American-lion group structure. La Brea’s public interpretation notes hypotheses based on brain and comparative evidence, but no fossil has preserved a ‘pride.’ Solitary, pair, and group-hunting scenarios should therefore be presented as competing behavioral possibilities, not facts.", STYLES["Callout"]), PageBreak()]

    # 9 look
    story += [Paragraph("What did it look like?", STYLES["H1"]),
              Paragraph("The silhouette is constrained by skeletal anatomy; surface appearance is not. A reconstruction can plausibly show a large, long-legged pantherine cat, but coat color, patterning, tail tuft, ear marks, mane, and seasonal pelage are hypotheses. This is why palaeoart has explanatory value when it is labelled honestly.", STYLES["Body"])]
    story += labelled_image("sergiodlarosa_reconstruction.jpg", "Graphical reconstruction by Sergiodlarosa. It is included twice—on the cover and here—because it demonstrates the difference between skeletal constraint and unpreserved soft tissue. CC BY-SA 3.0.", w, 3.50*inch)
    story += [table(["Feature", "Confidence"], [["Large pantherine build", "high: fossil skeletal anatomy"], ["Long-legged visual impression", "moderate: comparative skeletal reconstruction"], ["Mane", "unknown: no preserved American-lion soft tissue"], ["Color / pattern", "unknown: no direct pigmentation evidence"], ["Exact sexual dimorphism", "partly inferred from size variation; not directly resolved"]], [2.0*inch, 4.25*inch]), PageBreak()]

    # 10 extinction
    story += [Paragraph("Extinction: a converging set of pressures", STYLES["H1"]),
              Paragraph("American lions disappear near the end of the Pleistocene, roughly 13–10 thousand years ago depending on locality and chronology. The disappearance coincided with large changes in climate, vegetation, prey communities, and human presence. No single mechanism has a monopoly on the evidence.", STYLES["Body"]),
              table(["Candidate pressure", "Evidence-aware interpretation"], [["Prey loss / reorganization", "Large-herbivore communities changed rapidly; a large predator’s energetic base may have contracted."], ["Climate and habitat change", "Changing temperature, moisture, and vegetation altered prey distributions and landscape connectivity."], ["Human impacts", "Humans were a new hunting and ecological force; their relative role varies across models and regions."], ["Small / fragmented populations", "Potentially important, but not resolved from this geographically clustered mtDNA set."]], [1.65*inch, 4.60*inch]), Spacer(1, 10),
              Paragraph("The responsible headline is not ‘humans alone’ or ‘climate alone.’ It is that American lions were part of a fast-changing late-Pleistocene system. The local mitochondrial dataset lacks the dated, continentally balanced sampling needed to test extinction mechanisms directly.", STYLES["Callout"]), PageBreak()]

    # 11 sequence sources
    metadata = csv_rows("data/metadata/ncbi_metadata.csv")
    story += [Paragraph("The reanalysis dataset", STYLES["H1"]),
              Paragraph("This report incorporates the completed reproducible pipeline run, rather than presenting a new fossil claim as a genetic finding. NCBI records were retrieved under the archive taxon label <i>Panthera leo atrox</i>, inspected, partitioned by locus, aligned, quality-audited, and analysed with public comparison mitogenomes.", STYLES["Body"]),
              card([("Archive records", str(F["archive_records_total"])), ("American-lion records", str(F["american_lion_records_total"])), ("Whole mtDNA alignment", str(F["whole_mitogenomes"])), ("Atrox whole mtDNA", str(F["american_lion_mitogenomes"]))], w), Spacer(1, 10),
              table(["Data class", "Records", "Interpretation"], [["American-lion mitogenomes", str(F["american_lion_mitogenomes"]), f"Suitable for the {n(F['alignment_sites'])}-column comparative alignment"],
                                                                 ["HVR1 fragments", str(F["hvr1"]["n"]), f"Analysed separately; {F['hvr1']['haplotypes']} haplotypes"],
                                                                 ["ATP8 fragments", str(F["atp8"]["n"]), "Analysed separately; " + ("identical over their aligned span" if F["atp8"]["haplotypes"] == 1 else f"{F['atp8']['haplotypes']} haplotypes")],
                                                                 ["Cave-lion mitogenomes", str(F["cave_lion_mitogenomes"]), "Closest comparison lineage, incl. Beringian (Alaska/Yukon) cave lions"],
                                                                 ["Living Panthera mitogenomes", str(F["other_panthera_mitogenomes"]), "RefSeq reference genomes"]], [1.8*inch, 1.0*inch, 3.45*inch]), Spacer(1, 10),
              Paragraph("Why separate loci?", STYLES["H2"]), Paragraph("Concatenating short legacy fragments with complete mitochondrial genomes would manufacture missing data and distort comparisons. The pipeline keeps each locus class auditable and reports its own diversity summary.", STYLES["CalloutGood"]), PageBreak()]

    # 12 molecular result
    story += [Paragraph("Mitochondrial diversity: the observed result", STYLES["H1"]),
              Paragraph(f"Counting gaps and unread bases as differences, all {F['american_lion_haplotypes_exact']} American-lion mitogenomes look distinct. Restricting the comparison to the "
                        f"{n(F['american_lion_complete_deletion_sites'])} sites every genome actually covers leaves {F['american_lion_haplotypes_complete_deletion']} haplotypes: some apparent "
                        f"differences were only missing data. Whole-mitogenome nucleotide diversity is {F['american_lion_pi']:.6f}. The HVR1 subset has {F['hvr1']['n']} sequences and "
                        f"{F['hvr1']['haplotypes']} haplotypes (h = {F['hvr1']['hd']:g}; pi = {F['hvr1']['pi']:g}).", STYLES["Body"]),
              card([("Alignment length", f"{n(F['alignment_sites'])} bp"), ("Variable columns", n(F["variable_columns"])),
                    ("Atrox haplotypes", f"{F['american_lion_haplotypes_complete_deletion']} / {F['american_lion_mitogenomes']}"), ("Whole mtDNA pi", f"{F['american_lion_pi']:.6f}")], w), Spacer(1, 13),
              table(["Variation summary", "Count"], [["SNP variable columns", n(F["snp_columns"])], ["Indel variable columns", n(F["indel_columns"])], ["Parsimony-informative sites", n(F["parsimony_informative_sites"])],
                                                    ["Singleton sites", n(F["singleton_sites"])], ["Transition allele-pairs", n(F["transition_pairs"])], ["Transversion allele-pairs", n(F["transversion_pairs"])],
                                                    ["American vs cave lion (mean dxy)", pct(F["dxy_american_cave"])]], [2.55*inch, 2.0*inch]), Spacer(1, 10),
              Paragraph("These are alignment-column summaries, not a mutation-rate clock or a direct census of ancient population size. Because this is a single maternally inherited locus, it is best described as mitochondrial variation rather than overall genomic diversity.", STYLES["Callout"]), PageBreak()]

    # 13 phylogeny
    story += [Paragraph("Mitochondrial phylogeny", STYLES["H1"]),
              Paragraph(f"MAFFT {F['mafft_version'].split(' ')[0]} alignment and IQ-TREE {F['iqtree_version']} inference: {F['alignment_status']} / {F['phylogeny_status']}. ModelFinder selected "
                        f"{F['best_model_bic']} by BIC; the maximum-likelihood run used {n(F['ufboot_replicates'])} ultrafast bootstrap replicates. The diagram summarizes the result without implying that a mitochondrial tree is a complete species tree.", STYLES["Body"]), tree_diagram(), Spacer(1, 10),
              table(["Model / diagnostic", "Result"], [["Best BIC model", F["best_model_bic"]], ["UFBoot replicates", n(F["ufboot_replicates"])], ["Tree length", f"{F['tree_length']} substitutions / site"],
                                                       ["American-lion grouping", clade_text("american_lion")], ["Cave-lion grouping", clade_text("cave_lion")],
                                                       ["Composition test", ("failed: " + ", ".join(F["composition_test_failures"])) if F["composition_test_failures"] else "no sequence failed"]], [2.0*inch, 4.15*inch]), Spacer(1, 9),
              Paragraph("A high bootstrap value is a repeatability measure under this model and alignment. It does not settle taxonomic naming, maternal introgression, nuclear ancestry, or the population history of the animal.", STYLES["Callout"]), PageBreak()]

    # 14 QC / boundary
    story += [Paragraph("Quality control, provenance, and limits", STYLES["H1"]),
              Paragraph(f"The whole-mitogenome run recorded {F['qc_total']} findings ({QC_PARTS}). "
                        f"The most ambiguous record is {F['most_ambiguous'][0]['accession']} ({pct(F['most_ambiguous'][0]['fraction'])} non-ACGT). "
                        + (f"Specimen voucher {', '.join(F['shared_vouchers'])} is cited by two accessions whose sequences are identical at every shared site, so it is treated as a possible duplicate individual. " if F["shared_vouchers"] else "")
                        + "No unsupported sequence alphabet characters were found.", STYLES["Body"]), qc_drawing(), Spacer(1, 10),
              Paragraph("The pipeline’s authentication audit is useful but limited. It checks archive provenance and consensus-sequence consistency; it cannot inspect terminal cytosine deamination, fragment length, library complexity, or contamination because raw sequencing reads are not part of these accession downloads.", STYLES["Callout"]),
              Paragraph("Withheld analyses", STYLES["H2"]), Paragraph("Calibrated Bayesian dating, Tajima’s D, FST, Mantel tests, and phenotype inference were intentionally not run. Each would require stronger dated metadata, population replication, or a different evidence base than is present here.", STYLES["Body"]), PageBreak()]

    # 15 localities and records
    coords = [row for row in csv_rows("results/geography/specimen_coordinates.csv") if row.get("taxon_group", "american_lion") == "american_lion"]
    groups: dict[str, int] = {}
    for row in coords:
        groups[row["locality"]] = groups.get(row["locality"], 0) + 1
    story += [Paragraph("Where the DNA specimens come from", STYLES["H1"]),
              Paragraph(f"The {F['american_lion_georeferenced']} georeferenced American-lion whole mitogenomes in the public archive are not evenly scattered across the animal’s former range: "
                        + "; ".join(f"{row['n']} from {row['locality'].split(':', 1)[-1].strip()}" for row in F["american_lion_localities"])
                        + ". This makes the sequence results real but geographically selective.", STYLES["Body"]), range_map(), Spacer(1, 10),
              table(["Archive locality", "Whole mitogenomes", "Why it matters"], [[name, str(n), "Local clustering limits continent-wide population inference"] for name, n in groups.items()], [2.35*inch, 1.25*inch, 2.55*inch]), Spacer(1, 12),
              Paragraph("Reproducibility", STYLES["H2"]), Paragraph("The pipeline configuration, source accession metadata, downloaded FASTA files, matrices, alignment outputs, IQ-TREE report, Newick tree, QC files, and run manifest remain in the project. Re-run with <font name='Courier'>python run_pipeline.py --mode acquire</font> from the workspace root.", STYLES["CalloutGood"]), PageBreak()]

    # 16 — additional fossil views so the report preserves several distinct physical specimens.
    story += [Paragraph("Fossil views: two more ways to see the evidence", STYLES["H1"]),
              Paragraph("These photographs do not resolve a living animal’s color or behavior, but they make the actual physical record more visible: a museum mount shows the whole-body architecture, while a jaw fragment preserves a small but diagnostically useful part of the dentition.", STYLES["Body"])]
    pair = Table([[photo("la_brea_mount.jpg", 3.0*inch, 3.72*inch), photo("holotype_cast.jpg", 3.0*inch, 3.72*inch)]], colWidths=[3.1*inch, 3.1*inch])
    pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]))
    story += [pair, Spacer(1, 3),
              table(["Left", "Right"], [["La Brea American-lion mount: articulated museum specimen. Photo: Nikhil Iyengar, CC BY-SA 4.0.", "American-lion holotype cast / jaw view. Cast/collection photograph: Augustios Paleo, CC BY-SA 4.0."]], [3.1*inch, 3.1*inch]), Spacer(1, 10),
              Paragraph("A mount is assembled for exhibition, and a cast is not the original fossil. Both are still valuable visual records when their status is named. Their provenance and licences are included on the next page.", STYLES["Callout"]), PageBreak()]

    # 17 image credits
    story += [Paragraph("Image credits and reconstruction notes", STYLES["H1"]),
              Paragraph("The report uses source-credited public-domain or Creative Commons imagery rather than synthetic animal images. No image is presented as a direct photograph of the living animal. Museum photographs show specimens/casts/mounts; the historical and modern renderings are explicitly identified as palaeoart or reconstruction.", STYLES["Body"]),
              table(["Image / use", "Credit and licence", "Source"], [["Cover; appearance page", "Sergiodlarosa, CC BY-SA 3.0", "commons.wikimedia.org/wiki/File:Panthera_leo_atrox_Sergiodlarosa.jpg"], ["Skeleton page", "daryl_mitchell, CC BY-SA 2.0", "commons.wikimedia.org/wiki/File:American_lion_(white_background).jpg"], ["Cast page", "Claire H., CC BY-SA 2.0", "commons.wikimedia.org/wiki/File:Panthera_Atrox.jpg"], ["Size page", "Jonathan Chen, CC BY-SA 4.0", "commons.wikimedia.org/wiki/File:Panthera_leo_atrox_Page.jpg"], ["Landscape page", "Charles R. Knight, public domain", "commons.wikimedia.org/wiki/File:Panthera_atrox_and_Camelops_in_Rancho_La_Brea.jpg"], ["Carnivore guild page", "Jonathan Chen, CC BY-SA 4.0", "commons.wikimedia.org/wiki/File:Panthera_leo_atrox_and_Smilodon_fatalis_Page.jpg"], ["Fossil views gallery", "Nikhil Iyengar / Augustios Paleo, CC BY-SA 4.0", "commons.wikimedia.org/wiki/File:Panthera_atrox_La_Brea.jpg; File:Panthera_atrox_holotype_CAST.jpg"]], [1.28*inch, 1.5*inch, 3.38*inch]), Spacer(1, 12),
              Paragraph("Licence note", STYLES["H2"]), Paragraph("Creative Commons attribution and ShareAlike terms apply to the individual images as indicated. This compiled report includes the required creator, licence, and original source page for each reused image; no image has been altered beyond proportional resizing for page layout.", STYLES["Body"]), PageBreak()]

    # 18 sources
    story += [Paragraph("Sources, methods, and references", STYLES["H1"]),
              Paragraph("Biology, ecology, and fossil context", STYLES["H2"])]
    refs = [
        "National Park Service (2024). American Lions. White Sands National Park. https://www.nps.gov/whsa/learn/nature/american-lions.htm (distribution, likely prey, extinction context).",
        "La Brea Tar Pits & Museum / Natural History Museums of Los Angeles County. Meet the Biggest Big Cat: The American Lion. https://tarpits.org/stories/meet-biggest-big-cat-tar-pits-american-lion (La Brea specimens, comparative size, diet evidence, reconstruction caveats).",
        "Cuff AR et al. (2017). Reconstructing a fossil lion. Palaeontologia Electronica 20.3.59A. https://doi.org/10.26879/764 (musculoskeletal reconstruction and size-estimate context).",
        "DeSantis LRG et al. (2012). Dietary ecology of the extinct Pleistocene predator Panthera atrox. PLOS ONE 7:e52453. https://doi.org/10.1371/journal.pone.0052453.",
        "Barnett R et al. (2009). Phylogeography of lions (Panthera leo ssp.) reveals three distinct taxa and a late Pleistocene reduction in genetic diversity. Molecular Ecology 18:1668–1677. https://doi.org/10.1111/j.1365-294X.2009.04134.x.",
    ]
    for idx, ref in enumerate(refs, 1):
        story += [Paragraph(f"{idx}. {ref}", STYLES["Body"]), Spacer(1, 3)]
    story += [Paragraph("Pipeline methods", STYLES["H2"])]
    methods = [
        "NCBI Nucleotide accession records listed in the project metadata; retrieved through Entrez E-utilities.",
        "Katoh K, Standley DM (2013). MAFFT multiple sequence alignment software version 7. Molecular Biology and Evolution 30:772–780. doi:10.1093/molbev/mst010.",
        "Minh BQ et al. (2020). IQ-TREE 2. Molecular Biology and Evolution 37:1530–1534. doi:10.1093/molbev/msaa015.",
        "Kalyaanamoorthy S et al. (2017). ModelFinder. Nature Methods 14:587–589. doi:10.1038/nmeth.4285.",
        "Hoang DT et al. (2018). UFBoot2. Molecular Biology and Evolution 35:518–522. doi:10.1093/molbev/msx281.",
    ]
    for idx, ref in enumerate(methods, 1):
        story += [Paragraph(f"{idx}. {ref}", STYLES["Body"]), Spacer(1, 3)]
    story += [Spacer(1, 10), Paragraph("Final scope statement", STYLES["H2"]), Paragraph("This report combines public fossil interpretation with a completed accession-level mitochondrial reanalysis. It is a transparent synthesis, not a claim that mtDNA can reveal coat, mane, diet, or the singular cause of extinction.", STYLES["CalloutGood"])]
    doc.build(story)


STYLES = getSampleStyleSheet()
STYLES.add(ParagraphStyle(name="CoverTitle", parent=STYLES["Title"], fontName="Helvetica-Bold", fontSize=34, leading=37, textColor=INK, spaceAfter=5))
STYLES.add(ParagraphStyle(name="CoverSub", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=13, leading=18, textColor=MUTED, spaceAfter=7))
STYLES.add(ParagraphStyle(name="Kicker", parent=STYLES["BodyText"], fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=OCHRE, spaceAfter=8))
STYLES.add(ParagraphStyle(name="H1", parent=STYLES["Heading1"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=INK, spaceAfter=9))
STYLES.add(ParagraphStyle(name="H2", parent=STYLES["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=FOREST, spaceBefore=7, spaceAfter=5))
STYLES.add(ParagraphStyle(name="Body", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=9.25, leading=13.2, textColor=INK, spaceAfter=7))
STYLES.add(ParagraphStyle(name="Caption", parent=STYLES["BodyText"], fontName="Helvetica-Oblique", fontSize=6.8, leading=8.8, textColor=MUTED, spaceAfter=5))
STYLES.add(ParagraphStyle(name="Callout", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=8.9, leading=12.5, textColor=INK, backColor=HexColor("#f8f0e9"), borderColor=OCHRE, borderWidth=0, borderPadding=9, spaceBefore=5, spaceAfter=7))
STYLES.add(ParagraphStyle(name="CalloutGood", parent=STYLES["Callout"], backColor=HexColor("#eaf3ee"), borderColor=FOREST))
STYLES.add(ParagraphStyle(name="Metric", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=13.5, leading=16.5, alignment=TA_CENTER, textColor=OCHRE))
STYLES.add(ParagraphStyle(name="TableHead", parent=STYLES["BodyText"], fontName="Helvetica-Bold", fontSize=7.2, leading=8.4, textColor=colors.white))
STYLES.add(ParagraphStyle(name="TableCell", parent=STYLES["BodyText"], fontName="Helvetica", fontSize=7.2, leading=8.6, textColor=INK))


if __name__ == "__main__":
    build()
    print(OUT)
