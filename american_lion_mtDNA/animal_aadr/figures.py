"""Dependency-free SVG figures for the analysis products.

Design rules, applied throughout:
- Three identity colours only (American lion, cave lion, other Panthera), validated
  for colour-vision-deficiency separation; every coloured mark also has a text label.
- Localities use an ordinal blue ramp ordered by latitude, so they never borrow a taxon colour.
- Text is always ink, never the series colour. Every data mark carries a <title> tooltip.
- Presentation attributes only (no <style> blocks), so inlined figures cannot restyle a host page.
"""
from __future__ import annotations

from collections import Counter
from html import escape
import json
import math
from pathlib import Path

FONT = "system-ui,-apple-system,'Segoe UI',Roboto,sans-serif"
SURFACE = "#ffffff"
INK = "#0b0b0b"
INK2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
LAND = "#ece9e1"
WATER = "#f6f8fa"
GROUP_COLOURS = {"american_lion": "#c2532b", "cave_lion": "#3d6fd1"}
OTHER_COLOUR = "#2b9a70"
GROUP_LABELS = {"american_lion": "American lion", "cave_lion": "Cave lion", "african_lion": "African lion",
                "asiatic_lion": "Asiatic lion", "leopard": "Leopard", "jaguar": "Jaguar", "tiger": "Tiger",
                "snow_leopard": "Snow leopard"}
LEGEND = [("American lion", GROUP_COLOURS["american_lion"]), ("Cave lion", GROUP_COLOURS["cave_lion"]),
          ("Other Panthera", OTHER_COLOUR)]
# Sequential blue ramp (light -> dark); ordinal use starts at step 250 for contrast.
BLUE_RAMP = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5",
             "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
ORDINAL_RAMP = ["#86b6ef", "#3987e5", "#1c5cab", "#0d366b"]


def group_colour(group: str) -> str:
    return GROUP_COLOURS.get(group, OTHER_COLOUR)


def group_label(group: str) -> str:
    return GROUP_LABELS.get(group, group.replace("_", " ").capitalize())


def _open(width: float, height: float, title: str, description: str, prefix: str) -> list[str]:
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" width="{width:.0f}" height="{height:.0f}" '
            f'role="img" aria-labelledby="{prefix}-t {prefix}-d" font-family="{FONT}">',
            f'<title id="{prefix}-t">{escape(title)}</title><desc id="{prefix}-d">{escape(description)}</desc>',
            f'<rect width="100%" height="100%" fill="{SURFACE}"/>',
            f'<text x="24" y="30" font-size="16" font-weight="700" fill="{INK}">{escape(title)}</text>']


def _wrap(text: str, max_chars: int) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        if current and len(current) + 1 + len(word) > max_chars:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return lines + ([current] if current else [])


def _subtitle(text: str, y: float = 50, max_chars: int = 140) -> str:
    return "".join(f'<text x="24" y="{y + index * 16}" font-size="12" fill="{INK2}">{escape(line)}</text>'
                   for index, line in enumerate(_wrap(text, max_chars)))


def _legend(items: list[tuple[str, str]], x: float, y: float) -> str:
    parts, cursor = [], x
    for label, colour in items:
        parts.append(f'<circle cx="{cursor + 5}" cy="{y - 4}" r="5" fill="{colour}"/>'
                     f'<text x="{cursor + 15}" y="{y}" font-size="12" fill="{INK2}">{escape(label)}</text>')
        cursor += 26 + 6.6 * len(label)
    return "".join(parts)


def _nice_step(span: float, target: int = 5) -> float:
    raw = span / max(1, target)
    magnitude = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for multiplier in (1, 2, 2.5, 5, 10):
        if raw <= multiplier * magnitude:
            return multiplier * magnitude
    return 10 * magnitude


