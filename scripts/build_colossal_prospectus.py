from __future__ import annotations

import csv
import os
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "output"
OUT_FILE = OUT_DIR / "american_lion_colossal_technical_prospectus.docx"
ASSET_DIR = ROOT / "american_lion_mtDNA" / "assets" / "illustrated_report"
METADATA = ROOT / "american_lion_mtDNA" / "data" / "metadata" / "ncbi_metadata.csv"

NAVY = "17365D"
BLUE = "2E74B5"
MID_BLUE = "5B9BD5"
PALE_BLUE = "EAF2F8"
VERY_PALE_BLUE = "F5F9FC"
SLATE = "44546A"
TEXT = "202833"
MUTED = "59636E"
LIGHT_GREY = "F4F6F9"
MID_GREY = "D9E1E8"
WHITE = "FFFFFF"
GREEN = "2E7D5B"
PALE_GREEN = "E8F3ED"
AMBER = "9A6700"
PALE_AMBER = "FFF4D6"
RED = "A33A3A"
PALE_RED = "FBEAEA"


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_border(cell, *, left=None, top=None, right=None, bottom=None) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge, spec in (("left", left), ("top", top), ("right", right), ("bottom", bottom)):
        if spec is None:
            continue
        tag = f"w:{edge}"
        node = borders.find(qn(tag))
        if node is None:
            node = OxmlElement(tag)
            borders.append(node)
        node.set(qn("w:val"), spec.get("val", "single"))
        node.set(qn("w:sz"), str(spec.get("sz", 6)))
        node.set(qn("w:color"), spec.get("color", MID_GREY))


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for key, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{key}"))
        if node is None:
            node = OxmlElement(f"w:{key}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_layout_fixed(table, width_twips=9360, indent_twips=120) -> None:
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.first_child_found_in("w:tblLayout")
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(width_twips))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.first_child_found_in("w:tblInd")
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent_twips))
    tbl_ind.set(qn("w:type"), "dxa")


def set_repeat_table_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def prevent_row_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    cant_split = OxmlElement("w:cantSplit")
    tr_pr.append(cant_split)


def set_cell_width(cell, width_inches: float) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = tc_pr.first_child_found_in("w:tcW")
    if tc_w is None:
        tc_w = OxmlElement("w:tcW")
        tc_pr.append(tc_w)
    tc_w.set(qn("w:w"), str(int(width_inches * 1440)))
    tc_w.set(qn("w:type"), "dxa")


def set_paragraph_keep(paragraph, *, keep_next=False, keep_lines=True, widow=True) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    for tag, on in (("keepNext", keep_next), ("keepLines", keep_lines), ("widowControl", widow)):
        if on:
            node = p_pr.find(qn(f"w:{tag}"))
            if node is None:
                node = OxmlElement(f"w:{tag}")
                p_pr.append(node)


def add_field(paragraph, code: str) -> None:
    run = paragraph.add_run()
    fld_char = OxmlElement("w:fldChar")
    fld_char.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = code
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char, instr_text, fld_sep, fld_end])


def set_run_font(run, size=None, color=None, bold=None, italic=None, name="Calibri") -> None:
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_mixed_paragraph(doc, parts, *, style=None, align=None, space_after=8, line=1.333):
    p = doc.add_paragraph(style=style)
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = line
    for part in parts:
        if isinstance(part, str):
            text, bold, italic, color = part, False, False, TEXT
        else:
            text = part[0]
            bold = part[1] if len(part) > 1 else False
            italic = part[2] if len(part) > 2 else False
            color = part[3] if len(part) > 3 else TEXT
        run = p.add_run(text)
        set_run_font(run, size=11, color=color, bold=bold, italic=italic)
    return p


def add_body(doc, text: str, *, bold_lead: str | None = None, style=None):
    p = doc.add_paragraph(style=style)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.333
    if bold_lead and text.startswith(bold_lead):
        run = p.add_run(bold_lead)
        set_run_font(run, size=11, color=TEXT, bold=True)
        text = text[len(bold_lead):]
    run = p.add_run(text)
    set_run_font(run, size=11, color=TEXT)
    return p


def add_bullet(doc, text: str, *, level=0, bold_lead: str | None = None):
    style = "List Bullet" if level == 0 else "List Bullet 2"
    p = doc.add_paragraph(style=style)
    p.paragraph_format.left_indent = Inches(0.25 + 0.22 * level)
    p.paragraph_format.first_line_indent = Inches(-0.18)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        set_run_font(r, size=10.5, color=TEXT, bold=True)
        text = text[len(bold_lead):]
    r = p.add_run(text)
    set_run_font(r, size=10.5, color=TEXT)
    return p


def add_numbered(doc, text: str, *, bold_lead: str | None = None):
    p = doc.add_paragraph(style="List Number")
    p.paragraph_format.left_indent = Inches(0.28)
    p.paragraph_format.first_line_indent = Inches(-0.2)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.15
    if bold_lead and text.startswith(bold_lead):
        r = p.add_run(bold_lead)
        set_run_font(r, size=10.5, color=TEXT, bold=True)
        text = text[len(bold_lead):]
    r = p.add_run(text)
    set_run_font(r, size=10.5, color=TEXT)
    return p


def add_section_heading(doc, number: str, title: str, *, subtitle=None, new_page=False):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.page_break_before = new_page
    r = p.add_run(f"{number}  {title}")
    set_run_font(r, size=16, color=BLUE, bold=True)
    if subtitle:
        sp = doc.add_paragraph()
        sp.paragraph_format.space_after = Pt(12)
        sp.paragraph_format.keep_with_next = True
        rr = sp.add_run(subtitle)
        set_run_font(rr, size=10.5, color=MUTED, italic=True)
    return p


def add_h2(doc, title: str):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, size=13, color=BLUE, bold=True)
    return p


def add_h3(doc, title: str):
    p = doc.add_paragraph(style="Heading 3")
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    set_run_font(r, size=12, color=NAVY, bold=True)
    return p


def add_caption(doc, text: str):
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.05
    r = p.add_run(text)
    set_run_font(r, size=8.5, color=MUTED, italic=True)
    return p


def add_callout(doc, title: str, body: str, *, fill=PALE_BLUE, accent=BLUE):
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_layout_fixed(table)
    cell_bar, cell = table.rows[0].cells
    set_cell_width(cell_bar, 0.12)
    set_cell_width(cell, 6.35)
    set_cell_shading(cell_bar, accent)
    set_cell_shading(cell, fill)
    set_cell_margins(cell_bar, 0, 0, 0, 0)
    set_cell_margins(cell, 120, 180, 120, 180)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(3)
    r = p.add_run(title)
    set_run_font(r, size=10.5, color=accent, bold=True)
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Pt(0)
    p2.paragraph_format.line_spacing = 1.15
    r2 = p2.add_run(body)
    set_run_font(r2, size=10, color=TEXT)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_table(doc, headers, rows, widths, *, font_size=8.8, header_fill=LIGHT_GREY, compact=False):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_layout_fixed(table)
    hdr = table.rows[0]
    set_repeat_table_header(hdr)
    prevent_row_split(hdr)
    for i, (text, width) in enumerate(zip(headers, widths)):
        cell = hdr.cells[i]
        set_cell_width(cell, width)
        set_cell_shading(cell, header_fill)
        set_cell_margins(cell)
        set_cell_border(cell, bottom={"color": BLUE, "sz": 8})
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        set_paragraph_keep(p, keep_next=True)
        r = p.add_run(str(text))
        set_run_font(r, size=font_size, color=NAVY, bold=True)
    for row_idx, row_data in enumerate(rows):
        row = table.add_row()
        prevent_row_split(row)
        if compact:
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
            row.height = Pt(13)
        for i, (value, width) in enumerate(zip(row_data, widths)):
            cell = row.cells[i]
            set_cell_width(cell, width)
            if row_idx % 2 == 1:
                set_cell_shading(cell, VERY_PALE_BLUE)
            set_cell_margins(cell, top=65 if compact else 80, bottom=65 if compact else 80)
            set_cell_border(cell, bottom={"color": MID_GREY, "sz": 3})
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.05 if compact else 1.1
            r = p.add_run(str(value))
            set_run_font(r, size=font_size, color=TEXT)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return table


