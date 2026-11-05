"""Evidence-focused, self-contained report generated entirely from the run's own products.

Every number below is read from files the pipeline wrote in this run. The verdict
is derived from tool statuses, so a fallback alignment or a demo run can never be
presented as a completed biological analysis.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re

from .figures import clade_support, group_label
from .reporting import write_simple_pdf


def _json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _table(rows: list[dict], columns: list[tuple[str, str]], numeric: set[str] = frozenset()) -> str:
    if not rows:
        return '<p class="muted">No rows available for this run.</p>'
    head = "".join(f"<th{' class=num' if key in numeric else ''}>{escape(label)}</th>" for key, label in columns)
    body = "".join("<tr>" + "".join(f"<td{' class=num' if key in numeric else ''}>{escape(str(row.get(key, '')))}</td>" for key, _ in columns) + "</tr>"
                   for row in rows)
    return f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def _iqtree_summary(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    patterns = {"model": r"Best-fit model according to BIC:\s*(\S+)",
                "log_likelihood": r"Log-likelihood of the tree:\s*([-0-9.]+)",
                "tree_length": r"Total tree length \(sum of branch lengths\):\s*([0-9.]+)",
                "version": r"IQ-TREE (?:multicore version )?([0-9][0-9.]+)"}
    result = {key: (match.group(1) if (match := re.search(pattern, text)) else "") for key, pattern in patterns.items()}
    log = path.with_suffix(".log")
    log_text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    failed = re.findall(r"^\s*\d+\s+(\S+)\s+[0-9.]+%\s+failed", log_text, re.M)
    result["composition_failures"] = failed
    return result


def _figure(root: Path, name: str, caption: str) -> str:
    path = root / "figures" / name
    if not path.exists():
        return ""
    return f"<figure class='figure'>{path.read_text(encoding='utf-8')}<figcaption>{caption}</figcaption></figure>"


def _pct(value, digits: int = 2) -> str:
    try:
        return f"{float(value) * 100:.{digits}f}%"
    except (TypeError, ValueError):
        return "not available"


def _num(value, digits: int = 6) -> str:
    try:
        return f"{float(value):.{digits}g}"
    except (TypeError, ValueError):
        return "not available"


def verdict(summary: dict, whole_status: dict, ml_status: dict) -> tuple[str, str, str]:
    """Return (css class, badge text, sentence) describing what this run can support."""
    if summary.get("mode") == "demo":
        return "warn", "DEMO — SYNTHETIC DATA", "This run used synthetic sequences to test the installation. None of its numbers are biological results."
    if whole_status.get("status") != "completed":
        return "bad", "DEGRADED — NO INFERRED ALIGNMENT", (
            f"MAFFT did not run ({whole_status.get('reason', 'unknown reason')}). The alignment is right-padded positional data, "
            "so variant, distance, and diversity numbers below are not interpretable. Install MAFFT and rerun.")
    if ml_status.get("status") != "completed":
        return "warn", "PARTIAL — NO TREE", (
            f"The MAFFT alignment completed, but IQ-TREE {ml_status.get('status', 'did not run')} "
            f"({ml_status.get('reason', 'see results/phylogeny/tool_status.json')}). Sequence summaries are valid; phylogenetic results are absent.")
    return "ok", "COMPLETE", "MAFFT alignment and IQ-TREE maximum-likelihood inference both completed on the staged archive data."


def write_full_reports(root: Path, summary: dict) -> None:
    """Write Markdown, a compact PDF, and a detailed portable HTML report."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    alignment_status = _json(root / "results/alignments/tool_status.json", [])
    phylogeny_status = _json(root / "results/phylogeny/tool_status.json", [])
    manifest = _json(root / "results/run_manifest.json", {})
    versions = _json(root / "results/software_versions.json", {})
    diversity = _csv(root / "results/diversity/diversity_summary.csv")
    divergence = _csv(root / "results/diversity/group_divergence.csv")
    near_pairs = _csv(root / "results/diversity/near_identical_pairs.csv")
    qc_summary = _csv(root / "results/qc/qc_summary.csv")
    qc_findings = _csv(root / "results/qc/qc_findings.csv")
    cds = _csv(root / "results/amino_acids/cds_translation_check.csv")
    overrides = _csv(root / "results/qc/metadata_overrides.csv")
    metadata = _csv(root / "data/metadata/ncbi_metadata.csv")
    network = _json(root / "results/haplotypes/haplotype_network.json", {})
    windows = _csv(root / "results/diversity/sliding_window.csv")
    locus_diversity = {locus: (_csv(root / f"results/diversity/{locus}_diversity.csv") or [{}])[0] for locus in ("HVR1", "ATP8")}
    iqtree = _iqtree_summary(root / "results/phylogeny/american_lion_ml.iqtree")
    tree_path = root / "results/phylogeny/american_lion_ml.contree"
    newick = tree_path.read_text(encoding="utf-8").strip() if tree_path.exists() else ""

    whole_status = next((item for item in alignment_status if item.get("dataset", "whole_mtdna") == "whole_mtdna"), alignment_status[0] if alignment_status else {})
    ml_status = phylogeny_status[0] if phylogeny_status else {}
    css, badge, verdict_text = verdict(summary, whole_status, ml_status)
    valid = css != "bad" and summary.get("mode") != "demo"
    div = diversity[0] if diversity else {}
    sensitivity = diversity[1] if len(diversity) > 1 else {}
    by_group = defaultdict(list)
    for row in metadata:
        if int(row.get("sequence_length", "0") or 0) >= 10_000:
            by_group[row.get("taxon_group", "unknown")].append(row["accession"])
    american_cave = next((row for row in divergence if {row["group_a"], row["group_b"]} == {"american_lion", "cave_lion"}), {})
    african = next((row for row in divergence if {row["group_a"], row["group_b"]} == {"american_lion", "african_lion"}), {})
    clades = {group: clade_support(newick, set(members)) for group, members in by_group.items() if newick and len(members) >= 2}
    shared = sorted({row["message"].split("'")[1] for row in qc_findings if row.get("category") == "specimen" and "'" in row.get("message", "")})
    cds_checked = [row for row in cds if row.get("genbank_translation_available") == "True"]
    cds_mismatch = [row for row in cds_checked if row.get("matches_genbank_translation") != "True"]
    internal_stops = [row for row in cds if int(row.get("internal_stops", "0") or 0) > 0]
    fragments = Counter()
    for row in metadata:
        if int(row.get("sequence_length", "0") or 0) < 10_000 and row.get("taxon_group") == "american_lion":
            fragments["HVR1" if "control region" in row.get("definition", "") else row.get("gene") or "other"] += 1

    # ------------------------------------------------------------------ findings, each tied to a product file
    findings: list[tuple[str, str]] = []
    if valid:
        findings.append(("Dataset", f"{len(by_group.get('american_lion', [])) + sum(fragments.values())} American-lion records on NCBI: "
                         f"{len(by_group.get('american_lion', []))} mitogenomes plus {sum(fragments.values())} short fragments "
                         f"({', '.join(f'{n} {k}' for k, n in sorted(fragments.items()))}), compared with "
                         f"{len(by_group.get('cave_lion', []))} cave-lion and {sum(len(v) for k, v in by_group.items() if k not in ('american_lion', 'cave_lion'))} living-Panthera mitogenomes."))
        if div:
            findings.append(("Diversity", f"Across {div.get('n_sequences')} American-lion mitogenomes, mean pairwise distance is "
                             f"{_pct(div.get('nucleotide_diversity_p_distance'), 3)} (π). Restricting to the {int(div.get('complete_deletion_sites') or 0):,} sites every genome covers gives "
                             f"{_pct(div.get('nucleotide_diversity_complete_deletion'), 3)} and {div.get('n_haplotypes_complete_deletion')} distinct haplotypes "
                             f"(versus {div.get('n_haplotypes')} when gaps and Ns are counted as differences)."))
        if shared:
            pair_text = "; ".join(f"{row['accession_a']} and {row['accession_b']} differ at {row['differences']} of {int(row['comparable_sites']):,} sites"
                                  for row in near_pairs if row.get("same_voucher") == "True")
            sens = (f" Keeping one record per voucher changes π to {_pct(sensitivity.get('nucleotide_diversity_p_distance'), 3)} "
                    f"(n = {sensitivity.get('n_sequences')}).") if sensitivity else ""
            findings.append(("Possible duplicate", f"Specimen voucher {', '.join(shared)} is cited by two accessions. {pair_text}.{sens}"))
        if american_cave:
            findings.append(("Divergence", f"American and cave lions differ by {_pct(american_cave.get('mean_dxy_p_distance'), 2)} on average (dxy); "
                             f"net divergence after removing within-group diversity is {_pct(american_cave.get('net_divergence_da'), 2)}. "
                             + (f"American vs modern African lion: {_pct(african.get('mean_dxy_p_distance'), 2)}." if african else "")))
        for group in ("american_lion", "cave_lion"):
            info = clades.get(group)
            if info and info["monophyletic"] is not None:
                findings.append(("Tree", f"{group_label(group)}s {'form a single mitochondrial clade' if info['monophyletic'] else 'do not form a single clade'} "
                                 f"in the ML tree" + (f" (UFBoot {info['support']}%)." if info["monophyletic"] and info["support"] not in ("", "unlabelled") else ".")))
        if windows:
            key = next((k for k in windows[0] if k.endswith("_pi")), None)
            if key:
                scored = [row for row in windows if row.get(key) not in ("", None)]
                if scored:
                    top = max(scored, key=lambda row: float(row[key]))
                    findings.append(("Hotspot", f"The most variable 300-column window among American lions sits at reference positions "
                                     f"{int(top['reference_start']):,}–{int(top['reference_end']):,} (π = {_pct(top[key], 2)})."))
        if cds_checked:
            findings.append(("Translation", f"{len(cds_checked) - len(cds_mismatch)} of {len(cds_checked)} annotated protein-coding genes reproduce GenBank's own translation "
                             f"under the vertebrate mitochondrial code; {len(internal_stops)} contain an internal stop codon."))
        if network:
            findings.append(("Network", f"The minimum spanning network links {len(network.get('nodes', []))} American-lion haplotypes with a total length of "
                             f"{network.get('total_length')} differences over {int(network.get('complete_deletion_sites', 0)):,} complete-deletion sites."))

    limitations = [
        "Published consensus sequences were analysed; raw-read damage, contamination, library chemistry, and replication were not reassessed.",
        "Mitochondrial DNA is one maternally inherited locus; it is not a species tree and says nothing about nuclear ancestry or phenotype.",
        "The ML inference is unrooted; outgroup rooting is for display. Bootstrap support measures repeatability under this alignment and model, not correctness.",
        f"{sum(fragments.values())} American-lion fragments ({', '.join(f'{n} {k}' for k, n in sorted(fragments.items())) or 'none'}) are kept as separate locus datasets and never concatenated with mitogenomes.",
        "No defensible calibration or curated BEAST XML was supplied, so divergence dating is withheld; distances are not converted to years.",
        "Specimen coordinates are clustered at few localities, so isolation-by-distance (Mantel), FST, and Tajima's D remain withheld.",
    ]
    if iqtree.get("composition_failures"):
        limitations.append(f"IQ-TREE's composition chi-square test failed for {len(iqtree['composition_failures'])} sequence(s): "
                           f"{', '.join(iqtree['composition_failures'][:8])}{'…' if len(iqtree['composition_failures']) > 8 else ''}.")

    # ------------------------------------------------------------------ markdown
    lines = ["# American lion mtDNA reanalysis report", "", f"Generated: {now} · run `{summary.get('run_id', '')}` · mode `{summary.get('mode')}`", "",
             f"## Verdict: {badge}", "", verdict_text, "", "## Key findings", ""]
    lines += [f"- **{label}.** {text}" for label, text in findings] or ["- No biological findings are reported for this run."]
    lines += ["", "## Run summary", ""] + [f"- **{key.replace('_', ' ')}:** {value}" for key, value in summary.items()]
    lines += ["", "## Limitations", ""] + [f"- {item}" for item in limitations]
    lines += ["", "## Reproducibility", "", "Tool paths, versions, commands, statuses, seed, and input/configuration SHA-256 digests are in "
              "`results/run_manifest.json`; generated-file checksums are in `results/output_inventory.csv`."]
    markdown = "\n".join(lines) + "\n"
    (root / "reports/report.md").write_text(markdown, encoding="utf-8")

    # ------------------------------------------------------------------ html
    cards = [("Mitogenomes aligned", summary.get("records")), ("American lions", len(by_group.get("american_lion", [])) or summary.get("american_lion_records")),
             ("Aligned sites", f"{summary.get('alignment_sites', 0):,}" if isinstance(summary.get("alignment_sites"), int) else summary.get("alignment_sites")),
             ("Parsimony-informative", f"{summary.get('parsimony_informative_sites', 0):,}" if isinstance(summary.get("parsimony_informative_sites"), int) else summary.get("parsimony_informative_sites")),
             ("American-lion π", _pct(div.get("nucleotide_diversity_p_distance"), 3) if valid else "—"),
             ("American vs cave lion", _pct(american_cave.get("mean_dxy_p_distance"), 2) if valid and american_cave else "—")]
    card_html = "".join(f"<div class='card'><span>{escape(str(label))}</span><strong>{escape(str(value))}</strong></div>" for label, value in cards)
    finding_html = "".join(f"<li><b>{escape(label)}.</b> {escape(text)}</li>" for label, text in findings) or "<li>No biological findings are reported for this run.</li>"
    limitation_html = "".join(f"<li>{escape(item)}</li>" for item in limitations)
    tool_rows = [{"stage": item.get("dataset", "alignment"), "tool": Path(str(item.get("tool", ""))).name, "status": item.get("status", ""),
                  "seconds": item.get("duration_seconds", ""), "note": item.get("reason", "")} for item in alignment_status]
    tool_rows += [{"stage": "maximum likelihood", "tool": Path(str(ml_status.get("tool", ""))).name, "status": ml_status.get("status", ""),
                   "seconds": ml_status.get("duration_seconds", ""), "note": ml_status.get("reason", "") or (f"model {iqtree['model']}, seed {ml_status.get('random_seed', '')}" if iqtree.get("model") else "")}]
    divergence_rows = [{**row, "pair": f"{group_label(row['group_a'])} – {group_label(row['group_b'])}", "dxy": _pct(row["mean_dxy_p_distance"], 2),
                        "da": _pct(row["net_divergence_da"], 2) if row.get("net_divergence_da") else "—"}
                       for row in divergence if "american_lion" in (row["group_a"], row["group_b"]) or {row["group_a"], row["group_b"]} == {"cave_lion", "african_lion"}]
    diversity_rows = [{"dataset": "Whole mitogenome" if row["group"] == "american_lion" else "Whole mitogenome, one per voucher",
                       **row} for row in diversity]
    diversity_rows += [{"dataset": f"{locus} fragments", **row} for locus, row in locus_diversity.items() if row]
    cds_genes = Counter(row["gene"] for row in cds_checked)
    cds_ok = Counter(row["gene"] for row in cds_checked if row.get("matches_genbank_translation") == "True")
    cds_rows = [{"gene": gene, "checked": cds_genes[gene], "match": cds_ok[gene]} for gene in sorted(cds_genes)]
    version_rows = [{"component": key, "version": value} for key, value in versions.items()]
    show = valid
    figures_html = ""
    if show:
        figures_html = "".join([
            "<h2>Phylogeny</h2>",
            _figure(root, "phylogenetic_cladogram.svg", "Maximum-likelihood topology (IQ-TREE). Bold support values reach ≥95% ultrafast bootstrap. Display rooted on the configured outgroup."),
            _figure(root, "phylogenetic_tree.svg", "The same tree with branch lengths. Dashed leaders connect short branches to their labels."),
            _figure(root, "bootstrap_support.svg", "Distribution of support values across internal branches."),
            "<h2>Geography</h2>",
            _figure(root, "geographic_distribution.svg", "Archive coordinates (GenBank lat_lon). Beringian cave lions and mid-continent American lions are both sampled in North America."),
            "<h2>Haplotypes</h2>",
            _figure(root, "haplotype_network.svg", "Minimum spanning network of American-lion mitogenomes over complete-deletion sites."),
            "<h2>Variation along the mitogenome</h2>",
            _figure(root, "sliding_window_diversity.svg", "Sliding-window diversity and divergence, with the archive gene map of the reference mitogenome."),
            "<h2>Distances</h2>",
            _figure(root, "distance_heatmap.svg", "Pairwise p-distances, ordered as in the tree. Hover a cell for exact values and overlap."),
            "<h2>Protein translation</h2>",
            _figure(root, "protein_alignment.svg", "ATP8 translated from archive CDS annotations; legacy 143-bp fragments are placed at their best-matching offset."),
            "<h2>Sequence completeness</h2>",
            _figure(root, "alignment_overview.svg", "Called, ambiguous, and gap columns per record in the whole-mitogenome alignment."),
        ])
    else:
        figures_html = _figure(root, "alignment_overview.svg", "Called, ambiguous, and gap columns per record.")

    html = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<title>American lion mtDNA reanalysis</title><style>