def _mix(colour_a: str, colour_b: str, t: float) -> str:
    a = [int(colour_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(colour_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def _ramp(t: float, ramp: list[str] = BLUE_RAMP) -> str:
    t = min(1.0, max(0.0, t))
    position = t * (len(ramp) - 1)
    index = min(len(ramp) - 2, int(position))
    return _mix(ramp[index], ramp[index + 1], position - index)


def write_svg(parts: list[str], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(parts) + "</svg>\n", encoding="utf-8")


# --------------------------------------------------------------------------- trees


def parse_newick(text: str) -> dict:
    """Parse the Newick subset IQ-TREE writes: nested clades, labels, supports, branch lengths."""
    text = text.strip().rstrip(";")
    index = 0

    def node() -> dict:
        nonlocal index
        children = []
        if index < len(text) and text[index] == "(":
            index += 1
            while True:
                children.append(node())
                if text[index] == ",":
                    index += 1
                    continue
                index += 1  # closing parenthesis
                break
        start = index
        while index < len(text) and text[index] not in ":,()":
            index += 1
        label = text[start:index].strip().strip("'")
        length = 0.0
        if index < len(text) and text[index] == ":":
            index += 1
            start = index
            while index < len(text) and text[index] not in ",()":
                index += 1
            try:
                length = float(text[start:index])
            except ValueError:
                length = 0.0
        return {"children": children, "label": label, "length": length}

    return node()


def tree_leaves(tree: dict) -> list[str]:
    if not tree["children"]:
        return [tree["label"]]
    return [leaf for child in tree["children"] for leaf in tree_leaves(child)]


def ladderize(tree: dict) -> dict:
    """Order children so smaller clades are drawn first (deterministic, display-only)."""
    for child in tree["children"]:
        ladderize(child)
    tree["children"].sort(key=lambda child: (len(tree_leaves(child)), tree_leaves(child)[0]))
    return tree


def support_values(tree: dict) -> list[float]:
    values = []
    for child in tree["children"]:
        if child["children"]:
            try:
                values.append(float(child["label"].split("/")[-1]))
            except ValueError:
                pass
            values.extend(support_values(child))
    return values


def tree_svg(newick: str, records: dict, path: Path, mode: str = "phylogram", rooting_note: str = "") -> list[str]:
    """Draw an ML tree as a phylogram (branch lengths) or cladogram (topology + support).

    ``records`` maps accession -> metadata dict with taxon_group, specimen_id, locality.
    Returns the drawn leaf order so other figures can follow it.
    """
    tree = ladderize(parse_newick(newick))
    leaves: list[dict] = []

    def place(node: dict, distance: float = 0.0) -> int:
        node["distance"] = distance
        if not node["children"]:
            node["row"] = len(leaves)
            leaves.append(node)
            node["height"] = 0
            return 0
        heights = [place(child, distance + max(0.0, child["length"])) for child in node["children"]]
        node["row"] = sum(child["row"] for child in node["children"]) / len(node["children"])
        node["height"] = max(heights) + 1
        return node["height"]

    place(tree)
    row_height, top, left, plot_width, label_width = 24, 110, 28, 450, 460
    width = left + plot_width + label_width
    height = top + len(leaves) * row_height + 70
    max_distance = max(leaf["distance"] for leaf in leaves) or 1.0
    max_height = tree["height"] or 1

    def x_of(node: dict) -> float:
        if mode == "phylogram":
            return left + node["distance"] / max_distance * plot_width
        return left + (1 - node["height"] / max_height) * plot_width

    def y_of(node: dict) -> float:
        return top + node["row"] * row_height

    title = "Maximum-likelihood mitogenome tree" + (" (cladogram)" if mode == "cladogram" else "")
    subtitle = ("Branch lengths in substitutions per site; support values are on the cladogram. " if mode == "phylogram" else "Topology only; numbers are ultrafast-bootstrap support (%). ") + rooting_note
    parts = _open(width, height, title, subtitle, f"tree-{mode}")
    parts.append(_subtitle(subtitle, max_chars=int(width / 6.6)))
    parts.append(_legend(LEGEND, 24, 92))

    def draw(node: dict, parent_x: float | None = None) -> None:
        x, y = x_of(node), y_of(node)
        if parent_x is not None:
            parts.append(f'<line x1="{parent_x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y:.1f}" stroke="{INK2}" stroke-width="1.5"/>')
        if node["children"]:
            ys = [y_of(child) for child in node["children"]]
            parts.append(f'<line x1="{x:.1f}" y1="{min(ys):.1f}" x2="{x:.1f}" y2="{max(ys):.1f}" stroke="{INK2}" stroke-width="1.5"/>')
            label = node["label"].split("/")[-1]
            if mode == "cladogram" and label.replace(".", "", 1).isdigit() and node is not tree:
                value = float(label)
                weight = "700" if value >= 95 else "400"
                parts.append(f'<text x="{x - 4:.1f}" y="{y - 5:.1f}" font-size="10" text-anchor="end" font-weight="{weight}" fill="{INK2}">'
                             f'<title>Ultrafast bootstrap support {value:g}%</title>{value:g}</text>')
            for child in node["children"]:
                draw(child, x)
        else:
            meta = records.get(node["label"], {})
            group = meta.get("taxon_group", "")
            colour = group_colour(group)
            full_detail = " · ".join(item for item in (meta.get("specimen_id", ""), _short_locality(meta.get("locality", ""))) if item)
            detail = full_detail if len(full_detail) <= 42 else full_detail[:41].rstrip() + "…"
            tip_x = x if mode == "phylogram" else left + plot_width
            if mode == "phylogram":
                parts.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{left + plot_width + 4:.1f}" y2="{y:.1f}" stroke="{GRID}" stroke-width="1" stroke-dasharray="2 3"/>')
            parts.append(f'<circle cx="{tip_x:.1f}" cy="{y:.1f}" r="4.5" fill="{colour}" stroke="{SURFACE}" stroke-width="2">'
                         f'<title>{escape(node["label"])} — {escape(group_label(group))}{(" — " + escape(full_detail)) if full_detail else ""}</title></circle>')
            parts.append(f'<text x="{left + plot_width + 12:.1f}" y="{y + 4:.1f}" font-size="12" fill="{INK}">'
                         f'<tspan font-weight="600">{escape(group_label(group))}</tspan> <tspan fill="{INK2}">{escape(node["label"])}</tspan>'
                         f'<tspan fill="{MUTED}">{("  " + escape(detail)) if detail else ""}</tspan></text>')

    draw(tree)
    if mode == "phylogram":
        step = _nice_step(max_distance, 4)
        bar = step / max_distance * plot_width
        y = height - 34
        parts.append(f'<line x1="{left}" y1="{y}" x2="{left + bar:.1f}" y2="{y}" stroke="{INK}" stroke-width="2"/>'
                     f'<text x="{left}" y="{y + 18}" font-size="11" fill="{INK2}">{step:g} substitutions/site</text>')
    write_svg(parts, path)
    return [leaf["label"] for leaf in leaves]


def _short_locality(value: str) -> str:
    return value.split(":", 1)[-1].strip() if value else ""


def bootstrap_svg(newick: str, path: Path) -> None:
    """Strip plot of ultrafast-bootstrap support across internal nodes."""
    values = sorted(support_values(parse_newick(newick)))
    width, height, left, right = 760, 190, 40, 40
    parts = _open(width, height, "Ultrafast-bootstrap support across internal nodes",
                  "Each dot is one internal branch of the ML consensus tree.", "boot")
    strong = sum(value >= 95 for value in values)
    parts.append(_subtitle(f"{strong} of {len(values)} internal branches reach the conventional ≥95% UFBoot threshold."))
    y, span = 120, width - left - right
    for tick in range(0, 101, 20):
        x = left + tick / 100 * span
        parts.append(f'<line x1="{x:.1f}" y1="78" x2="{x:.1f}" y2="{y + 12}" stroke="{GRID}"/>'
                     f'<text x="{x:.1f}" y="{y + 30}" font-size="11" text-anchor="middle" fill="{MUTED}">{tick}%</text>')
    threshold = left + 0.95 * span
    parts.append(f'<line x1="{threshold:.1f}" y1="74" x2="{threshold:.1f}" y2="{y + 12}" stroke="{INK2}" stroke-dasharray="3 3"/>'
                 f'<text x="{threshold - 4:.1f}" y="72" font-size="11" text-anchor="end" fill="{INK2}">95% threshold</text>')
    stack: Counter = Counter()
    for value in values:
        stack[round(value)] += 1
        x = left + value / 100 * span
        yy = y - (stack[round(value)] - 1) * 11
        parts.append(f'<circle cx="{x:.1f}" cy="{yy:.1f}" r="4.5" fill="{INK2}" stroke="{SURFACE}" stroke-width="2"><title>{value:g}% support</title></circle>')
    write_svg(parts, path)


# --------------------------------------------------------------------------- distances


def distance_heatmap_svg(distance_rows: list[dict], order: list[str], records: dict, path: Path) -> None:
    """Pairwise p-distance matrix on a log colour scale, ordered like the tree."""
    lookup = {}
    for row in distance_rows:
        lookup[(row["accession_a"], row["accession_b"])] = row
        lookup[(row["accession_b"], row["accession_a"])] = row
    values = [float(row["p_distance"]) for row in distance_rows if row.get("p_distance") not in ("", None) and float(row["p_distance"]) > 0]
    if not values or not order:
        return
    low, high = math.log10(min(values)), math.log10(max(values))
    cell, left, top = 24, 250, 140
    n = len(order)
    width, height = left + n * cell + 40, top + n * cell + 90
    parts = _open(width, height, "Pairwise mitogenome distances",
                  "Uncorrected p-distance between every pair of mitogenomes; darker is more divergent, log colour scale.", "heat")
    parts.append(_subtitle("Uncorrected p-distance at shared A/C/G/T sites. Log colour scale: darker = more divergent. Rows follow the ML tree."))
    for i, accession in enumerate(order):
        meta = records.get(accession, {})
        group = meta.get("taxon_group", "")
        y = top + i * cell
        parts.append(f'<circle cx="{left - 12}" cy="{y + cell / 2:.1f}" r="4" fill="{group_colour(group)}"/>'
                     f'<text x="{left - 22}" y="{y + cell / 2 + 4:.1f}" font-size="11" text-anchor="end" fill="{INK}">{escape(group_label(group))} '
                     f'<tspan fill="{INK2}">{escape(accession)}</tspan></text>')
        x = left + i * cell + cell / 2
        parts.append(f'<text transform="translate({x:.1f},{top - 8}) rotate(-55)" font-size="10" fill="{INK2}">{escape(accession)}</text>')
        for j, other in enumerate(order):
            cx = left + j * cell
            if i == j:
                parts.append(f'<rect x="{cx + 1}" y="{y + 1}" width="{cell - 2}" height="{cell - 2}" rx="2" fill="{GRID}"/>')
                continue
            row = lookup.get((accession, other))
            if not row or row.get("p_distance") in ("", None):
                continue
            p = float(row["p_distance"])
            t = (math.log10(p) - low) / (high - low) if p > 0 and high > low else 0
            fill = _ramp(t) if p > 0 else SURFACE
            stroke = "" if p > 0 else f' stroke="{BLUE_RAMP[3]}" stroke-width="1.5"'
            flag = "" if str(row.get("passes_minimum_overlap", "True")) == "True" else " (below minimum overlap)"
            parts.append(f'<rect x="{cx + 1.5 if p == 0 else cx + 1}" y="{y + 1.5 if p == 0 else y + 1}" width="{cell - 3 if p == 0 else cell - 2}" '
                         f'height="{cell - 3 if p == 0 else cell - 2}" rx="2" fill="{fill}"{stroke}>'
                         f'<title>{escape(accession)} vs {escape(other)}: p = {p:.5f} ({p * 100:.2f}%), '
                         f'{int(row["comparable_sites"]):,} comparable sites, {int(row["differences"]):,} differences{flag}</title></rect>')
    legend_y, legend_x, legend_w = height - 52, left, min(300, n * cell)
    for k in range(60):
        parts.append(f'<rect x="{legend_x + k * legend_w / 60:.1f}" y="{legend_y}" width="{legend_w / 60 + .5:.1f}" height="10" fill="{_ramp(k / 59)}"/>')
    for exponent in range(math.floor(low), math.ceil(high) + 1):
        if low <= exponent <= high:
            x = legend_x + (exponent - low) / (high - low) * legend_w
            label = f"{10 ** exponent * 100:g}%"
            parts.append(f'<line x1="{x:.1f}" y1="{legend_y + 10}" x2="{x:.1f}" y2="{legend_y + 15}" stroke="{AXIS}"/>'
                         f'<text x="{x:.1f}" y="{legend_y + 28}" font-size="11" text-anchor="middle" fill="{MUTED}">{label}</text>')
    parts.append(f'<rect x="{legend_x + legend_w + 12}" y="{legend_y + 22}" width="12" height="12" rx="2" fill="{SURFACE}" stroke="{BLUE_RAMP[3]}" stroke-width="1.5"/>'
                 f'<text x="{legend_x + legend_w + 30}" y="{legend_y + 32}" font-size="11" fill="{INK2}">identical at all shared sites (p = 0)</text>')
    parts.append(f'<text x="{legend_x + legend_w + 12}" y="{legend_y + 9}" font-size="11" fill="{INK2}">p-distance '
                 f'({min(values) * 100:.2f}% – {max(values) * 100:.1f}%)</text>')
    write_svg(parts, path)


# --------------------------------------------------------------------------- locality colours


def locality_colours(localities_with_latitude: dict[str, float]) -> dict[str, str]:
    """Assign an ordinal blue step per locality, south (light) to north (dark)."""
    ordered = sorted(localities_with_latitude, key=lambda name: localities_with_latitude[name])
    if len(ordered) <= len(ORDINAL_RAMP):
        steps = ORDINAL_RAMP[:len(ordered)] if len(ordered) > 1 else [ORDINAL_RAMP[1]]
        return dict(zip(ordered, steps))
    return {name: _ramp(.25 + .75 * index / (len(ordered) - 1)) for index, name in enumerate(ordered)}


# --------------------------------------------------------------------------- network


def network_svg(network: dict, path: Path) -> None:
    """Minimum spanning network drawn with an equal-angle layout; link labels count differences."""
    nodes = {node["id"]: node for node in network["nodes"]}
    if not nodes:
        return
    adjacency: dict[str, list[tuple[str, int]]] = {key: [] for key in nodes}
    for edge in network["edges"]:
        adjacency[edge["a"]].append((edge["b"], edge["differences"]))
        adjacency[edge["b"]].append((edge["a"], edge["differences"]))
    root = max(nodes, key=lambda key: (len(adjacency[key]), nodes[key]["frequency"], key))

    def subtree_size(node: str, parent: str | None) -> int:
        return 1 + sum(subtree_size(child, node) for child, _ in adjacency[node] if child != parent)

    positions = {root: (0.0, 0.0)}

    def edge_length(differences: int) -> float:
        return 26 + 11 * math.sqrt(max(differences, 0))

    def layout(node: str, parent: str | None, start: float, end: float) -> None:
        children = [(child, weight) for child, weight in adjacency[node] if child != parent]
        total = sum(subtree_size(child, node) for child, _ in children) or 1
        cursor = start
        for child, weight in sorted(children):
            share = (end - start) * subtree_size(child, node) / total
            angle = cursor + share / 2
            x, y = positions[node]
            length = edge_length(weight)
            positions[child] = (x + length * math.cos(angle), y + length * math.sin(angle))
            layout(child, node, cursor, cursor + share)
            cursor += share

    layout(root, None, 0, 2 * math.pi)
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    plot_w, left, top = 640, 170, 110
    # Scale to the available width but never shrink links below their layout length; the figure grows taller instead.
    scale = min(plot_w / ((max(xs) - min(xs)) or 1), 1.6)
    scale = max(scale, 1.0)
    plot_h = (max(ys) - min(ys)) * scale + 40
    centre_x = left + plot_w / 2 - (max(xs) + min(xs)) / 2 * scale
    centre_y = top + plot_h / 2 - (max(ys) + min(ys)) / 2 * scale
    screen = {key: (centre_x + x * scale, centre_y + y * scale) for key, (x, y) in positions.items()}

    latitudes: dict[str, float] = {}
    for node in network["nodes"]:
        for locality, latitude in zip(node["localities"], node["latitudes"]):
            try:
                latitudes.setdefault(locality, float(latitude))
            except (TypeError, ValueError):
                latitudes.setdefault(locality, 0.0)
    colours = locality_colours(latitudes)
    width, height = 1000, top + plot_h + 80
    parts = _open(width, height, "American-lion mitochondrial haplotype network",
                  "Minimum spanning network of complete-deletion haplotypes.", "net")
    parts.append(_subtitle(f"Minimum spanning network over {network['complete_deletion_sites']:,} sites covered by every American-lion mitogenome. "
                           "Numbers on links = nucleotide differences."))
    for edge in network.get("equal_weight_alternative_links", []):
        (x1, y1), (x2, y2) = screen[edge["a"]], screen[edge["b"]]
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{AXIS}" stroke-width="1.5" stroke-dasharray="4 4">'
                     f'<title>Equal-length alternative link {edge["a"]}–{edge["b"]}: {edge["differences"]} differences</title></line>')
    for edge in network["edges"]:
        (x1, y1), (x2, y2) = screen[edge["a"]], screen[edge["b"]]
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{INK2}" stroke-width="2">'
                     f'<title>{edge["a"]}–{edge["b"]}: {edge["differences"]} differences</title></line>')
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        parts.append(f'<text x="{mx:.1f}" y="{my + 4:.1f}" font-size="11" text-anchor="middle" fill="{INK2}" stroke="{SURFACE}" '
                     f'stroke-width="4" paint-order="stroke">{edge["differences"]}</text>')
    for key, node in nodes.items():
        x, y = screen[key]
        radius = 7 + 5 * math.sqrt(node["frequency"] - 1 + 1e-9) if node["frequency"] > 1 else 8
        tip = f'{key}: {", ".join(node["accessions"])} — {", ".join(f"{k} (n={v})" for k, v in node["localities"].items())}'
        total = sum(node["localities"].values())
        if len(node["localities"]) == 1:
            colour = colours.get(next(iter(node["localities"])), MUTED)
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{colour}" stroke="{SURFACE}" stroke-width="2"><title>{escape(tip)}</title></circle>')
        else:
            angle = -math.pi / 2
            parts.append("<g>")
            for locality, count in node["localities"].items():
                sweep = 2 * math.pi * count / total
                x1, y1 = x + radius * math.cos(angle), y + radius * math.sin(angle)
                x2, y2 = x + radius * math.cos(angle + sweep), y + radius * math.sin(angle + sweep)
                large = 1 if sweep > math.pi else 0
                parts.append(f'<path d="M{x:.1f},{y:.1f} L{x1:.1f},{y1:.1f} A{radius:.1f},{radius:.1f} 0 {large} 1 {x2:.1f},{y2:.1f} Z" '
                             f'fill="{colours.get(locality, MUTED)}" stroke="{SURFACE}" stroke-width="2"><title>{escape(tip)}</title></path>')
                angle += sweep
            parts.append("</g>")
        tally = Counter(specimen or accession for specimen, accession in zip(node["specimens"], node["accessions"]))
        label = ", ".join(f"{name} ×{count}" if count > 1 else name for name, count in sorted(tally.items()))
        # Put the label in the widest angular gap between this node's links, so it never sits on a link.
        angles = sorted(math.atan2(screen[other][1] - y, screen[other][0] - x) for other, _ in adjacency[key])
        if angles:
            gaps = [((angles[(i + 1) % len(angles)] - angles[i]) % (2 * math.pi) or 2 * math.pi, angles[i]) for i in range(len(angles))]
            gap, start = max(gaps)
            direction = start + gap / 2
        else:
            direction = 0.0
        dx, dy = math.cos(direction), math.sin(direction)
        anchor = "start" if dx > 0.35 else "end" if dx < -0.35 else "middle"
        lx = x + dx * (radius + 8)
        ly = y + dy * (radius + 8) + (4 if abs(dy) < .5 else (14 if dy > 0 else -6))
        parts.append(f'<text x="{lx:.1f}" y="{ly - 5:.1f}" font-size="11" text-anchor="{anchor}" fill="{INK}" stroke="{SURFACE}" '
                     f'stroke-width="4" paint-order="stroke">{escape(label)}</text>'
                     f'<text x="{lx:.1f}" y="{ly + 8:.1f}" font-size="10" text-anchor="{anchor}" fill="{MUTED}" stroke="{SURFACE}" '
                     f'stroke-width="4" paint-order="stroke">{escape(key)}</text>')
    legend_y = height - 34
    cursor = 24
    counts = Counter()
    for node in network["nodes"]:
        counts.update(node["localities"])
    for locality in sorted(colours, key=lambda name: latitudes[name]):
        label = f"{_short_locality(locality)} (n={counts[locality]})"
        parts.append(f'<circle cx="{cursor + 6}" cy="{legend_y - 4}" r="6" fill="{colours[locality]}"/>'
                     f'<text x="{cursor + 17}" y="{legend_y}" font-size="12" fill="{INK2}">{escape(label)}</text>')
        cursor += 34 + 6.4 * len(label)
    parts.append(f'<text x="24" y="{legend_y + 22}" font-size="11" fill="{MUTED}">Colour = locality, light to dark from south to north. '
                 'Dashed = equal-length alternative links. A spanning network is one parsimonious summary, not a genealogy.</text>')
    write_svg(parts, path)


# --------------------------------------------------------------------------- sliding window


def sliding_window_svg(rows: list[dict], track: list[dict], path: Path, focal_key: str, dxy_key: str,
                       focal_label: str = "American lion", comparison_label: str = "cave lion") -> None:
    """Two small multiples on one reference axis, with the mitochondrial gene map underneath."""
    if not rows:
        return
    width, left, right = 980, 70, 30
    panel_h, gap, top = 150, 46, 92
    track_top = top + 2 * panel_h + gap + 34
    height = track_top + 92
    span = width - left - right
    length = max(row["reference_end"] for row in rows)
    parts = _open(width, height, "Mitochondrial variation along the genome",
                  "Sliding-window nucleotide diversity within American lions and divergence from cave lions.", "win")
    window = rows[0]["alignment_end"] - rows[0]["alignment_start"] + 1
    step = rows[1]["alignment_start"] - rows[0]["alignment_start"] if len(rows) > 1 else window
    parts.append(_subtitle(f"{window}-column windows every {step} columns, plotted at reference coordinates of {rows[0]['reference_accession']}."))

    def x_of(position: float) -> float:
        return left + position / length * span

    panels = [(focal_key, f"Within {focal_label}s: mean pairwise p-distance (π)", GROUP_COLOURS["american_lion"]),
              (dxy_key, f"{focal_label} vs {comparison_label}: mean between-group p-distance (dxy)", GROUP_COLOURS["cave_lion"])]
    for index, (key, label, colour) in enumerate(panels):
        y0 = top + index * (panel_h + gap)
        values = [(row, float(row[key])) for row in rows if row.get(key) not in ("", None)]
        if not values:
            continue
        maximum = max(value for _, value in values) or 1
        tick = _nice_step(maximum, 3)
        ymax = math.ceil(maximum / tick) * tick
        parts.append(f'<text x="{left}" y="{y0 - 10}" font-size="13" font-weight="600" fill="{INK}">{escape(label)}</text>')
        for k in range(int(round(ymax / tick)) + 1):
            value = k * tick
            y = y0 + panel_h - value / ymax * panel_h
            parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="{GRID if k else AXIS}"/>'
                         f'<text x="{left - 8}" y="{y + 4:.1f}" font-size="11" text-anchor="end" fill="{MUTED}">{value * 100:g}%</text>')
        points = " ".join(f"{x_of((row['reference_start'] + row['reference_end']) / 2):.1f},{y0 + panel_h - value / ymax * panel_h:.1f}" for row, value in values)
        parts.append(f'<polyline points="{points}" fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round"/>')
        peak_row, peak = max(values, key=lambda item: item[1])
        px = x_of((peak_row["reference_start"] + peak_row["reference_end"]) / 2)
        py = y0 + panel_h - peak / ymax * panel_h
        region = _region_at(track, (peak_row["reference_start"] + peak_row["reference_end"]) / 2)
        parts.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{colour}" stroke="{SURFACE}" stroke-width="2"/>'
                     f'<text x="{px + (8 if px < width - 220 else -8):.1f}" y="{py + 4:.1f}" font-size="11" text-anchor="{"start" if px < width - 220 else "end"}" '
                     f'fill="{INK}" stroke="{SURFACE}" stroke-width="4" paint-order="stroke">peak {peak * 100:.2f}%{(" · " + region) if region else ""}</text>')
        for row, value in values:
            x1, x2 = x_of(row["reference_start"]), x_of(row["reference_end"])
            parts.append(f'<rect x="{x1:.1f}" y="{y0}" width="{max(1.0, x2 - x1):.1f}" height="{panel_h}" fill="{SURFACE}" fill-opacity="0">'
                         f'<title>{row["reference_start"]:,}–{row["reference_end"]:,}: {value * 100:.3f}%'
                         f'{(" · " + _region_at(track, (row["reference_start"] + row["reference_end"]) / 2)) if track else ""}</title></rect>')
    axis_y = top + 2 * panel_h + gap + 8
    tick = _nice_step(length, 8)
    position = 0
    while position <= length:
        x = x_of(position)
        parts.append(f'<line x1="{x:.1f}" y1="{axis_y - 4}" x2="{x:.1f}" y2="{axis_y + 2}" stroke="{AXIS}"/>'
                     f'<text x="{x:.1f}" y="{axis_y + 16}" font-size="11" text-anchor="middle" fill="{MUTED}">{position:,.0f}</text>')
        position += tick
    parts.append(f'<text x="{width - right}" y="{axis_y + 16}" font-size="11" text-anchor="end" fill="{MUTED}">bp</text>')
    fills = {"CDS": "#b5b2a8", "rRNA": "#d6d3ca", "D-loop": "#86b6ef", "tRNA": "#52514e"}
    for item in track:
        x1, x2 = x_of(item["start"]), x_of(item["end"])
        height_t = 8 if item["key"] == "tRNA" else 22
        y = track_top + (7 if item["key"] == "tRNA" else 0)
        parts.append(f'<rect x="{x1:.1f}" y="{y}" width="{max(1.0, x2 - x1 - 1):.1f}" height="{height_t}" rx="2" fill="{fills.get(item["key"], GRID)}">'
                     f'<title>{escape(item["key"])} {escape(item["name"])} ({item["start"]:,}–{item["end"]:,}, {item["strand"]} strand)</title></rect>')
        if item["key"] not in ("tRNA", "D-loop") and x2 - x1 > 6.5 * len(_display_name(item["name"])) + 6:
            colour = INK if item["key"] != "D-loop" else INK
            parts.append(f'<text x="{(x1 + x2) / 2:.1f}" y="{y + 15}" font-size="10" text-anchor="middle" fill="{colour}">{escape(_display_name(item["name"]))}</text>')
    legend = [("protein-coding", fills["CDS"]), ("rRNA", fills["rRNA"]), ("control region", fills["D-loop"]), ("tRNA", fills["tRNA"])]
    cursor = left
    for label, fill in legend:
        parts.append(f'<rect x="{cursor}" y="{track_top + 36}" width="12" height="12" rx="2" fill="{fill}"/>'
                     f'<text x="{cursor + 17}" y="{track_top + 46}" font-size="11" fill="{INK2}">{label}</text>')
        cursor += 34 + 6.4 * len(label)
    parts.append(f'<text x="{left}" y="{track_top + 70}" font-size="11" fill="{MUTED}">Windows count only sites where both sequences of a pair have A/C/G/T. '
                 'Pairs with under half a window of shared sites are dropped from that window.</text>')
    write_svg(parts, path)


