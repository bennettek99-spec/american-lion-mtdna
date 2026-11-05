"""Comparative analyses beyond the core summaries.

Everything here is descriptive and reproducible from the aligned FASTA plus
archive annotations: between-group divergence, a minimum spanning haplotype
network, sliding-window variation along the mitogenome, and protein-coding
translation checks against GenBank's own ``/translation`` qualifiers.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations

from .analysis import complete_deletion_haplotypes, pairwise_metrics
from .models import SequenceRecord
from .qc import reverse_complement

# NCBI translation table 2 (vertebrate mitochondrial), in TCAG codon order.
_BASES = "TCAG"
_TABLE_2 = "FFLLSSSSYY**CCWWLLLLPPPPHHQQRRRRIIMMTTTTNNKKSS**VVVVAAAADDEEGGGG"
_TABLE_1 = "FFLLSSSSYY**CC*WLLLLPPPPHHQQRRRRIIIMTTTTNNKKSSRRVVVVAAAADDEEGGGG"
CODON_TABLES = {
    table: {a + b + c: amino for (a, b, c), amino in zip(((a, b, c) for a in _BASES for b in _BASES for c in _BASES), code)}
    for table, code in ((1, _TABLE_1), (2, _TABLE_2))
}
# Codons NCBI translates as an initiator methionine at a complete 5' end under table 2.
MITO_START_CODONS = {"ATT", "ATC", "ATA", "ATG", "GTG"}


def translate(sequence: str, table: int = 2) -> str:
    """Translate complete codons; any codon containing a non-ACGT base becomes X."""
    code = CODON_TABLES[table]
    sequence = sequence.upper()
    return "".join(code.get(sequence[i:i + 3], "X") for i in range(0, len(sequence) - 2, 3))


# --------------------------------------------------------------------------- divergence


def group_divergence_rows(records: list[SequenceRecord], min_overlap: int = 1) -> list[dict]:
    """Mean within-group and between-group p-distances with Nei's net divergence.

    Net divergence (Da = Dxy - (pi_x + pi_y) / 2) is only reported when both
    groups contain at least two sequences, because a single sequence gives no
    estimate of within-group diversity.
    """
    groups: defaultdict[str, list[SequenceRecord]] = defaultdict(list)
    for record in records:
        groups[record.taxon_group].append(record)

    def mean_metrics(pairs: list[tuple[SequenceRecord, SequenceRecord]]) -> dict:
        metrics = [pairwise_metrics(a.sequence, b.sequence) for a, b in pairs]
        usable = [m for m in metrics if m["comparable_sites"] >= min_overlap]
        if not usable:
            return {"pairs": 0, "p": None, "tv": None, "overlap": None}
        return {"pairs": len(usable), "p": sum(m["p_distance"] for m in usable) / len(usable),
                "tv": sum(m["transversion_p_distance"] for m in usable) / len(usable),
                "overlap": sum(m["comparable_sites"] for m in usable) / len(usable)}

    within = {name: mean_metrics(list(combinations(members, 2))) for name, members in groups.items()}
    rows = []
    for name_a, name_b in combinations(sorted(groups), 2):
        between = mean_metrics([(a, b) for a in groups[name_a] for b in groups[name_b]])
        pi_a, pi_b = within[name_a]["p"], within[name_b]["p"]
        net = between["p"] - (pi_a + pi_b) / 2 if between["p"] is not None and pi_a is not None and pi_b is not None else None
        rows.append({"group_a": name_a, "group_b": name_b, "n_a": len(groups[name_a]), "n_b": len(groups[name_b]),
                     "pairs_used": between["pairs"],
                     "mean_dxy_p_distance": _round(between["p"]), "mean_dxy_percent": _round(between["p"] * 100 if between["p"] is not None else None, 3),
                     "mean_dxy_transversion_p_distance": _round(between["tv"]),
                     "within_a_p_distance": _round(pi_a), "within_b_p_distance": _round(pi_b),
                     "net_divergence_da": _round(net),
                     "mean_comparable_sites": _round(between["overlap"], 1)})
    return rows


def _round(value: float | None, digits: int = 6):
    return "" if value is None else round(value, digits)


# --------------------------------------------------------------------------- network


def minimum_spanning_network(records: list[SequenceRecord], focal_group: str = "american_lion") -> dict:
    """Build a minimum spanning network of complete-deletion haplotypes.

    Links are weighted by the number of differences at columns every focal
    sequence covers. Ties are broken deterministically, and every non-tree link
    that could replace a tree link of equal weight is reported, because a
    minimum spanning tree is only one member of the full minimum spanning network.
    """
    focal = [record for record in records if record.taxon_group == focal_group]
    keys, columns = complete_deletion_haplotypes(focal)
    grouped: defaultdict[str, list[SequenceRecord]] = defaultdict(list)
    for record in focal:
        grouped[keys[record.accession]].append(record)
    nodes = []
    for index, (sequence, members) in enumerate(sorted(grouped.items()), 1):
        nodes.append({"id": f"ALC{index:03d}", "sequence": sequence, "frequency": len(members),
                      "accessions": [member.accession for member in members],
                      "specimens": [member.specimen_id for member in members],
                      "localities": dict(Counter(member.locality or "unknown" for member in members)),
                      "latitudes": [member.latitude for member in members]})
    links = []
    for a, b in combinations(range(len(nodes)), 2):
        differences = sum(x != y for x, y in zip(nodes[a]["sequence"], nodes[b]["sequence"]))
        links.append((differences, nodes[a]["id"], nodes[b]["id"], a, b))
    links.sort()
    parent = list(range(len(nodes)))

    def find(item: int) -> int:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    tree, others = [], []
    for differences, id_a, id_b, a, b in links:
        root_a, root_b = find(a), find(b)
        if root_a != root_b:
            parent[root_a] = root_b
            tree.append({"a": id_a, "b": id_b, "differences": differences})
        else:
            others.append((differences, id_a, id_b))
    adjacency: defaultdict[str, list[tuple[str, int]]] = defaultdict(list)
    for edge in tree:
        adjacency[edge["a"]].append((edge["b"], edge["differences"]))
        adjacency[edge["b"]].append((edge["a"], edge["differences"]))

    def path_maximum(start: str, goal: str) -> int:
        stack, seen = [(start, 0)], {start}
        while stack:
            node, best = stack.pop()
            if node == goal:
                return best
            for neighbour, weight in adjacency[node]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    stack.append((neighbour, max(best, weight)))
        return -1

    alternatives = [{"a": id_a, "b": id_b, "differences": differences}
                    for differences, id_a, id_b in others if differences == path_maximum(id_a, id_b)]
    for node in nodes:
        node.pop("sequence")
    return {"focal_group": focal_group, "complete_deletion_sites": len(columns), "nodes": nodes,
            "edges": tree, "equal_weight_alternative_links": alternatives,
            "total_length": sum(edge["differences"] for edge in tree)}


def near_identical_pairs(records: list[SequenceRecord], focal_group: str = "american_lion", max_differences: int = 5) -> list[dict]:
    """List focal pairs differing at no more than ``max_differences`` comparable sites."""
    focal = [record for record in records if record.taxon_group == focal_group]
    rows = []
    for a, b in combinations(focal, 2):
        metrics = pairwise_metrics(a.sequence, b.sequence)
        if metrics["differences"] <= max_differences:
            rows.append({"accession_a": a.accession, "accession_b": b.accession, "specimen_a": a.specimen_id,
                         "specimen_b": b.specimen_id, "differences": metrics["differences"],
                         "comparable_sites": metrics["comparable_sites"],
                         "same_voucher": bool(a.specimen_id) and "".join(a.specimen_id.upper().split()) == "".join(b.specimen_id.upper().split())})
    return sorted(rows, key=lambda row: (row["differences"], row["accession_a"]))


# --------------------------------------------------------------------------- sliding windows


def _pair_prefix_sums(a: str, b: str) -> tuple[list[int], list[int]]:
    differences, comparable = [0], [0]
    for left, right in zip(a, b):
        ok = left in "ACGT" and right in "ACGT"
        comparable.append(comparable[-1] + ok)
        differences.append(differences[-1] + (ok and left != right))
    return differences, comparable


def reference_coordinates(aligned_reference: str) -> list[int]:
    """Map each alignment column to the 1-based ungapped reference position at or before it."""
    positions, current = [], 0
    for base in aligned_reference:
        if base != "-":
            current += 1
        positions.append(max(current, 1))
    return positions


def sliding_window_rows(records: list[SequenceRecord], focal_group: str = "american_lion",
                        comparison_group: str = "cave_lion", reference_accession: str | None = None,
                        window: int = 300, step: int = 100, min_comparable_fraction: float = 0.5) -> list[dict]:
    """Within-focal nucleotide diversity and focal-vs-comparison divergence in sliding windows.

    Each pair contributes to a window only if it has at least
    ``min_comparable_fraction * window`` comparable A/C/G/T columns there.
    """
    focal = [record for record in records if record.taxon_group == focal_group]
    comparison = [record for record in records if record.taxon_group == comparison_group]
    if len(focal) < 2 or not records:
        return []
    reference = next((record for record in records if record.accession == reference_accession), focal[0])
    coordinates = reference_coordinates(reference.sequence)
    width = len(records[0].sequence)
    within = [_pair_prefix_sums(a.sequence, b.sequence) for a, b in combinations(focal, 2)]
    between = [_pair_prefix_sums(a.sequence, b.sequence) for a in focal for b in comparison]
    threshold = window * min_comparable_fraction
    rows = []
    for start in range(0, max(1, width - window + 1), step):
        end = min(width, start + window)

        def summarise(sums: list[tuple[list[int], list[int]]]) -> tuple[float | None, int]:
            values = []
            for diffs, comps in sums:
                comparable = comps[end] - comps[start]
                if comparable >= threshold:
                    values.append((diffs[end] - diffs[start]) / comparable)
            return (sum(values) / len(values) if values else None), len(values)

        pi, pi_pairs = summarise(within)
        dxy, dxy_pairs = summarise(between)
        rows.append({"alignment_start": start + 1, "alignment_end": end,
                     "reference_start": coordinates[start], "reference_end": coordinates[end - 1],
                     "reference_accession": reference.accession,
                     f"{focal_group}_pi": _round(pi), f"{focal_group}_pairs": pi_pairs,
                     f"{focal_group}_vs_{comparison_group}_dxy": _round(dxy), "dxy_pairs": dxy_pairs})
    return rows


def feature_track(features: dict, reference: SequenceRecord, keys: tuple[str, ...] = ("CDS", "rRNA", "D-loop", "tRNA")) -> list[dict]:
    """Project a reference record's archive features into its (possibly rotated) coordinates."""
    entry = features.get(reference.accession, {})
    offset = int(entry.get("rotation_offset", 0) or 0)
    length = int(entry.get("sequence_length", 0) or len(reference.sequence.replace("-", "")))
    track = []
    for feature in entry.get("features", []):
        if feature.get("key") not in keys:
            continue
        for start, stop in feature.get("intervals", []):
            low, high = sorted((start, stop))
            low = (low - 1 - offset) % length + 1 if length else low
            high = (high - 1 - offset) % length + 1 if length else high
            if high < low:  # interval now wraps the rotated origin
                track.append({"key": feature["key"], "name": feature["name"], "start": low, "end": length, "strand": feature["strand"]})
                track.append({"key": feature["key"], "name": feature["name"], "start": 1, "end": high, "strand": feature["strand"]})
            else:
                track.append({"key": feature["key"], "name": feature["name"], "start": low, "end": high, "strand": feature["strand"]})
    return sorted(track, key=lambda item: (item["start"], item["end"]))


