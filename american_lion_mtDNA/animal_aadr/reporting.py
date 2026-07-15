"""Conservative report and vector figure generation."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from html import escape
from pathlib import Path


def write_tree_svg(newick: str, records: list, path: Path) -> None:
    """Render an IQ-TREE Newick consensus as a labelled rectangular SVG."""
    index = 0

    def parse_node():
        nonlocal index
        children = []
        if newick[index] == "(":
            index += 1
            while True:
                children.append(parse_node())
                if newick[index] == ",":
                    index += 1
                    continue
                if newick[index] == ")":
                    index += 1
                    break
        start = index
        while index < len(newick) and newick[index] not in ":,();":
            index += 1
        label = newick[start:index].strip()
        length = 0.0
        if index < len(newick) and newick[index] == ":":
            index += 1; start = index
            while index < len(newick) and newick[index] not in ",();":
                index += 1
            try:
                length = float(newick[start:index])
            except ValueError:
                length = 0.0
        return {"children": children, "label": label, "length": length}

    tree = parse_node()
    leaves = []

    def distances(node, distance=0.0):
        node["distance"] = distance
        if not node["children"]:
            node["y"] = 55 + len(leaves) * 28; leaves.append(node)
        else:
            for child in node["children"]:
                distances(child, distance + child["length"])
            node["y"] = sum(child["y"] for child in node["children"]) / len(node["children"])
    distances(tree)
    max_distance = max((leaf["distance"] for leaf in leaves), default=1.0) or 1.0
    group_by_label = {record.accession: record.taxon_group for record in records}
    colours = {"american_lion": "#b34b28", "cave_lion": "#625c8c"}
    pieces = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="{max(260, 90 + len(leaves)*28)}">',
              '<rect width="100%" height="100%" fill="white"/><text x="30" y="28" font-size="20" font-family="Arial">Maximum-likelihood mitochondrial phylogeny</text>',
              '<text x="700" y="28" font-size="12" font-family="Arial">IQ-TREE ultrafast bootstrap support at internal nodes</text>']

    def draw(node, parent_x=35.0):
        x = 35 + (node["distance"] / max_distance) * 760
        if node is not tree:
            pieces.append(f'<line x1="{parent_x:.1f}" y1="{node["y"]:.1f}" x2="{x:.1f}" y2="{node["y"]:.1f}" stroke="#444"/>')
        if node["children"]:
            ys = [child["y"] for child in node["children"]]
            pieces.append(f'<line x1="{x:.1f}" y1="{min(ys):.1f}" x2="{x:.1f}" y2="{max(ys):.1f}" stroke="#444"/>')
            if node["label"].isdigit():
                pieces.append(f'<text x="{x+3:.1f}" y="{node["y"]-3:.1f}" font-size="9" fill="#555">{node["label"]}</text>')
            for child in node["children"]:
                draw(child, x)
        else:
            group = group_by_label.get(node["label"], "comparison")
            colour = colours.get(group, "#1b6b75")
            pieces.append(f'<circle cx="{x:.1f}" cy="{node["y"]:.1f}" r="3" fill="{colour}"/><text x="{x+7:.1f}" y="{node["y"]+4:.1f}" font-size="11" font-family="Arial" fill="{colour}">{escape(node["label"])}</text>')
    draw(tree)
    pieces.append('</svg>')
    path.write_text("".join(pieces), encoding="utf-8")


def write_figures(records: list, variant_count: int, root: Path) -> None:
    """Create dependency-free SVG overview figures; richer plotting is an optional extension."""
    counts = Counter(record.taxon_group for record in records)
    bars = "".join(f'<rect x="{20+i*80}" y="{180-min(150, n*20)}" width="48" height="{min(150, n*20)}" fill="#9d4e1e"/><text x="{20+i*80}" y="196" font-size="9">{escape(group[:10])}</text><text x="{35+i*80}" y="{172-min(150,n*20)}">{n}</text>' for i, (group, n) in enumerate(sorted(counts.items())))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="220" viewBox="0 0 760 220"><rect width="100%" height="100%" fill="white"/><text x="20" y="25" font-size="18" font-family="Arial">Sequence coverage by taxon</text><line x1="15" y1="180" x2="740" y2="180" stroke="#333"/>{bars}</svg>'
    (root / "figures/alignment_overview.svg").write_text(svg, encoding="utf-8")
    density = f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="160"><rect width="100%" height="100%" fill="white"/><text x="20" y="30" font-size="18" font-family="Arial">Observed variable alignment columns</text><text x="20" y="80" font-size="38" fill="#9d4e1e">{variant_count}</text><text x="20" y="110" font-size="13">Counts depend on staged homologous regions and missing-data handling.</text></svg>'
    (root / "figures/variant_density.svg").write_text(density, encoding="utf-8")
    unavailable = {
        "haplotype_network.svg": "Haplotype network awaiting curated focal alignment",
        "geographic_distribution.svg": "Geographic distribution awaiting cited coordinates",
        "temporal_distribution.svg": "Temporal distribution awaiting cited radiocarbon ages",
        "sequence_logo.svg": "Sequence logo awaiting curated homologous alignment",
        "protein_alignment.svg": "Protein alignment awaiting curated ATP8 coding sequence",
        "bootstrap_support.svg": "Bootstrap support awaiting a completed ML inference",
    }
    for filename, label in unavailable.items():
        content = f'<svg xmlns="http://www.w3.org/2000/svg" width="760" height="180"><rect width="100%" height="100%" fill="white" stroke="#b9b0a9"/><text x="25" y="70" font-size="20" font-family="Arial" fill="#4c4540">{label}</text><text x="25" y="110" font-size="13" font-family="Arial">This deliberate no-data panel prevents unsupported visual conclusions.</text></svg>'
        (root / "figures" / filename).write_text(content, encoding="utf-8")
    tree_path = root / "results/phylogeny/american_lion_ml.contree"
    if tree_path.exists():
        write_tree_svg(tree_path.read_text(encoding="utf-8").strip(), records, root / "figures/phylogenetic_tree.svg")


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


def write_reports(root: Path, summary: dict) -> None:
    """Emit Markdown and self-contained HTML reports with explicit limitations."""
    now = datetime.now(timezone.utc).isoformat()
    limitation = ("Published fragments may be short, non-overlapping, and unevenly sampled. Results are descriptive unless a method-specific adequacy check passes; no phenotype, temporal, or population-history claim is inferred automatically.")
    lines = ["# American lion mtDNA reanalysis report", "", f"Generated: `{now}`", "", "## Observed run summary", ""]
    lines += [f"- **{key.replace('_', ' ')}:** {value}" for key, value in summary.items()]
    lines += ["", "## Methods", "", "Sequences are retrieved from NCBI GenBank with accession-level provenance, QC flags are retained, and summary statistics use only comparable A/C/G/T positions. Optional MAFFT, IQ-TREE, and BEAST commands are recorded with their execution status.", "", "## Sources and software", "", "Accession-level source URLs and publication strings are in `results/references.csv`; installed software versions are in `results/software_versions.json`. NCBI E-utilities is the archive retrieval endpoint.", "", "## Limitations", "", limitation, "", "## Interpretation policy", "", "Observed sequence patterns are reported separately from hypotheses. Authentication confidence is an audit score based on archive metadata and sequence consistency; it is not a substitute for raw-read damage analysis."]
    markdown = "\n".join(lines) + "\n"
    (root / "reports/report.md").write_text(markdown, encoding="utf-8")
    body = "".join(f"<p>{escape(line)}</p>" if line and not line.startswith("#") and not line.startswith("-") else f"<p>• {escape(line[1:].strip())}</p>" if line.startswith("-") else f"<h2>{escape(line.lstrip('# ').strip())}</h2>" if line.startswith("##") else f"<h1>{escape(line.lstrip('# ').strip())}</h1>" if line.startswith("#") else "" for line in lines)
    (root / "reports/report.html").write_text(f"<!doctype html><meta charset='utf-8'><title>American lion mtDNA report</title><style>body{{max-width:900px;margin:3rem auto;font:16px system-ui;line-height:1.5}}</style>{body}", encoding="utf-8")
    write_simple_pdf(markdown, root / "reports/report.pdf")