def _display_name(name: str) -> str:
    return {"12S ribosomal RNA": "12S", "16S ribosomal RNA": "16S", "s-rRNA": "12S", "l-rRNA": "16S", "D-loop": "control region"}.get(name, name)


def _region_at(track: list[dict], position: float) -> str:
    hits = [item for item in track if item["start"] <= position <= item["end"] and item["key"] != "tRNA"]
    if not hits:
        hits = [item for item in track if item["start"] <= position <= item["end"]]
    return _display_name(hits[0]["name"]) if hits else ""


# --------------------------------------------------------------------------- map


def _laea(lon: float, lat: float, lon0: float = -118.0, lat0: float = 54.0) -> tuple[float, float]:
    """Lambert azimuthal equal-area projection on a unit sphere."""
    l, p, l0, p0 = map(math.radians, (lon, lat, lon0, lat0))
    k = math.sqrt(2 / (1 + math.sin(p0) * math.sin(p) + math.cos(p0) * math.cos(p) * math.cos(l - l0)))
    return k * math.cos(p) * math.sin(l - l0), -k * (math.cos(p0) * math.sin(p) - math.sin(p0) * math.cos(p) * math.cos(l - l0))


def map_svg(coordinates: list[dict], basemap_path: Path, path: Path) -> None:
    """Locations of georeferenced American-lion mitogenomes on a modern coastline."""
    if not coordinates:
        return
    basemap = json.loads(basemap_path.read_text(encoding="utf-8")) if basemap_path.exists() else {"rings": []}
    width, height, left, top = 760, 640, 24, 70
    plot_w, plot_h = width - 48, height - top - 80
    extent = [_laea(lon, lat) for lon in (-168, -140, -118, -96, -70) for lat in (28, 72)]
    xs, ys = [p[0] for p in extent], [p[1] for p in extent]
    scale = min(plot_w / (max(xs) - min(xs)), plot_h / (max(ys) - min(ys)))
    ox = left + plot_w / 2 - (max(xs) + min(xs)) / 2 * scale
    oy = top + plot_h / 2 - (max(ys) + min(ys)) / 2 * scale

    def project(lon: float, lat: float) -> tuple[float, float]:
        x, y = _laea(lon, lat)
        return ox + x * scale, oy + y * scale

    parts = _open(width, height, "Where the lion mitogenomes come from",
                  "GenBank lat_lon coordinates for American-lion and cave-lion mitogenomes, on a modern coastline.", "map")
    grouped: dict[tuple[str, str, str], list[dict]] = {}
    outside = Counter()
    for row in coordinates:
        lon, lat = float(row["longitude"]), float(row["latitude"])
        if not (-172 <= lon <= -50 and 12 <= lat <= 80):
            outside[row.get("taxon_group", "")] += 1
            continue
        grouped.setdefault((row["latitude"], row["longitude"], row.get("taxon_group", "")), []).append(row)
    counts = Counter(row.get("taxon_group", "") for rows in grouped.values() for row in rows)
    summary = " · ".join(f"{group_label(group)}: {count} mitogenomes" for group, count in sorted(counts.items(), key=lambda item: item[0] != "american_lion"))
    parts.append(_subtitle(f"GenBank lat_lon per mitogenome · {summary}"))
    parts.append(f'<clipPath id="map-clip"><rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" rx="6"/></clipPath>')
    parts.append(f'<rect x="{left}" y="{top}" width="{plot_w}" height="{plot_h}" rx="6" fill="{WATER}"/>')
    parts.append('<g clip-path="url(#map-clip)">')
    for lat in range(20, 81, 10):
        points = " ".join("{:.1f},{:.1f}".format(*project(lon, lat)) for lon in range(-180, -39, 4))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{GRID}" stroke-width="1"/>')
    for lon in range(-180, -39, 20):
        points = " ".join("{:.1f},{:.1f}".format(*project(lon, lat)) for lat in range(10, 85, 3))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{GRID}" stroke-width="1"/>')
    for ring in basemap["rings"]:
        d = "M" + "L".join("{:.1f},{:.1f}".format(*project(lon, lat)) for lon, lat in ring) + "Z"
        parts.append(f'<path d="{d}" fill="{LAND}" stroke="{AXIS}" stroke-width=".6"/>')
    parts.append("</g>")
    placed: list[tuple[float, float]] = []
    for key, rows in sorted(grouped.items(), key=lambda item: (item[0][2] == "american_lion", -len(item[1]))):
        lat, lon, group = float(key[0]), float(key[1]), key[2]
        x, y = project(lon, lat)
        radius = 4 + 3.2 * math.sqrt(len(rows))
        name = rows[0].get("locality") or f"{lat:.2f}, {lon:.2f}"
        vouchers = ", ".join(row.get("specimen_id") or row["accession"] for row in rows)
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}" fill="{group_colour(group)}" fill-opacity=".9" stroke="{SURFACE}" stroke-width="2">'
                     f'<title>{escape(group_label(group))} — {escape(name)} ({lat:.2f}, {lon:.2f}): {len(rows)} mitogenome(s) — {escape(vouchers)}</title></circle>')
        if len(rows) >= 2 or group == "american_lion":
            ly = y + 4
            while any(abs(ly - py) < 13 and abs(x - px) < 160 for px, py in placed):
                ly += 13
            placed.append((x, ly))
            parts.append(f'<text x="{x + radius + 5:.1f}" y="{ly:.1f}" font-size="11" fill="{INK}" stroke="{SURFACE}" stroke-width="4" paint-order="stroke">'
                         f'{escape(_short_locality(name))} <tspan fill="{INK2}">n={len(rows)}</tspan></text>')
    parts.append(_legend([(group_label(group), group_colour(group)) for group in sorted(counts, key=lambda g: g != "american_lion")], left + 10, top + plot_h - 12))
    if outside:
        parts.append(f'<text x="{left + plot_w - 10}" y="{top + plot_h - 12}" font-size="11" text-anchor="end" fill="{INK2}">Outside this map: '
                     + escape(", ".join(f"{count} {group_label(group).lower()} mitogenome{'s' if count != 1 else ''}" for group, count in outside.items())) + "</text>")
    parts.append(f'<text x="24" y="{height - 55}" font-size="11" fill="{MUTED}">Point area ∝ mitogenomes per locality. Labels mark American-lion sites and cave-lion sites with n ≥ 2.</text>')
    parts.append(f'<text x="24" y="{height - 40}" font-size="11" fill="{MUTED}">Modern coastline: Natural Earth 1:50m (public domain), Lambert azimuthal equal-area. '
                 'Late-Pleistocene ice sheets and the exposed</text>'
                 f'<text x="24" y="{height - 25}" font-size="11" fill="{MUTED}">Bering land bridge are not drawn. Fossil ranges are far wider than these genetic samples.</text>')
    write_svg(parts, path)