def add_image(doc, path: Path, width: float, caption: str):
    # Normalize web-sourced JPEGs before embedding. Some otherwise valid files
    # use marker layouts that Pillow accepts but python-docx rejects.
    cache_dir = OUT_DIR / "docx_image_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    normalized = cache_dir / f"{path.stem}.png"
    with Image.open(path) as image:
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGB")
        image.save(normalized, format="PNG", optimize=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(4)
    p.add_run().add_picture(str(normalized), width=Inches(width))
    set_paragraph_keep(p, keep_next=True)
    add_caption(doc, caption)


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(TEXT)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_after = Pt(8)
    normal.paragraph_format.line_spacing = 1.333
    normal.paragraph_format.widow_control = True

    for style_name in ("List Bullet", "List Bullet 2", "List Number"):
        s = styles[style_name]
        s.font.name = "Calibri"
        s._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
        s.font.size = Pt(10.5)
        s.font.color.rgb = RGBColor.from_string(TEXT)

    h1 = styles["Heading 1"]
    h1.font.name = "Calibri"
    h1._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    h1.font.size = Pt(16)
    h1.font.bold = True
    h1.font.color.rgb = RGBColor.from_string(BLUE)
    h1.paragraph_format.space_before = Pt(18)
    h1.paragraph_format.space_after = Pt(10)
    h1.paragraph_format.keep_with_next = True

    h2 = styles["Heading 2"]
    h2.font.name = "Calibri"
    h2._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    h2.font.size = Pt(13)
    h2.font.bold = True
    h2.font.color.rgb = RGBColor.from_string(BLUE)
    h2.paragraph_format.space_before = Pt(12)
    h2.paragraph_format.space_after = Pt(6)
    h2.paragraph_format.keep_with_next = True

    h3 = styles["Heading 3"]
    h3.font.name = "Calibri"
    h3._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    h3.font.size = Pt(12)
    h3.font.bold = True
    h3.font.color.rgb = RGBColor.from_string(NAVY)
    h3.paragraph_format.space_before = Pt(8)
    h3.paragraph_format.space_after = Pt(4)
    h3.paragraph_format.keep_with_next = True

    caption = styles["Caption"]
    caption.font.name = "Calibri"
    caption._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    caption.font.size = Pt(8.5)
    caption.font.italic = True
    caption.font.color.rgb = RGBColor.from_string(MUTED)

    # Ask Word-compatible renderers to update fields such as page numbers.
    settings = doc.settings._element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")


def configure_header_footer(section) -> None:
    header = section.header
    p = header.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("AMERICAN LION  |  PALEOGENOMICS + PROXY RECONSTRUCTION")
    set_run_font(r, size=8.5, color=NAVY, bold=True)
    p_pr = p._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "8")
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), BLUE)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(3)
    r1 = fp.add_run("Independent technical prospectus  |  15 July 2026  |  Page ")
    set_run_font(r1, size=8, color=MUTED)
    add_field(fp, "PAGE")


def cover(doc: Document) -> None:
    band = doc.add_table(rows=1, cols=1)
    band.alignment = WD_TABLE_ALIGNMENT.CENTER
    band.autofit = False
    set_table_layout_fixed(band, width_twips=9360, indent_twips=0)
    c = band.cell(0, 0)
    set_cell_shading(c, NAVY)
    set_cell_margins(c, top=130, bottom=130, start=160, end=160)
    p = c.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("TECHNICAL PROSPECTUS")
    set_run_font(r, size=10, color=WHITE, bold=True)

    doc.add_paragraph().paragraph_format.space_after = Pt(8)
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(6)
    r = title.add_run("The American Lion as a Priority Candidate")
    set_run_font(r, size=25, color=NAVY, bold=True)
    title2 = doc.add_paragraph()
    title2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title2.paragraph_format.space_after = Pt(14)
    r = title2.add_run("for Paleogenomics and Responsible Proxy Reconstruction")
    set_run_font(r, size=19, color=BLUE, bold=True)

    sub = doc.add_paragraph()
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub.paragraph_format.space_after = Pt(12)
    sub.paragraph_format.left_indent = Inches(0.35)
    sub.paragraph_format.right_indent = Inches(0.35)
    rr = sub.add_run(
        "Integrated mitochondrial evidence, functional anatomy, and a staged path from "
        "Panthera atrox paleogenome recovery to an African-lion-based proxy program"
    )
    set_run_font(rr, size=12, color=SLATE, italic=True)

    add_image(
        doc,
        ASSET_DIR / "sergiodlarosa_reconstruction.jpg",
        4.9,
        "Panthera atrox life reconstruction. Artwork: Sergiodlarosa, CC BY-SA 3.0, via Wikimedia Commons. "
        "Coat, mane, and social phenotype remain unknown and are not inferred from the present mtDNA analysis.",
    )

    meta = doc.add_table(rows=3, cols=2)
    meta.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta.autofit = False
    set_table_layout_fixed(meta, width_twips=7800, indent_twips=780)
    values = [
        ("Prepared for", "Exploratory discussion with Colossal Biosciences"),
        ("Evidence status", "Public-sequence reanalysis + peer-reviewed paleogenomic and anatomical synthesis"),
        ("Recommendation", "GO for staged nuclear-paleogenome feasibility; proxy development remains gated"),
    ]
    for row, (k, v) in zip(meta.rows, values):
        prevent_row_split(row)
        for cell in row.cells:
            set_cell_margins(cell, top=50, bottom=50)
            set_cell_border(cell, bottom={"color": MID_GREY, "sz": 3})
        set_cell_width(row.cells[0], 1.35)
        set_cell_width(row.cells[1], 4.05)
        r1 = row.cells[0].paragraphs[0].add_run(k.upper())
        set_run_font(r1, size=8.5, color=BLUE, bold=True)
        r2 = row.cells[1].paragraphs[0].add_run(v)
        set_run_font(r2, size=9.5, color=TEXT)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(13)
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run("Independent scientific synthesis  |  15 July 2026  |  Not affiliated with Colossal Biosciences")
    set_run_font(r, size=8.5, color=MUTED)
    doc.add_page_break()


def executive_summary(doc: Document) -> None:
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.space_before = Pt(0)
    r = p.add_run("Executive decision")
    set_run_font(r, size=18, color=BLUE, bold=True)
    add_callout(
        doc,
        "RECOMMENDATION: FUND THE PALEOGENOME PROGRAM",
        "The American lion is a high-value, technically credible candidate for targeted nuclear-genome recovery and "
        "comparative proxy research. The immediate decision is a go for specimen triage, raw-read re-mining, and pilot "
        "nuclear sequencing. It is not yet a go for embryo production or an animal program.",
        fill=PALE_GREEN,
        accent=GREEN,
    )
    add_body(
        doc,
        "Panthera atrox combines strong public recognition with a uniquely favorable scientific position. It is an extinct "
        "Panthera, not a deeply divergent saber-toothed cat. Mitochondrial work has already recovered multiple near-complete "
        "American-lion mitogenomes, documented maternal variation, and placed the lineage securely within the lion/cave-lion "
        "radiation [1,2]. A specimen-level musculoskeletal reconstruction can also be anchored to living lion anatomy [3]. "
        "Meanwhile, chromosome-scale African-lion and tiger references exist [9,10], and nuclear genomes have now been recovered "
        "from several cave lions [6-8]. Together, these facts reduce discovery risk relative to projects without a close living "
        "reference or a demonstrated extinct-lineage paleogenomic precedent."
    )
    add_body(
        doc,
        "The strongest defensible formulation is not that full-genome sequencing or proxy creation will be easy. Ancient DNA "
        "yield is specimen-dependent, mtDNA is a high-copy molecule, and no published Panthera atrox nuclear genome was identified "
        "in this review. The defensible claim is that recovery is tractable and testable, while a future American-lion proxy is "
        "plausibly lower-complexity than a Smilodon proxy because the African lion supplies a much closer genomic, developmental, "
        "anatomical, and reproductive reference."
    )

    add_h2(doc, "The investment case in six points")
    for text, lead in [
        ("Evidence already in hand. Eighteen American-lion mtDNA records are staged locally: eleven whole or near-complete mitogenomes, four HVR1 fragments, and three ATP8 fragments. The production reanalysis is reproducible and completed without QC errors.", "Evidence already in hand."),
        ("A biologically meaningful signal. All eleven whole-mitogenome American lions carry distinct observed haplotypes (h = 1.0), and the sampled lineages occupy several maternal sublineages. This is useful for specimen selection and argues against defining the species from a single mitochondrial consensus.", "A biologically meaningful signal."),
        ("A close living reference. African lion should be the primary reference and, only if the program advances, the preferred proxy chassis. Tiger is a valuable second Panthera comparator but a less direct chassis.", "A close living reference."),
        ("A nuclear precedent. Cave-lion paleogenomes show that extinct lion-lineage nuclear DNA can be recovered and interpreted; the 2026 dataset extends that precedent across multiple individuals and more than 100,000 years [6,7].", "A nuclear precedent."),
        ("Lower comparative-developmental distance than saber-tooths. Smilodon belongs to Machairodontinae, a lineage separated from living cats by roughly 20 million years; its closest usable living chassis is therefore far more distant [11].", "Lower comparative-developmental distance than saber-tooths."),
        ("Value before de-extinction. A multi-individual Panthera atrox paleogenome would be a major scientific and public-engagement outcome even if no proxy animal is ever attempted.", "Value before de-extinction."),
    ]:
        add_bullet(doc, text, bold_lead=lead)

    add_h2(doc, "Decision matrix")
    add_table(
        doc,
        ["Question", "Current answer", "Confidence", "Decision implication"],
        [
            ("Is American-lion mtDNA genuinely recoverable?", "Yes; multiple near-complete mitogenomes exist.", "High", "Supports specimen screening."),
            ("Is a nuclear genome already available?", "No published P. atrox nuclear genome identified.", "High", "A clear, high-impact discovery target."),
            ("Is nuclear recovery plausible?", "Yes, but specimen-specific and unproven for P. atrox.", "Moderate", "Run a staged, low-cost pilot."),
            ("Is African lion the best reference/chassis?", "Yes, provisionally.", "Moderate-high", "Use lion-first mapping and comparison."),
            ("Is tiger useful?", "Yes, as a comparative Panthera reference.", "High", "Use to test reference bias and allele history."),
            ("Is proxy creation currently ready?", "No.", "High", "Require nuclear, cell, welfare, and reproduction gates."),
            ("Is it likely simpler than Smilodon proxy work?", "Yes for comparative engineering; not necessarily for DNA preservation.", "Moderate", "Prioritize P. atrox for feasibility."),
        ],
        [1.75, 2.1, 0.85, 1.8],
        font_size=8.4,
    )

    add_h2(doc, "Claim discipline")
    add_table(
        doc,
        ["Supported now", "Reasonable hypothesis", "Not yet supported"],
        [
            ("Multiple American-lion maternal lineages; close lion/cave-lion relationship; exceptional body size; lion-based musculoskeletal reconstruction is anatomically defensible.",
             "Some nuclear DNA may survive in the same or related northern specimens; a lion-based proxy may require fewer and more interpretable edits than a saber-tooth proxy.",
             "Exact coat or mane; social system; a complete P. atrox nuclear genome; a validated edit list; a healthy big-cat assisted-reproduction pathway; ecological release."),
        ],
        [2.15, 2.15, 2.15],
        font_size=8.4,
    )

    add_h2(doc, "Document map")
    add_table(
        doc,
        ["Section", "Purpose"],
        [
            ("1-2", "Paleobiology, functional anatomy, and relationship to living cats"),
            ("3-4", "Complete local mtDNA archive, methods, results, and limitations"),
            ("5-6", "Nuclear-genome feasibility and comparison with saber-toothed cats"),
            ("7", "A gated research program from desktop audit to multi-individual paleogenome"),
            ("8", "Proxy design, welfare, governance, and conservation boundaries"),
            ("9 + appendices", "Recommendation, accession ledger, reproducibility, and references"),
        ],
        [1.2, 5.3],
        font_size=8.8,
        compact=True,
    )