:root{{color-scheme:light;--ink:#1d1a17;--muted:#625a52;--paper:#f7f3ec;--panel:#fffdf9;--rust:#a8461f;--line:#ddd3c4;--ok:#1f6b45;--warn:#8a5a00;--bad:#a12f2f}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,-apple-system,'Segoe UI',sans-serif}}
main{{max-width:1080px;margin:auto;padding:48px 24px 80px}}h1{{font:700 clamp(2rem,5vw,3.6rem)/1.02 Georgia,serif;margin:.3rem 0 .8rem}}
h2{{font:700 1.55rem Georgia,serif;margin:2.6rem 0 .8rem}}h3{{margin:0 0 .6rem}}.eyebrow{{text-transform:uppercase;letter-spacing:.14em;color:var(--rust);font-weight:800;font-size:.76rem}}
.verdict{{border-left:6px solid var(--ok);background:var(--panel);padding:16px 22px;margin:24px 0;border-radius:0 10px 10px 0;box-shadow:0 6px 20px #5a46301a}}
.verdict.warn{{border-color:var(--warn)}}.verdict.bad{{border-color:var(--bad)}}
.badge{{display:inline-block;padding:3px 10px;border-radius:99px;font-size:.76rem;font-weight:800;letter-spacing:.04em;background:#dcefe4;color:var(--ok)}}
.warn .badge{{background:#f6ead0;color:var(--warn)}}.bad .badge{{background:#f6dcdc;color:var(--bad)}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:22px 0}}
.card,.panel{{background:var(--panel);border:1px solid var(--line);padding:16px;border-radius:10px}}.card span{{display:block;color:var(--muted);font-size:.8rem}}
.card strong{{display:block;font:700 1.6rem Georgia,serif;color:var(--rust);margin-top:4px}}
.findings li{{margin:.55rem 0}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}.grid>*{{min-width:0}}.muted{{color:var(--muted)}}
.table-wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:.88rem}}th,td{{padding:8px 10px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.06em}}.num{{text-align:right;font-variant-numeric:tabular-nums}}
.figure{{margin:16px 0 26px;background:#fff;border:1px solid var(--line);border-radius:12px;overflow-x:auto;padding:10px}}.figure svg{{display:block;max-width:100%;height:auto}}
figcaption{{color:var(--muted);font-size:.85rem;padding:6px 6px 0}}code{{background:#eee5d8;padding:.1em .3em;border-radius:4px}}
footer{{margin-top:3rem;padding-top:1.5rem;border-top:1px solid var(--line);color:var(--muted);font-size:.9rem}}
@media(max-width:760px){{.grid{{grid-template-columns:1fr}}main{{padding:28px 16px}}}}
</style></head><body><main>
<div class='eyebrow'>Animal AADR · American lion module · {escape(str(summary.get('mode')))} run</div>
<h1>American lion ancient mtDNA</h1><p class='muted'>Generated {escape(now)} · run <code>{escape(str(summary.get('run_id', '')))}</code></p>
<section class='verdict {css}'><span class='badge'>{escape(badge)}</span><p>{escape(verdict_text)}</p></section>
<div class='cards'>{card_html}</div>
<h2>Key findings</h2><ul class='findings'>{finding_html}</ul>
{figures_html}
<h2>Diversity</h2>{_table(diversity_rows, [('dataset', 'Dataset'), ('n_sequences', 'n'), ('nucleotide_diversity_p_distance', 'π (pairwise deletion)'), ('complete_deletion_sites', 'Complete-deletion sites'), ('nucleotide_diversity_complete_deletion', 'π (complete deletion)'), ('n_haplotypes', 'Haplotypes (exact)'), ('n_haplotypes_complete_deletion', 'Haplotypes (complete deletion)')], {'n_sequences', 'nucleotide_diversity_p_distance', 'complete_deletion_sites', 'nucleotide_diversity_complete_deletion', 'n_haplotypes', 'n_haplotypes_complete_deletion'})}
<p class='muted'>Pairwise deletion uses every site both members of a pair cover; complete deletion uses only sites every sequence covers. Agreement between the two shows missing data are not driving the estimate.</p>
<h2>Divergence between groups</h2>{_table(divergence_rows, [('pair', 'Groups'), ('n_a', 'n'), ('n_b', 'n'), ('dxy', 'Mean dxy'), ('da', 'Net Da'), ('mean_comparable_sites', 'Mean shared sites')], {'n_a', 'n_b', 'dxy', 'da', 'mean_comparable_sites'})}
<div class='grid'><section class='panel'><h3>Near-identical American-lion pairs</h3>{_table(near_pairs, [('accession_a', 'A'), ('accession_b', 'B'), ('specimen_a', 'Voucher'), ('differences', 'Differences'), ('comparable_sites', 'Shared sites')], {'differences', 'comparable_sites'})}</section>
<section class='panel'><h3>CDS translation check</h3>{_table(cds_rows, [('gene', 'Gene'), ('checked', 'Records'), ('match', 'Match GenBank')], {'checked', 'match'})}</section></div>
<h2>Quality control</h2>{_table(qc_summary, [('category', 'Category'), ('severity', 'Severity'), ('count', 'Count')], {'count'})}
<p class='muted'>The audit score reflects archive metadata and sequence consistency only, not raw-read ancient-DNA authentication. {len(overrides)} cited metadata override(s) were applied.</p>
<h2>Execution</h2>{_table(tool_rows, [('stage', 'Stage'), ('tool', 'Tool'), ('status', 'Status'), ('seconds', 'Seconds'), ('note', 'Note')], {'seconds'})}
<h2>Limitations and withheld analyses</h2><ul>{limitation_html}</ul>
<h2>Reproducibility</h2><p>Comparison genomes are pinned by accession in <code>config/pipeline.yaml</code>. The run manifest records tool resolution, commands, UTC timing, seed {escape(str(manifest.get('random_seed', '')))}, configuration digest, and input FASTA digest; <code>results/output_inventory.csv</code> records SHA-256 hashes for every generated output.</p>
{_table(version_rows, [('component', 'Component'), ('version', 'Version')])}
<footer>Generated by the American lion mtDNA Animal AADR module. Figures are embedded; the report needs no network access.</footer></main></body></html>"""
    (root / "reports/report.html").write_text(html, encoding="utf-8")
    write_simple_pdf(markdown, root / "reports/report.pdf")