# --------------------------------------------------------------------------- proteins


def protein_alignment_svg(rows: list[dict], path: Path, gene: str = "ATP8") -> None:
    """Residue grid: the reference protein in full, other rows as dots except where they differ."""
    if not rows:
        return
    reference = next(row for row in rows if row["accession"] == rows[0]["reference_accession"])
    ref = reference["aligned_protein"]
    order = sorted(rows, key=lambda row: (row["accession"] != reference["accession"], row["taxon_group"] != "american_lion",
                                          row["taxon_group"], row["accession"]))
    cell_w, cell_h, left, top = 12, 18, 260, 96
    width = left + len(ref) * cell_w + 30
    height = top + len(order) * cell_h + 60
    variable = sum(len({row["aligned_protein"][i] for row in rows} - {"-", "X"}) > 1 for i in range(len(ref)))
    parts = _open(width, height, f"{gene} protein translations",
                  f"{gene} translated with the vertebrate mitochondrial code; dots match the reference row.", "prot")
    parts.append(_subtitle(f"Vertebrate mitochondrial code (NCBI table 2). Dot = same residue as the top row; letter = substitution; dash = not sequenced. "
                           f"{variable} of {len(ref)} positions vary."))
    for position in range(0, len(ref), 10):
        x = left + position * cell_w + cell_w / 2
        parts.append(f'<text x="{x:.1f}" y="{top - 8}" font-size="10" text-anchor="middle" fill="{MUTED}">{position + 1}</text>')
    for r, row in enumerate(order):
        y = top + r * cell_h
        group = row["taxon_group"]
        parts.append(f'<circle cx="{left - 12}" cy="{y + cell_h / 2:.1f}" r="4" fill="{group_colour(group)}"/>'
                     f'<text x="{left - 22}" y="{y + 13:.1f}" font-size="11" text-anchor="end" fill="{INK}">{escape(group_label(group))} '
                     f'<tspan fill="{INK2}">{escape(row["accession"])}</tspan></text>')
        for i, residue in enumerate(row["aligned_protein"]):
            x = left + i * cell_w
            is_reference = row is reference
            differs = not is_reference and residue not in "-X" and residue != ref[i]
            if differs:
                parts.append(f'<rect x="{x:.1f}" y="{y + 1}" width="{cell_w - 1}" height="{cell_h - 2}" rx="2" fill="#f1d7cc">'
                             f'<title>{escape(row["accession"])}: {ref[i]}{i + 1}{residue}</title></rect>')
            shown = residue if is_reference or differs or residue in "-X" else "·"
            weight = "700" if differs else "400"
            colour = INK if is_reference or differs else (MUTED if residue != "-" else AXIS)
            parts.append(f'<text x="{x + cell_w / 2 - .5:.1f}" y="{y + 13:.1f}" font-size="11" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" '
                         f'text-anchor="middle" font-weight="{weight}" fill="{colour}">{escape(shown)}</text>')
    parts.append(f'<text x="24" y="{height - 20}" font-size="11" fill="{MUTED}">Translations reproduce GenBank /translation qualifiers (see cds_translation_check.csv). '
                 'No functional or phenotypic effect is inferred.</text>')
    write_svg(parts, path)