def paleobiology(doc: Document) -> None:
    add_section_heading(
        doc,
        "1",
        "The animal: a giant North American pantherine",
        subtitle="What fossils and comparative anatomy establish—and where reconstruction must remain cautious.",
        new_page=True,
    )
    add_body(
        doc,
        "The American lion, Panthera atrox, was among the largest felids of Pleistocene North America. Fossils document a broad "
        "continental distribution, including the first genetically confirmed northern record from the Sixtymile locality in Yukon [1]. "
        "The lineage persisted until the terminal Pleistocene, when it disappeared with much of the continent's megafauna. Its skull, "
        "postcranial skeleton, and mitochondrial history place it among the lion-like pantherines rather than among the saber-toothed cats."
    )
    add_image(
        doc,
        ASSET_DIR / "skeleton_white.jpg",
        5.8,
        "Figure 1. Mounted American-lion skeleton. Photograph: daryl_mitchell, CC BY-SA 2.0, via Wikimedia Commons. "
        "The skeleton establishes a large, cursorial pantherine body plan; soft-tissue appearance remains reconstructed.",
    )

    add_h2(doc, "Body size: impressive, but not a single number")
    add_body(
        doc,
        "Size estimates depend on the individual and method. Cuff, Goswami, and Hutchinson reconstructed the well-preserved specimen "
        "LACMP 23-555 with a working body mass of approximately 207 kg and a plausible reconstruction interval of roughly 195-219 kg [3]. "
        "Their muscled and skeletal convex-hull estimates fell broadly around 180-219 kg, whereas an apparent-density method could produce "
        "a higher estimate near 251 kg. Literature estimates for the very largest specimens reach approximately 350-420 kg, but those values "
        "describe exceptional individuals, not a secure population mean [3]."
    )
    add_callout(
        doc,
        "BODY-SIZE INTERPRETATION",
        "Use approximately 200 kg as a concrete specimen-level anchor, not as the species average. Use 350-420 kg only for the upper tail "
        "reported in the literature. A proxy program should target a measured anatomical profile, not a headline mass.",
        fill=PALE_AMBER,
        accent=AMBER,
    )

    add_h2(doc, "Muscle and locomotor anatomy")
    add_body(
        doc,
        "The most detailed soft-tissue reconstruction scaled the musculature of a modern lion onto an American-lion skeleton because the "
        "living lion is the nearest practical anatomical analogue [3]. Reconstructed locomotor muscles and tendons totaled about 84.4 kg, "
        "or 40.8% of the 207 kg working mass. That is not total muscularity: several muscle groups were outside the reconstruction, while "
        "modern lions have been estimated at roughly 57.1% total body musculature. The appropriate conclusion is that P. atrox had the "
        "powerful musculoskeletal system expected of a very large pantherine—not that 40.8% is a complete species-wide muscle fraction."
    )
    add_body(
        doc,
        "This is strategically important. The American-lion body plan can be reconstructed from homologous lion bones, muscles, tendons, "
        "and developmental programs. The same scaling logic becomes substantially less secure for Smilodon, whose saber-toothed lineage "
        "diverged deeply from living felids and evolved a more specialized craniocervical and forelimb system."
    )

    add_h2(doc, "Feeding ecology and behavior")
    add_body(
        doc,
        "Dental microwear texture analysis from Rancho La Brea found American-lion wear most similar to the comparative cheetah sample and "
        "did not support routine bone crushing [4]. The same analysis found no temporal trend indicating progressively greater carcass use or "
        "food scarcity before extinction at that site. This supports a flesh-focused hypercarnivore interpretation, but it does not identify "
        "a single prey species, hunting style, or social structure."
    )
    add_body(
        doc,
        "Brain and endocast anatomy is broadly pantherine. Endocranial work documents a large absolute brain and lion-like organization, "
        "with some proportional differences such as reduced cephalic flexure [5]. Neither endocranial anatomy nor mtDNA can resolve whether "
        "American lions formed prides, lived solitarily, possessed a mane, or carried a particular coat pattern. Those are high-interest but "
        "currently underdetermined traits."
    )

    add_h2(doc, "A phenotype evidence ladder")
    add_table(
        doc,
        ["Trait domain", "Evidence base", "Status for reconstruction"],
        [
            ("Skeleton and proportions", "Multiple fossil skeletons; craniodental and postcranial comparisons", "Relatively strong"),
            ("Major locomotor muscles", "Specimen-level reconstruction using modern lion homology", "Moderate to strong"),
            ("Body mass", "Several scaling and volumetric methods", "Moderate; method-sensitive"),
            ("Dietary texture", "Dental microwear at La Brea", "Moderate; locality-specific"),
            ("Brain shape", "Endocasts and comparative anatomy", "Moderate"),
            ("Coat, mane, vocalization", "No direct soft-tissue evidence", "Unknown"),
            ("Sociality and development", "Inferences from living cats only", "Unknown / hypothesis only"),
        ],
        [1.55, 2.95, 2.0],
        font_size=8.6,
    )


def relationships(doc: Document) -> None:
    add_section_heading(
        doc,
        "2",
        "Relationship to living cats",
        subtitle="Why African lion is the primary reference and tiger is the secondary comparator.",
    )
    add_body(
        doc,
        "Mitochondrial evidence consistently places Panthera atrox within the lion/cave-lion radiation [1,2]. Salis and colleagues' expanded "
        "mitogenome study recovered American and Eurasian cave lions as distinct geographic clades, estimated their mitochondrial split at "
        "about 165 thousand years ago (95% interval approximately 145-185 thousand years), and estimated the American-lion mitochondrial "
        "common ancestor near 81 thousand years ago [1]. These are maternal-lineage dates, not complete species divergence dates."
    )
    add_body(
        doc,
        "Nuclear data from cave lions reinforce the usefulness of a lion-first comparative framework while showing that relationships are "
        "more complex than one mitochondrial tree. Two cave-lion nuclear genomes published in 2020 supported a distinct cave-lion lineage "
        "and an ancient shared ancestry with living lions [6]. A 2026 analysis of twelve cave-lion genomes extended sampling across more than "
        "100,000 years and detected limited Late Pleistocene gene flow with modern-lion ancestors in Central/East Asia [7]. This newer work "
        "also pushed the inferred cave-versus-modern split deeper than earlier estimates. The practical lesson is to use multiple genomes and "
        "both mitochondrial and nuclear evidence rather than treating a single tree as final."
    )

    add_h2(doc, "Reference hierarchy")
    add_table(
        doc,
        ["Reference", "Primary value", "Key limitation", "Recommended role"],
        [
            ("African lion (Panthera leo)", "Closest living anatomical, developmental, and reproductive proxy; chromosome-scale assembly", "Not identical to extinct lion lineages", "Primary map, annotation, and potential chassis"),
            ("Cave lion (Panthera spelaea)", "Closest extinct genomic precedent; multiple paleogenomes now available", "Extinct; preservation and population structure vary", "Bridge for ancestral-state inference"),
            ("Tiger (Panthera tigris)", "High-quality genome; comparative Panthera outgroup", "More distant in anatomy and genealogy", "Secondary map and reference-bias control"),
            ("Leopard, jaguar, snow leopard", "Broader Panthera polarization", "Increasing distance", "Filter lineage-specific versus ancestral alleles"),
            ("Domestic cat", "Best-developed feline cell, cloning, and editing toolkit", "Outside Panthera; small-bodied and behaviorally divergent", "Methods development, never phenotype proxy"),
        ],
        [1.35, 2.05, 1.55, 1.55],
        font_size=8.3,
    )

    add_h2(doc, "Why not make tiger the default chassis?")
    add_body(
        doc,
        "Tiger is scientifically valuable because its genome helps detect mapping bias, polarize alleles, and separate lion-lineage changes "
        "from older Panthera states [10]. It is not the preferred default chassis because the target is lion-like in cranial, postcranial, and "
        "mitochondrial evidence. Every unnecessary evolutionary step complicates interpretation of gene regulation, development, morphology, "
        "behavior, reproduction, and welfare. Tiger-derived alleles should be considered only when a specific ancestral-state or functional "
        "analysis supports them—not because tigers are also large cats."
    )

    add_h2(doc, "Genome resources already available")
    add_body(
        doc,
        "PanLeo1.0 provides a chromosome-scale African-lion assembly built with linked reads, Hi-C, and long-read data; the tiger genome and "
        "subsequent assemblies provide a second Panthera scaffold [9,10]. Comparative analyses show extensive chromosomal synteny among lion, "
        "tiger, and domestic cat. This does not eliminate reference bias, structural variation, or assembly gaps, but it sharply improves the "
        "starting position for mapping short ancient fragments, annotating genes, and designing targeted capture panels."
    )
    add_callout(
        doc,
        "REFERENCE STRATEGY",
        "Map pilot reads independently to African lion and tiger, compare endogenous-content estimates and damage-aware genotype likelihoods, "
        "then construct a graph or multi-Panthera reference if depth justifies it. A lion-only pipeline is convenient but can pull degraded "
        "reads toward the modern-lion allele.",
    )