# --------------------------------------------------------------------------- translation


def extract_feature_sequence(sequence: str, feature: dict) -> str:
    """Return the coding-strand nucleotide sequence of an annotated feature (1-based intervals)."""
    spans = sorted(tuple(sorted(interval)) for interval in feature["intervals"])
    joined = "".join(sequence[low - 1:high] for low, high in spans)
    return reverse_complement(joined) if feature.get("strand") == "-" else joined


def is_5prime_complete(feature: dict) -> bool:
    """True when the archive location does not mark the CDS 5' end as partial."""
    location = feature.get("location", "")
    coordinates = [token for token in location.replace("(", " ").replace(")", " ").replace(",", " ").split() if ".." in token or token[:1].isdigit() or token[:1] in "<>"]
    if not coordinates:
        return True
    if feature.get("strand") == "-":
        return ">" not in coordinates[-1].split("..")[-1]
    return "<" not in coordinates[0].split("..")[0]


def translate_feature(sequence: str, feature: dict) -> str:
    """Translate one CDS as NCBI does: codon_start offset, mitochondrial start codon as M, no stop."""
    nucleotides = extract_feature_sequence(sequence, feature)
    codon_start = int(feature.get("codon_start", 1) or 1)
    table = int(feature.get("transl_table", 2) or 2)
    coding = nucleotides[codon_start - 1:]
    protein = translate(coding, table if table in CODON_TABLES else 2)
    if is_5prime_complete(feature) and codon_start == 1 and coding[:3].upper() in MITO_START_CODONS and protein:
        protein = "M" + protein[1:]
    return protein[:-1] if protein.endswith("*") else protein