# --------------------------------------------------------------------------- completeness


def completeness_svg(records: list, path: Path) -> None:
    """Per-record share of aligned columns that are A/C/G/T, ambiguous, or gap."""
    if not records:
        return
    width = 940
    left, top, bar_w, row_h = 250, 96, 450, 22
    height = top + len(records) * row_h + 50
    parts = _open(width, height, "Sequence completeness in the whole-mitogenome alignment",
                  "Share of alignment columns per record that are called bases, ambiguous bases, or gaps.", "comp")
    parts.append(_subtitle("Share of aligned columns per record. Ambiguity codes and gaps are excluded from every distance calculation."))
    segments = [("called A/C/G/T", "#52514e"), ("ambiguous (N, IUPAC)", "#b5b2a8"), ("gap", GRID)]
    cursor = 24
    for label, fill in segments:
        parts.append(f'<rect x="{cursor}" y="64" width="12" height="12" rx="2" fill="{fill}"/><text x="{cursor + 17}" y="74" font-size="12" fill="{INK2}">{label}</text>')
        cursor += 36 + 6.6 * len(label)
    order = sorted(records, key=lambda record: (record.taxon_group != "american_lion", record.taxon_group, record.accession))
    for index, record in enumerate(order):
        y = top + index * row_h
        sequence = record.sequence
        total = len(sequence) or 1
        called = sum(base in "ACGT" for base in sequence)
        gaps = sequence.count("-")
        ambiguous = total - called - gaps
        parts.append(f'<circle cx="{left - 12}" cy="{y + 8}" r="4" fill="{group_colour(record.taxon_group)}"/>'
                     f'<text x="{left - 22}" y="{y + 12}" font-size="11" text-anchor="end" fill="{INK}">{escape(group_label(record.taxon_group))} '
                     f'<tspan fill="{INK2}">{escape(record.accession)}</tspan></text>')
        x = left
        for (label, fill), count in zip(segments, (called, ambiguous, gaps)):
            w = count / total * bar_w
            if w <= 0:
                continue
            parts.append(f'<rect x="{x:.1f}" y="{y + 2}" width="{max(.5, w - 2):.1f}" height="13" rx="2" fill="{fill}">'
                         f'<title>{escape(record.accession)}: {count:,} {label} ({count / total * 100:.2f}%)</title></rect>')
            x += w
        parts.append(f'<text x="{left + bar_w + 10}" y="{y + 12}" font-size="11" fill="{INK2}">{called / total * 100:.1f}% called'
                     f'{f" · {ambiguous:,} ambiguous" if ambiguous else ""}</text>')
    write_svg(parts, path)