def mtdna_methods(doc: Document) -> None:
    add_section_heading(
        doc,
        "3",
        "Mitochondrial archive and analytical workflow",
        subtitle="A reproducible reanalysis of public consensus sequences, with the inferential boundary kept explicit.",
    )
    add_h2(doc, "What was assembled")
    add_body(
        doc,
        "The local archive contains 26 mitochondrial records: 18 American lions and eight whole-mitogenome comparators. The American-lion "
        "component comprises eleven whole or near-complete mitogenomes from the expanded Salis et al. dataset [1], four short control-region "
        "HVR1 haplotypes, and three ATP8 fragments from the earlier Barnett et al. study [2]. The whole-mitogenome comparison set includes two "
        "cave lions and one representative each of African lion, Asiatic lion, leopard, jaguar, tiger, and snow leopard."
    )
    add_table(
        doc,
        ["Data partition", "P. atrox", "Comparators", "Aligned length", "Purpose"],
        [
            ("Whole / near-complete mtDNA", "11", "8", "17,392 columns", "Phylogeny, diversity, variant inventory"),
            ("HVR1 control region", "4", "0", "210 columns", "Descriptive short-locus diversity"),
            ("ATP8 fragment", "3", "0", "143 columns", "Descriptive identity check"),
            ("Total archive", "18", "8", "Partitioned", "Accession and provenance ledger"),
        ],
        [1.45, 0.75, 0.85, 1.25, 2.2],
        font_size=8.7,
    )

    add_h2(doc, "Workflow")
    add_numbered(doc, "Provenance. Public GenBank accessions, taxon labels, sequence lengths, and source URLs were captured in a metadata table. Input and configuration SHA-256 hashes were recorded.", bold_lead="Provenance.")
    add_numbered(doc, "Validation. FASTA and alignment alphabets, expected outputs, and completeness were checked; stale outputs were cleared and writes were atomic.", bold_lead="Validation.")
    add_numbered(doc, "Alignment. Whole mtDNA, HVR1, and ATP8 were aligned separately with MAFFT 7.526 using its automatic strategy [18]. Fragments were not forced into the whole-mitogenome tree.", bold_lead="Alignment.")
    add_numbered(doc, "Variation and diversity. Canonical nucleotide variation, gap-associated events, transition/transversion counts, call completeness, haplotypes, and comparable-site p-distances were calculated for each partition.", bold_lead="Variation and diversity.")
    add_numbered(doc, "Phylogeny. IQ-TREE 2.4.0 performed ModelFinder selection and maximum-likelihood inference with 1,000 ultrafast bootstrap replicates, seed 20260714, and one compute thread [19-21].", bold_lead="Phylogeny.")
    add_numbered(doc, "Reporting. Machine-readable outputs, the exact commands, software versions, random seed, run timing, checksums, and an evidence-focused report were preserved.", bold_lead="Reporting.")

    add_h2(doc, "Reproducibility snapshot")
    add_table(
        doc,
        ["Field", "Production value"],
        [
            ("Run ID", "62eac343-50cc-46eb-94f6-7029d9616f18"),
            ("Completion", "2026-07-14 16:46:56 UTC"),
            ("Runtime", "13.038 seconds"),
            ("Platform", "Windows 11; Python 3.12.13"),
            ("Whole-mtDNA input", "19 records; 11 P. atrox"),
            ("Alignment missing fraction", "0.062893"),
            ("QC", "34 warnings; 0 errors"),
            ("Random seed", "20260714"),
        ],
        [2.15, 4.35],
        font_size=8.8,
        compact=True,
    )

    add_h2(doc, "Quality-control findings")
    add_body(
        doc,
        "The run produced 14 ambiguity warnings and 20 missing-metadata warnings, but no blocking errors. American-lion consensus ambiguity "
        "ranged from 0.18% to 4.84% in the staged sequences. The two 2026 Japanese cave-lion comparators carried more ambiguous sequence: "
        "14.95% and 23.07% in the archive records. In the alignment, PV930010.1 had 25.91% gap/ambiguity and failed IQ-TREE's composition "
        "chi-square test (p = 0.0224). That cave-lion record should therefore be retained with sensitivity analyses, not treated as equivalent "
        "to the most complete sequences."
    )
    add_callout(
        doc,
        "AUTHENTICATION BOUNDARY",
        "The local QC and authentication scores test accession metadata, sequence consistency, and consensus quality. Because the reanalysis "
        "starts from deposited consensus sequences, it cannot independently measure ancient-DNA terminal damage, read duplication, contamination, "
        "library chemistry, or replication. Those require the raw reads and, ideally, new extracts.",
        fill=PALE_AMBER,
        accent=AMBER,
    )