def _matches_with_wildcards(observed: str, archived: str) -> tuple[bool, int, int]:
    """Compare proteins, treating X in either as unknown. Returns (match, mismatches, unknown)."""
    if len(observed) != len(archived):
        return False, abs(len(observed) - len(archived)), 0
    mismatches = unknown = 0
    for left, right in zip(observed, archived):
        if left == "X" or right == "X":
            unknown += 1
        elif left != right:
            mismatches += 1
    return mismatches == 0, mismatches, unknown


def cds_translation_rows(records: list[SequenceRecord], features: dict) -> list[dict]:
    """Translate every annotated CDS and check it against GenBank's own translation.

    A mismatch or internal stop codon is a sequence/annotation consistency flag
    (for example a sequencing error, misannotation, or nuclear mitochondrial
    insertion); it is not interpreted biologically.
    """
    rows = []
    for record in records:
        for feature in features.get(record.accession, {}).get("features", []):
            if feature.get("key") != "CDS":
                continue
            protein = translate_feature(record.sequence, feature)
            archived = feature.get("translation", "")
            match, mismatches, unknown = _matches_with_wildcards(protein, archived) if archived else (None, "", "")
            rows.append({"accession": record.accession, "taxon_group": record.taxon_group, "gene": feature["name"],
                         "location": feature.get("location", ""), "codon_start": feature.get("codon_start", 1),
                         "protein_length": len(protein), "internal_stops": protein.count("*"),
                         "unknown_residues": protein.count("X"), "genbank_translation_available": bool(archived),
                         "matches_genbank_translation": match, "mismatched_residues": mismatches,
                         "residues_compared_as_unknown": unknown, "protein": protein})
    return rows