def clade_support(newick: str, members: set[str]) -> dict:
    """Report whether ``members`` form a clade, and its support, in an (outgroup-rooted) tree.

    Because the inference is unrooted, a group whose complement is a clade is also
    treated as a clade (it is a split of the unrooted tree).
    """
    tree = parse_newick(newick)
    everyone = set(tree_leaves(tree))
    members = set(members) & everyone
    if len(members) < 2:
        return {"monophyletic": None, "support": "", "size": len(members)}
    best = None

    def visit(node: dict) -> set[str]:
        nonlocal best
        if not node["children"]:
            return {node["label"]}
        leaves = set().union(*(visit(child) for child in node["children"]))
        if node is not tree and (leaves == members or everyone - leaves == members):
            label = node["label"].split("/")[-1]
            best = label if label.replace(".", "", 1).isdigit() else "unlabelled"
        return leaves

    visit(tree)
    return {"monophyletic": best is not None, "support": best or "", "size": len(members)}


def to_newick(tree: dict) -> str:
    """Serialise a parsed tree back to Newick (labels, supports, branch lengths)."""
    def text(node: dict) -> str:
        inner = "(" + ",".join(text(child) for child in node["children"]) + ")" if node["children"] else ""
        length = f":{node['length']:.10g}" if node.get("length") else ""
        return f"{inner}{node['label']}{length}"
    return text(tree) + ";"