def mtdna_results(doc: Document) -> None:
    add_section_heading(
        doc,
        "4",
        "Mitochondrial results",
        subtitle="What the reanalysis adds to the biological case—and what it deliberately withholds.",
    )
    add_h2(doc, "Whole-mitogenome alignment and variant inventory")
    add_body(
        doc,
        "The 19-sequence whole-mitogenome alignment contains 17,392 columns with an overall missing fraction of 6.2893%. IQ-TREE recognized "
        "2,967 canonical nucleotide-variable sites, including 1,463 parsimony-informative sites and 1,504 singleton sites. The broader variant "
        "table records 3,763 columns that differ by nucleotide and/or gap: 2,789 SNP-type columns and 974 indel-type columns. These counts answer "
        "different questions and should not be conflated. Across multi-allelic comparisons, the table contains 2,817 transition allele-pairs and "
        "358 transversion allele-pairs."
    )
    add_table(
        doc,
        ["Metric", "Result", "Interpretation"],
        [
            ("Aligned columns", "17,392", "Whole/near-complete mtDNA alignment"),
            ("Canonical variable sites", "2,967", "Sites with nucleotide variation recognized by IQ-TREE"),
            ("Parsimony-informative sites", "1,463", "Canonical alleles represented at least twice"),
            ("Singleton sites", "1,504", "One sequence carries a canonical minor state"),
            ("Nucleotide/gap-variable columns", "3,763", "Includes gap-associated events"),
            ("SNP-type / indel-type", "2,789 / 974", "Classification in the local variant table"),
            ("Transition / transversion allele-pairs", "2,817 / 358", "Pairwise allele-class counts, not site counts"),
        ],
        [2.0, 1.35, 3.15],
        font_size=8.5,
    )

    add_h2(doc, "American-lion maternal diversity")
    add_body(
        doc,
        "All eleven whole or near-complete American-lion sequences are distinct observed haplotypes, yielding haplotype diversity h = 1.0. "
        "Mean pairwise nucleotide p-distance is 0.003514 across all 55 qualifying pairs, with a minimum pairwise overlap of 15,794 bases and "
        "mean overlap of 16,424.4 bases. Haplotype diversity of 1.0 does not mean maximal genomic diversity; it means that no two sampled "
        "mitochondrial consensus sequences are identical in this eleven-sample set."
    )
    add_table(
        doc,
        ["Partition", "n", "Haplotypes", "h", "Mean p-distance", "Usable pairs", "Overlap"],
        [
            ("Whole mtDNA", "11", "11", "1.0", "0.003514", "55", "15,794-16,424 mean"),
            ("HVR1", "4", "4", "1.0", "0.018388", "6", "194-198.7 mean"),
            ("ATP8", "3", "1", "0.0", "0.000000", "3", "143"),
        ],
        [1.15, 0.45, 0.75, 0.45, 1.25, 0.8, 1.65],
        font_size=8.3,
    )
    add_body(
        doc,
        "The four short HVR1 records also represent four observed haplotypes (h = 1.0) with mean p-distance 0.018388, but the comparison rests "
        "on only six pairs and approximately 194-199 comparable bases. The three ATP8 fragments are identical across 143 aligned bases. That "
        "small invariant fragment cannot support a claim of functional conservation across the species, and no phenotype or selection inference "
        "was attempted from it."
    )

    add_h2(doc, "Maximum-likelihood phylogeny")
    add_body(
        doc,
        "ModelFinder selected TPM2u+F+G4 by the Bayesian information criterion. The best-tree log likelihood was -42,531.2125 and total tree "
        "length was 0.3035 substitutions per site; the consensus-tree log likelihood was -42,531.380359. The tree is unrooted. It strongly "
        "recovers several close American-lion pairs and clusters (for example OK513019.1 + OK513018.1 at 100% ultrafast bootstrap; "
        "OK513012.1 + OK513010.1 at 95%; OK513009.1 + OK512983.1 at 97%). The two cave-lion sequences and the African + Asiatic lion pair each "
        "receive 100% support as pairs."
    )
    add_body(
        doc,
        "The sampled American lions occur on several maternal branches rather than collapsing into one identical sequence. However, the "
        "unrooted topology, small and uneven comparator set, a near-zero internal branch, and the composition failure in PV930010.1 preclude "
        "using this run as a complete species tree. Published analyses with broader sampling and explicit dating remain the basis for divergence "
        "claims [1,2]. Ultrafast bootstrap measures repeatability under the fitted analysis; it is not a probability that the biological history "
        "is correct."
    )

    add_h2(doc, "Geographic signal and sampling bias")
    add_body(
        doc,
        "The eleven georeferenced whole-mitogenome American lions are highly clustered: six from Natural Trap Cave, Wyoming; four from the "
        "Consolidated Pit 48 assemblage near Edmonton, Alberta; and one from Sixtymile, Yukon. This provides useful northern and northwestern "
        "coverage but is not a continent-wide sample. The local analysis therefore withheld FST, Mantel or isolation-by-distance testing, and "
        "regional adaptation claims. A nuclear program should intentionally add southern and temporally distinct specimens."
    )
    add_table(
        doc,
        ["Locality", "Whole mtDNA", "Approx. coordinates", "Program value"],
        [
            ("Natural Trap Cave, Wyoming", "6", "44.97 N, 108.19 W", "Dense locality series; replication and intra-site diversity"),
            ("Edmonton area, Alberta", "4", "53.64 N, 113.28 W", "Second regional cluster"),
            ("Sixtymile, Yukon", "1", "63.99 N, 140.78 W", "Old northern record; high scientific priority"),
        ],
        [1.9, 1.0, 1.35, 2.25],
        font_size=8.5,
    )

    add_h2(doc, "Analyses deliberately withheld")
    for text in [
        "Calibrated BEAST divergence dating: no curated clock model, radiocarbon table, or defensible calibration package was supplied.",
        "Tajima's D: partition lengths and sample sizes do not support an unreviewed population-genetic interpretation.",
        "FST, Mantel tests, and isolation by distance: geographic sampling is too clustered and sparse.",
        "Selection, adaptation, and phenotype: mtDNA consensus variation cannot specify body size, musculature, coat, behavior, or edit targets.",
        "Fragment-tree stability: HVR1 and ATP8 were kept as descriptive partitions rather than appended to the whole-mitogenome tree.",
    ]:
        add_bullet(doc, text)

    add_callout(
        doc,
        "WHAT THE mtDNA DOES PROVE",
        "Authentic American-lion mitochondrial sequence has been recoverable from multiple specimens; the archive contains biologically useful "
        "maternal variation; and the species can be investigated with modern phylogenomic workflows. It does not prove that a specific specimen "
        "will yield a high-coverage nuclear genome or reveal the organism's full phenotype.",
        fill=PALE_GREEN,
        accent=GREEN,
    )


def nuclear_feasibility(doc: Document) -> None:
    add_section_heading(
        doc,
        "5",
        "Why a nuclear genome is a credible next step",
        subtitle="Strong technical precedent, a favorable reference landscape, and one essential caveat: preservation governs success.",
    )
    add_h2(doc, "Positive indicators")
    add_body(
        doc,
        "The expanded mtDNA dataset was generated from ancient lion material using silica-based extraction, dual-index libraries, partial UDG "
        "treatment, and mitochondrial bait enrichment [1]. Successful near-complete mitogenomes demonstrate the survival of short endogenous "
        "DNA molecules in several specimens and validate taxonomic identity. Northern cave and permafrost-adjacent contexts are often favorable "
        "for ancient-DNA preservation, making the Sixtymile and Natural Trap Cave series logical screening priorities."
    )
    add_body(
        doc,
        "The strongest precedent comes from cave lions. Nuclear paleogenomes were recovered from two Late Pleistocene cave lions in 2020, at "
        "mean depths of roughly 5.3x and 0.6x [6]. In 2026, twelve cave-lion genomes spanning more than 100,000 years supported demographic, "
        "functional, and admixture analyses [7]. A contemporaneous Japanese study combined ancient genomic and proteomic evidence from cave-lion "
        "remains [8]. These studies do not guarantee American-lion success, but they demonstrate that extinct lion-lineage nuclear molecules can "
        "be recovered, mapped, authenticated, and compared to living Panthera."
    )

    add_h2(doc, "Why mtDNA is encouraging but not dispositive")
    add_body(
        doc,
        "Each cell carries many mitochondrial genomes but only two copies of each autosome. Mitochondrial capture can therefore succeed when "
        "the surviving nuclear fraction is too low for an economical whole genome. The existing Salis libraries were enriched specifically for "
        "mitochondrial molecules, so their raw sequence files are not equivalent to shallow shotgun libraries. Nevertheless, off-target reads "
        "from BioProject PRJEB48139 can be re-mined cheaply to estimate whether any nuclear signal survives, characterize fragment length and "
        "damage, and rank libraries for further work."
    )
    add_callout(
        doc,
        "LOW-COST FIRST TEST",
        "Reprocess PRJEB48139 at the raw-read level. Remove duplicates, authenticate terminal damage, estimate contamination, and map off-target "
        "reads independently to lion and tiger. A credible nuclear hit rate would prioritize the associated extracts; a null result would not "
        "rule out better molecules in a new, non-capture library from the same specimen.",
    )

    add_h2(doc, "Sequencing difficulty: a quantitative framing")
    add_body(
        doc,
        "A lion genome is approximately 2.4-2.5 gigabases [9,10]. At 1% endogenous DNA, obtaining one-fold average nuclear coverage requires "
        "on the order of 250 gigabases of raw sequence before losses from duplication, trimming, and mapping; at 10% endogenous DNA, the same "
        "idealized target is roughly 25 gigabases. These are planning-scale values, not quotes. Library complexity and fragment survival often "
        "determine whether additional sequencing adds new bases or mainly duplicates. This is why a 5-20 million-read screen across many "
        "specimens is more rational than committing immediately to deep sequencing of one fossil."
    )
    add_table(
        doc,
        ["Feasibility factor", "American-lion position", "Effect on risk"],
        [
            ("Ancient endogenous DNA", "mtDNA proven; nuclear unknown", "Positive signal, major residual uncertainty"),
            ("Close reference genome", "Chromosome-scale African lion available", "Lowers mapping and annotation risk"),
            ("Second Panthera reference", "Tiger and other Panthera genomes available", "Enables bias and ancestral-state tests"),
            ("Extinct-lineage precedent", "Multiple cave-lion paleogenomes", "Lowers method risk"),
            ("Specimen availability", "Several northern mtDNA-positive series", "Supports screening rather than single-shot sampling"),
            ("Geographic completeness", "Current genomes are northern-clustered", "Requires southern and temporal expansion"),
            ("Living-cell system", "No P. atrox cells; domestic-cat methods only", "High downstream engineering risk"),
        ],
        [1.65, 2.6, 2.25],
        font_size=8.5,
    )

    add_h2(doc, "A defensible paleogenome target")
    add_body(
        doc,
        "The program should not seek one canonical 'American lion genome.' The mtDNA data already reveal multiple maternal haplotypes, and the "
        "geographic sample is biased northward. A scientifically useful deliverable is one moderate- or high-coverage anchor genome plus several "
        "lower-coverage individuals from different regions and time bins. This makes it possible to distinguish fixed or recurrent American-lion "
        "states from private mutations, damage artifacts, and population variation."
    )
    add_body(
        doc,
        "For low-depth genomes, pseudo-haploid or genotype-likelihood methods may support population history while remaining inadequate for a "
        "precise diploid edit list. For proxy design, high-confidence local haplotypes, structural variation, regulatory sequence, and phased "
        "regions matter. The paleogenomics and engineering deliverables therefore have different minimum depths and should be gated separately."
    )