def protein_alignment_rows(rows: list[dict], gene: str = "ATP8", reference_accession: str | None = None) -> list[dict]:
    """Place each translated protein for one gene against the longest reference protein.

    Partial fragments are positioned at the offset with fewest mismatches; no
    insertion/deletion model is applied, so only equal-length or shorter proteins
    that fit without gaps are placed.
    """
    selected = [row for row in rows if row["gene"].upper() == gene.upper() and row["protein"]]
    if not selected:
        return []
    reference = next((row for row in selected if row["accession"] == reference_accession), None) or max(selected, key=lambda row: (len(row["protein"]), row["accession"]))
    ref = reference["protein"]
    placed = []
    for row in selected:
        protein = row["protein"]
        if len(protein) > len(ref):
            continue
        best = min(range(len(ref) - len(protein) + 1),
                   key=lambda offset: (sum(a != b for a, b in zip(protein, ref[offset:]) if a != "X"), offset))
        aligned = "-" * best + protein + "-" * (len(ref) - len(protein) - best)
        differences = [f"{ref[i]}{i + 1}{aligned[i]}" for i in range(len(ref)) if aligned[i] not in "-X" and aligned[i] != ref[i]]
        placed.append({"accession": row["accession"], "taxon_group": row["taxon_group"], "gene": gene,
                       "offset": best, "aligned_protein": aligned, "differences_from_reference": ";".join(differences),
                       "n_differences": len(differences), "reference_accession": reference["accession"]})
    return placed