def reroot(newick: str, outgroup: set[str]) -> str | None:
    """Return the tree rooted on the branch that separates ``outgroup``, or None if no branch does.

    Support values belong to branches, so they travel with their branch when the
    root moves; the root branch is split in half and its support shown once.
    """
    tree = parse_newick(newick)
    labels: list[str] = []
    edges: dict[int, list[tuple[int, float, str]]] = {}

    def walk(node: dict, parent: int | None) -> None:
        identifier = len(labels)
        labels.append(node["label"] if not node["children"] else "")
        edges[identifier] = []
        if parent is not None:
            support = node["label"] if node["children"] else ""
            edges[identifier].append((parent, node["length"], support))
            edges[parent].append((identifier, node["length"], support))
        for child in node["children"]:
            walk(child, identifier)

    walk(tree, None)

    def leaves(node: int, parent: int) -> set[str]:
        nexts = [n for n, _, _ in edges[node] if n != parent]
        return {labels[node]} if not nexts else set().union(*(leaves(n, node) for n in nexts))

    def build(node: int, parent: int, length: float, support: str) -> dict:
        children = [build(n, node, l, s) for n, l, s in edges[node] if n != parent]
        return {"children": children, "label": labels[node] if not children else support, "length": length}

    for u in edges:
        for v, length, support in edges[u]:
            if leaves(v, u) == outgroup:
                ingroup = build(u, v, length / 2, support)
                out = build(v, u, length / 2, "")
                return to_newick({"children": [out, ingroup], "label": "", "length": 0.0})
    return None


def root_for_display(newick: str, outgroups: list[tuple[str, set[str]]]) -> tuple[str, str]:
    """Root on the combined outgroup if it is a clade, else on the first single group that is.

    ``outgroups`` is an ordered list of (display name, accession set). Returns the
    display Newick and a sentence saying exactly which rooting was used.
    """
    if not outgroups:
        return newick, "Unrooted (no outgroup configured)."
    combined = set().union(*(members for _, members in outgroups))
    names = " + ".join(name for name, _ in outgroups)
    rooted = reroot(newick, combined)
    if rooted:
        return rooted, f"Displayed rooted on {names}; the ML inference itself is unrooted."
    for name, members in outgroups:
        rooted = reroot(newick, members)
        if rooted:
            return rooted, (f"{names} do not form a clade in this tree, so the display is rooted on {name} alone; "
                            "the ML inference itself is unrooted.")
    return newick, "Outgroup taxa do not define a single branch; shown as IQ-TREE wrote it (unrooted)."