def saber_comparison(doc: Document) -> None:
    add_section_heading(
        doc,
        "6",
        "American lion versus saber-toothed cats",
        subtitle="A lower-complexity comparative-engineering target, with equal care required for ancient-DNA recovery and animal welfare.",
    )
    add_image(
        doc,
        ASSET_DIR / "atrox_smilodon.jpg",
        5.9,
        "Figure 2. Mounted Panthera atrox and Smilodon fatalis skeletons. Photograph: Jonathan Chen, CC BY-SA 4.0, via Wikimedia Commons. "
        "The comparison highlights a lion-like versus saber-toothed developmental target; it does not imply preserved behavior or soft tissue.",
    )
    add_h2(doc, "The central asymmetry")
    add_body(
        doc,
        "American-lion proxy research can begin from a close living Panthera with a homologous body plan. Saber-toothed cats belong to an extinct "
        "felid radiation with no equally close living analogue. A draft Smilodon populator genome recovered in 2021 showed both the promise of "
        "paleogenomics and the depth of the problem: Machairodontinae diverged from living cats on the order of 20 million years ago, and the "
        "available Smilodon genome remained low coverage (about 0.7x) despite extensive sequencing [11]."
    )
    add_body(
        doc,
        "The difference is not merely a count of nucleotide substitutions. Saber-tooth form depends on coordinated craniofacial growth, tooth "
        "development and eruption, jaw mechanics, neck musculature, shoulder and forelimb architecture, and sensory-motor integration. Many "
        "causal variants are likely regulatory, pleiotropic, or structurally complex. In American lion, a far larger fraction of the target "
        "anatomy is already expressed by the living-lion developmental system, although exceptional size and any lineage-specific traits still "
        "require discovery and validation."
    )

    add_h2(doc, "Comparative feasibility")
    add_table(
        doc,
        ["Dimension", "American lion", "Smilodon / saber-tooth", "Strategic consequence"],
        [
            ("Living reference", "African lion within Panthera", "No living machairodontine", "Lion program starts closer to target state"),
            ("Evolutionary distance", "Lion/cave-lion radiation; shallow on felid scale", "Roughly 20 My from living felids", "Fewer uncertain ancestral reconstructions for P. atrox"),
            ("Body-plan homology", "Pantherine skeleton and musculature", "Highly specialized skull, canines, neck, forelimbs", "Lower developmental redesign burden for P. atrox"),
            ("Reference assembly", "Chromosome-scale African lion", "Low-coverage Smilodon draft plus distant references", "Better mapping and annotation for P. atrox"),
            ("Paleogenome precedent", "Multiple cave-lion genomes; P. atrox still missing", "One low-coverage Smilodon populator draft", "Both need more genomes"),
            ("Ancient-DNA preservation", "Specimen-specific", "Specimen-specific", "Neither is automatically easy to sequence"),
            ("Popular appeal", "Iconic giant lion", "Iconic saber-tooth", "Both support high-impact engagement"),
            ("Welfare and reproduction", "Unproven in edited big cats", "Unproven and more developmentally divergent", "Both require strict gates"),
        ],
        [1.25, 1.75, 1.75, 1.75],
        font_size=7.85,
    )
    add_callout(
        doc,
        "PRECISE CLAIM",
        "American-lion proxy engineering is plausibly easier than saber-tooth proxy engineering because the comparative and developmental "
        "distance is much smaller. Recovering a nuclear genome is not automatically easier: preservation, endogenous fraction, and library "
        "complexity dominate that part of the problem.",
        fill=PALE_GREEN,
        accent=GREEN,
    )

    add_h2(doc, "What cannot yet be estimated")
    add_body(
        doc,
        "No responsible edit-count estimate can be made without a multi-individual American-lion nuclear dataset. Counting differences between "
        "one ancient consensus and one modern lion would mix true lineage changes with population variation, postmortem damage, reference bias, "
        "and assembly error. Even a high-confidence fixed difference is not automatically phenotypically causal. The engineering comparison is "
        "therefore a relative complexity argument, not a promise that dozens—or any specific number—of edits will recreate the animal."
    )


def roadmap(doc: Document) -> None:
    add_section_heading(
        doc,
        "7",
        "A gated research program",
        subtitle="Each phase creates standalone scientific value and has a decision threshold before the next phase begins.",
    )
    add_h2(doc, "Program architecture")
    add_table(
        doc,
        ["Phase", "Work package", "Core deliverable", "Go / no-go gate"],
        [
            ("0", "Re-mine existing raw data", "Off-target nuclear yield, damage, contamination, duplication, reference-bias comparison", "Go if authentic nuclear reads or promising library complexity are detected; otherwise proceed only with high-value new specimens"),
            ("1", "Specimen governance and screen", "20-40 specimens with museum/Indigenous agreements; 5-20M shallow reads per library", "Advance specimens with authentic damage, acceptable contamination, and useful complexity"),
            ("2", "Pilot nuclear recovery", "Replicated libraries, lion/tiger mapping, capture option, independent extraction where possible", "Advance if coverage scales and results replicate"),
            ("3", "Multi-individual paleogenome", "At least 3-5 individuals; one anchor genome and geographic/temporal companions", "Advance engineering only if population-aware variants are robust"),
            ("4", "Comparative annotation", "Damage-filtered candidate variants, structural variants, regulatory hypotheses", "Advance candidates with orthogonal evidence and plausible mechanism"),
            ("5", "Cellular validation", "Lion/feline cell assays, organoids or reporters, small reversible edit sets", "Advance only with expected function and acceptable off-target profile"),
            ("6", "Reproductive and welfare feasibility", "Independent ethics review; surrogate, gestation, neonatal, and lifetime welfare plan", "No embryo or gestation without demonstrated safety and conservation rationale"),
            ("7", "Managed proxy research, if justified", "Ex situ, monitored animals; transparent phenotype and welfare assessment", "No release without ecological, legal, stakeholder, and conservation case"),
        ],
        [0.5, 1.35, 2.35, 2.3],
        font_size=7.6,
    )

    add_h2(doc, "Phase 0: desktop feasibility")
    add_body(
        doc,
        "Download the PRJEB48139 raw libraries linked to the mtDNA-positive specimens. Reconstruct adapters and indexes from the methods and "
        "metadata; merge overlapping reads; deduplicate by molecule; measure fragment length and cytosine-deamination profiles; screen for human, "
        "microbial, and modern-felid contamination; and map off-target reads to both PanLeo1.0 and tiger. Report endogenous nuclear fraction, "
        "unique mapped bases per million reads, mitochondrial enrichment, complexity curves, sex-chromosome signals, and specimen-level uncertainty."
    )

    add_h2(doc, "Phase 1: specimen selection and governance")
    add_body(
        doc,
        "Build the sample frame with curators, source communities, and relevant Indigenous nations before destructive work. Prioritize material "
        "with secure stratigraphy, radiocarbon context, and cold preservation. Dense tooth cementum, petrous-like cranial regions where ethically "
        "and anatomically appropriate, and compact long-bone cortex can outperform cancellous bone, but non-destructive imaging and curatorial "
        "constraints must drive the choice. Include extraction blanks and independent replication from the outset."
    )
    add_body(
        doc,
        "The current mitochondrial geography argues for a balanced design: replicate the Sixtymile, Natural Trap Cave, and Edmonton signals, then "
        "add southern North American localities and late-glacial time bins. A small number of well-contextualized specimens is preferable to a "
        "large set with ambiguous provenance."
    )

    add_h2(doc, "Phase 2-3: from screen to paleogenome")
    for text, lead in [
        ("Library strategy. Use partial-UDG libraries for reliable genotyping while retaining a non-UDG or UDG-half fraction for damage authentication; consider single-stranded libraries for highly degraded molecules.", "Library strategy."),
        ("Reference strategy. Map to African lion and tiger, quantify reference bias, and consider a Panthera graph reference when sufficient variation is available.", "Reference strategy."),
        ("Capture fallback. If shotgun endogenous DNA is low but authentic, a tiled Panthera nuclear capture panel can test targeted loci and enrich phylogenetically informative sequence before whole-genome spending.", "Capture fallback."),
        ("Replication. Re-extract priority specimens and require concordant damage-aware genotypes; protect against index hopping, laboratory contamination, and batch effects.", "Replication."),
        ("Population design. Target at least three to five individuals across localities and time, with one moderate/high-depth anchor and multiple lower-depth genomes.", "Population design."),
    ]:
        add_bullet(doc, text, bold_lead=lead)

    add_h2(doc, "Phase 4-5: candidate discovery and cell validation")
    add_body(
        doc,
        "Candidate discovery should require convergence of evidence: recurrence across American-lion individuals, polarization with cave lions and "
        "other Panthera, absence of damage and mapping artifacts, conservation or regulatory plausibility, and relevance to a defined phenotype. "
        "Body-size and muscle candidates are especially likely to be polygenic and regulatory. Many differences may be neutral and should never "
        "be edited simply because they distinguish two assemblies."
    )
    add_body(
        doc,
        "Feline genome editing has been demonstrated in domestic-cat cells and live animals, including single-locus CRISPR editing and somatic-cell "
        "nuclear transfer [12-15]. That is proof of concept for a feline toolchain, not proof of safe multiplex editing in lions. Begin with "
        "reporter assays, primary feline or lion fibroblasts where ethically sourced, induced pluripotent systems if established, and tissue-relevant "
        "organoids. Use small edit sets with reversibility and explicit stop criteria."
    )

    add_h2(doc, "Phase outputs that stand alone")
    add_table(
        doc,
        ["Stop point", "Scientific value even if the program stops"],
        [
            ("After raw-read audit", "First specimen-ranked estimate of American-lion nuclear survival"),
            ("After screening", "Ancient-DNA preservation map and museum sampling framework"),
            ("After pilot genome", "First authenticated Panthera atrox nuclear sequence"),
            ("After multi-individual genomes", "Population history, diversity, and lion/cave-lion evolutionary resolution"),
            ("After comparative annotation", "Validated hypotheses for felid size, muscle, sensory, and environmental biology"),
            ("After cell studies", "New big-cat conservation-genomics and reproductive tools"),
        ],
        [1.65, 4.85],
        font_size=8.6,
    )


def governance(doc: Document) -> None:
    add_section_heading(
        doc,
        "8",
        "Proxy design, welfare, and governance",
        subtitle="The deliverable would be a scientifically characterized proxy—not a literal resurrection.",
    )
    add_h2(doc, "Terminology and biological reality")
    add_body(
        doc,
        "Genome editing of a living lion could produce an organism carrying selected American-lion-like alleles and traits. It could not restore "
        "the complete extinct genotype, mitochondrial-nuclear coadaptation, prenatal environment, microbiome, learned behavior, culture, or "
        "Pleistocene ecosystem. Both the IUCN guidance and the de-extinction literature recommend describing such organisms as proxies of extinct "
        "species [16,17]. The project should define target traits and conservation value before choosing edits."
    )

    add_h2(doc, "Reproductive evidence is a warning, not a shortcut")
    add_body(
        doc,
        "Domestic cats have been cloned by nuclear transfer, and African wildcat clones have been produced using domestic-cat oocytes and "
        "surrogates [13-15]. Those demonstrations establish technical possibility across closely related feline systems, but efficiency and welfare "
        "were poor in early work: the African-wildcat study reported substantial stillbirth and neonatal loss, with only two healthy survivors "
        "among seventeen cloned kittens. The result argues for rigorous preclinical development, not for immediate extrapolation to lions."
    )
    add_callout(
        doc,
        "NON-NEGOTIABLE WELFARE GATE",
        "No embryo transfer should occur until edit accuracy, karyotype, epigenetic state, placental compatibility, gestational monitoring, neonatal "
        "care, social housing, lifetime veterinary care, and a humane stopping plan have passed independent review. A compelling species does not "
        "justify avoidable surrogate or offspring harm.",
        fill=PALE_RED,
        accent=RED,
    )

    add_h2(doc, "Risk register")
    add_table(
        doc,
        ["Risk", "Failure mode", "Mitigation / gate"],
        [
            ("Ancient-DNA false confidence", "mtDNA success is mistaken for nuclear depth", "Shallow shotgun screens and complexity curves before deep spend"),
            ("Reference bias", "Ancient reads preferentially match modern-lion alleles", "Dual reference mapping, graph references, damage-aware likelihoods"),
            ("Single-genome essentialism", "Private mutations become species targets", "Multi-individual sampling and population filters"),
            ("Phenotype overclaim", "Sequence difference is assumed causal", "Functional evidence ladder and cell validation"),
            ("Multiplex-edit burden", "Off-target, structural, or epigenetic damage", "Small edit sets, long-read validation, reversible staging"),
            ("Surrogate harm", "Gestational mismatch or neonatal mortality", "Independent welfare review; no gestation before preclinical criteria"),
            ("Governance failure", "Museum or Indigenous interests are bypassed", "Co-developed sampling, data, benefit, and attribution agreements"),
            ("Conservation opportunity cost", "Proxy work displaces living-lion conservation", "Ring-fenced conservation deliverables and transparent accounting"),
            ("Ecological mismatch", "A proxy lacks a defensible habitat or role", "Ex situ research first; no release presumption"),
            ("Public misrepresentation", "Proxy marketed as an exact extinct animal", "Auditable trait dossier and plain-language uncertainty statements"),
        ],
        [1.35, 2.3, 2.85],
        font_size=7.9,
    )

    add_h2(doc, "Conservation co-benefits")
    add_body(
        doc,
        "The platform should produce direct benefits for living lions: improved reference assemblies and pangenomes; cryobanked cell lines; "
        "noninvasive or low-input genomics; reproductive-health knowledge; pathogen and immune-variation data; and training or funding tied to "
        "African and Asian lion conservation. These are not public-relations add-ons. They are a test of whether the program contributes to "
        "current biodiversity while exploring an extinct lineage."
    )
    add_body(
        doc,
        "An ecological-release case is presently absent. Modern North America is not the terminal Pleistocene, and an American-lion proxy would "
        "be a large apex predator with major welfare, land-use, legal, and community implications. The near-term scientifically responsible "
        "endpoint is an ex situ paleogenomics and cell-biology program; any later animal or release proposal requires a separate decision process."
    )


def conclusion(doc: Document) -> None:
    add_section_heading(
        doc,
        "9",
        "Recommendation to Colossal Biosciences",
        subtitle="A high-impact, staged opportunity with a clear first experiment and honest stopping rules.",
    )
    add_callout(
        doc,
        "THE ASK",
        "Commission a 90-day Phase 0 feasibility sprint and museum-partnership design: re-mine the existing raw libraries, rank specimens for "
        "nuclear survival, establish governance partners, and produce a costed 20-40-specimen shallow-screen plan.",
        fill=PALE_GREEN,
        accent=GREEN,
    )
    add_body(
        doc,
        "The American lion is unusually well positioned at the intersection of paleontology, paleogenomics, comparative anatomy, and public "
        "engagement. The mitochondrial foundation is already broader than a single barcode: eleven near-complete American-lion mitogenomes, "
        "multiple maternal haplotypes, short-locus legacy data, a reproducible comparative alignment, and a modern maximum-likelihood analysis. "
        "Its anatomy is reconstructable from a close living lion model, and cave-lion paleogenomes demonstrate that extinct lion-lineage nuclear "
        "recovery is not hypothetical."
    )
    add_body(
        doc,
        "This makes Panthera atrox a compelling candidate for a nuclear-genome discovery program and, if the evidence survives each gate, a "
        "more tractable proxy-reconstruction target than saber-toothed cats with comparable popular appeal. The African lion should be the "
        "primary reference and potential chassis; tiger should serve as a comparative reference and source of specifically validated ancestral "
        "states, not as the default chassis."
    )
    add_body(
        doc,
        "The project should be sold on what can be delivered first: the first multi-individual American-lion nuclear dataset, a high-resolution "
        "map of lion-lineage evolution, methods transferable to living-lion conservation, and an auditable assessment of whether proxy traits are "
        "technically and ethically reachable. If nuclear preservation is poor or welfare barriers remain unresolved, those results are scientifically "
        "valuable stop points. If the data are strong, the program advances from evidence rather than spectacle."
    )

    add_h2(doc, "Success criteria for the first decision cycle")
    add_table(
        doc,
        ["Criterion", "Minimum success signal", "Decision"],
        [
            ("Raw-read re-mining", "Authenticated off-target nuclear reads or evidence of useful residual library complexity", "Prioritize linked specimens/extracts"),
            ("Partnership readiness", "Curatorial and source-community framework for ethical sampling and data governance", "Proceed to screen"),
            ("Screen design", "20-40 geographically/temporally purposeful specimens; controls and replication budgeted", "Launch shallow sequencing"),
            ("Reference pipeline", "Concordant lion/tiger mapping and quantified bias", "Use for pilot genomes"),
            ("Communication", "Public language distinguishes paleogenome, proxy, and unknown phenotype", "Maintain scientific trust"),
        ],
        [1.75, 2.9, 1.85],
        font_size=8.3,
    )
    add_h2(doc, "Bottom line")
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.line_spacing = 1.25
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = p.add_run(
        "The American lion is not an easy resurrection. It is something more scientifically valuable: a testable, high-upside extinct-Panthera "
        "program with a strong mitochondrial foundation, a close living reference, a demonstrated paleogenomic precedent, and a rational path "
        "to stop or advance at every stage."
    )
    set_run_font(r, size=14, color=NAVY, bold=True)


def appendices(doc: Document) -> None:
    add_section_heading(doc, "APPENDIX A", "American-lion mtDNA accession ledger", new_page=True)
    add_body(
        doc,
        "The table below lists all 18 American-lion mitochondrial records staged in the local archive. Whole/near-complete records feed the "
        "comparative phylogeny; short HVR1 and ATP8 records remain separate descriptive partitions. Coordinates are analytical locality labels "
        "assigned from the source study where GenBank locality text was missing."
    )
    rows = []
    with METADATA.open(newline="", encoding="utf-8") as handle:
        for rec in csv.DictReader(handle):
            if rec["taxon_group"] != "american_lion":
                continue
            definition = rec["definition"]
            if "control region" in definition:
                locus = "HVR1"
            elif rec["gene"] == "ATP8":
                locus = "ATP8"
            else:
                locus = "whole mtDNA"
            specimen = rec["specimen_id"] or "not supplied"
            if rec["latitude"]:
                locality = f"{rec['latitude']}, {rec['longitude']}"
            else:
                locality = "not supplied"
            rows.append((rec["accession"], locus, rec["sequence_length"], specimen, locality))
    add_table(
        doc,
        ["Accession", "Partition", "bp", "Specimen", "Locality / coordinates"],
        rows,
        [1.2, 1.15, 0.6, 1.75, 1.8],
        font_size=7.6,
        compact=True,
    )

    add_section_heading(doc, "APPENDIX B", "Production analysis record", new_page=True)
    add_h2(doc, "Inputs and software")
    add_table(
        doc,
        ["Element", "Recorded value"],
        [
            ("Whole-mtDNA FASTA", "american_lion_mtDNA/data/raw/whole_mtdna.fasta"),
            ("Input SHA-256", "d96659d3f0dcc19a0fce5e3ebaf6f097be57cd0b24934b3d3079cc14a5577560"),
            ("Configuration SHA-256", "6d1c5e47e7d0768ba5af63506f8a332d9ef41e502af82f09d31dc76b4640c3f0"),
            ("Alignment", "MAFFT 7.526, --auto"),
            ("Phylogeny", "IQ-TREE 2.4.0, -m MFP -B 1000 -seed 20260714 -ninit 20 -ntop 5 -nstop 20 -T 1"),
            ("Selected model", "TPM2u+F+G4 by BIC"),
            ("Best tree", "log L = -42531.2125; total length = 0.3035 substitutions/site"),
            ("Consensus tree", "log L = -42531.380359; unrooted"),
            ("Manifest", "american_lion_mtDNA/results/run_manifest.json"),
        ],
        [1.65, 4.85],
        font_size=8.0,
    )
    add_h2(doc, "Interpretation checklist")
    for text in [
        "The 2,967 canonical variable-site count and 3,763 nucleotide/gap-variable column count use different definitions.",
        "Haplotype diversity h = 1.0 means every sampled consensus haplotype differs; it does not equal whole-genome diversity.",
        "The ML tree is unrooted and includes an uneven comparator panel; it is not a complete species tree.",
        "PV930010.1 failed the composition test and should be included in sensitivity analyses.",
        "Consensus-sequence QC is not raw-read ancient-DNA authentication.",
        "No calibrated dating, selection, phenotype, FST, Mantel, or Tajima's D claim was made by the local run.",
    ]:
        add_bullet(doc, text)

    add_section_heading(doc, "APPENDIX C", "References", new_page=True)
    references = [
        "1. Salis AT, Bray SCE, Lee-Haruna S, et al. (2022). Lions and brown bears colonized North America in multiple synchronous waves of dispersal. Molecular Ecology 31:6407-6421. https://doi.org/10.1111/mec.16267",
        "2. Barnett R, Shapiro B, Barnes I, et al. (2009). Phylogeography of lions (Panthera leo ssp.) reveals three distinct taxa and a late Pleistocene reduction in genetic diversity. Molecular Ecology 18:1668-1677. https://doi.org/10.1111/j.1365-294X.2009.04134.x",
        "3. Cuff AR, Goswami A, Hutchinson JR (2017). Reconstruction of the musculoskeletal system in an extinct lion. Palaeontologia Electronica 20.2.23A:1-25. https://doi.org/10.26879/688",
        "4. DeSantis LRG, Schubert BW, Scott JR, Ungar PS (2012). Implications of diet for the extinction of saber-toothed cats and American lions. PLOS ONE 7:e52453. https://doi.org/10.1371/journal.pone.0052453",
        "5. Cuff AR, Stockey C, Goswami A (2017). Endocranial morphology of the extinct North American lion (Panthera atrox). Brain, Behavior and Evolution 89:200-212. https://doi.org/10.1159/000454705",
        "6. de Manuel M, Barnett R, Sandoval-Velasco M, et al. (2020). The evolutionary history of extinct and living lions. Proceedings of the National Academy of Sciences 117:10927-10934. https://doi.org/10.1073/pnas.1919423117",
        "7. Stanton DWG, et al. (2026). Paleogenomes reveal the evolutionary relationship between modern and cave lions. Cell. https://doi.org/10.1016/j.cell.2026.05.007",
        "8. Sun Y, et al. (2026). The Japanese Archipelago sheltered cave lions, not tigers, during the Late Pleistocene. Proceedings of the National Academy of Sciences 123:e2523901123. https://doi.org/10.1073/pnas.2523901123",
        "9. Armstrong EE, Taylor RW, Prost S, et al. (2020). Long live the king: chromosome-level assembly of the lion (Panthera leo) using linked-read, Hi-C, and long-read data. BMC Biology 18:3. https://doi.org/10.1186/s12915-019-0734-5",
        "10. Cho YS, Hu L, Hou H, et al. (2013). The tiger genome and comparative analysis with lion and snow leopard genomes. Nature Communications 4:2433. https://doi.org/10.1038/ncomms3433",
        "11. Westbury MV, Hartmann S, Barlow A, et al. (2021). A genomic exploration of the early evolution of extant cats and their sabre-toothed relatives. Open Research Europe 1:25. https://doi.org/10.12688/openreseurope.13104.2",
        "12. Lee J, et al. (2024). Generation of Fel d 1 chain 2 genome-edited cats and analysis of their allergenicity. Scientific Reports 14:4987. https://doi.org/10.1038/s41598-024-55464-0",
        "13. Shin T, Kraemer D, Pryor J, et al. (2002). A cat cloned by nuclear transplantation. Nature 415:859. https://doi.org/10.1038/nature723",
        "14. Gomez MC, Pope CE, Giraldo A, et al. (2004). Birth of African wildcat cloned kittens born from domestic cats. Cloning and Stem Cells 6:247-258. https://doi.org/10.1089/clo.2004.6.247",
        "15. Gomez MC, Pope CE, Dresser BL (2004). Nuclear transfer in cats and its application. Theriogenology 61:297-306. https://doi.org/10.1016/S0093-691X(03)00237-2",
        "16. IUCN SSC (2016). IUCN SSC Guiding Principles on Creating Proxies of Extinct Species for Conservation Benefit. Version 1.0. Gland, Switzerland: IUCN Species Survival Commission. https://portals.iucn.org/library/node/46136",
        "17. Shapiro B (2017). Pathways to de-extinction: how close can we get to resurrection of an extinct species? Functional Ecology 31:996-1002. https://doi.org/10.1111/1365-2435.12705",
        "18. Katoh K, Standley DM (2013). MAFFT multiple sequence alignment software version 7: improvements in performance and usability. Molecular Biology and Evolution 30:772-780. https://doi.org/10.1093/molbev/mst010",
        "19. Minh BQ, Schmidt HA, Chernomor O, et al. (2020). IQ-TREE 2: new models and efficient methods for phylogenetic inference in the genomic era. Molecular Biology and Evolution 37:1530-1534. https://doi.org/10.1093/molbev/msaa015",
        "20. Kalyaanamoorthy S, Minh BQ, Wong TKF, von Haeseler A, Jermiin LS (2017). ModelFinder: fast model selection for accurate phylogenetic estimates. Nature Methods 14:587-589. https://doi.org/10.1038/nmeth.4285",
        "21. Hoang DT, Chernomor O, von Haeseler A, Minh BQ, Vinh LS (2018). UFBoot2: improving the ultrafast bootstrap approximation. Molecular Biology and Evolution 35:518-522. https://doi.org/10.1093/molbev/msx281",
        "22. Christiansen P, Harris JM (2009). Craniomandibular morphology and phylogenetic affinities of Panthera atrox: implications for the evolution and paleobiology of the lion lineage. Journal of Vertebrate Paleontology 29:934-945.",
    ]
    for reference in references:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.first_line_indent = Inches(-0.22)
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.line_spacing = 1.08
        r = p.add_run(reference)
        set_run_font(r, size=8.5, color=TEXT)

    add_section_heading(doc, "APPENDIX D", "Image credits and document status", new_page=True)
    add_table(
        doc,
        ["Figure", "Creator / source", "License"],
        [
            ("Cover life reconstruction", "Sergiodlarosa; Wikimedia Commons, file: Panthera leo atrox Sergiodlarosa.jpg", "CC BY-SA 3.0"),
            ("Figure 1 skeleton", "daryl_mitchell; Wikimedia Commons, file: American lion (white background).jpg", "CC BY-SA 2.0"),
            ("Figure 2 P. atrox + Smilodon", "Jonathan Chen; Wikimedia Commons, file: Panthera leo atrox and Smilodon fatalis Page.jpg", "CC BY-SA 4.0"),
        ],
        [1.35, 3.9, 1.25],
        font_size=8.3,
    )
    add_body(
        doc,
        "This prospectus is an independent synthesis prepared from the local American-lion mtDNA archive and cited literature. It is not "
        "affiliated with or endorsed by Colossal Biosciences. Scientific status is current to 15 July 2026. The local mtDNA results are a "
        "reanalysis of public consensus records, not newly generated sequence data."
    )


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = Document()
    configure_document(doc)
    configure_header_footer(doc.sections[0])
    cover(doc)
    executive_summary(doc)
    paleobiology(doc)
    relationships(doc)
    mtdna_methods(doc)
    mtdna_results(doc)
    nuclear_feasibility(doc)
    saber_comparison(doc)
    roadmap(doc)
    governance(doc)
    conclusion(doc)
    appendices(doc)

    # Ensure all sections inherit the same proposal header/footer and page setup.
    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11)
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.header_distance = Inches(0.492)
        section.footer_distance = Inches(0.492)

    core = doc.core_properties
    core.title = "The American Lion as a Priority Candidate for Paleogenomics and Responsible Proxy Reconstruction"
    core.subject = "Technical prospectus for exploratory discussion with Colossal Biosciences"
    core.author = "Independent scientific synthesis"
    core.keywords = "Panthera atrox, American lion, mtDNA, paleogenomics, de-extinction, proxy reconstruction"
    core.comments = "Local mtDNA reanalysis current to 15 July 2026; public consensus sequences."

    doc.save(OUT_FILE)
    print(OUT_FILE)


if __name__ == "__main__":
    main()
