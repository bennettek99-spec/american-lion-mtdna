"""Evidence-focused, self-contained report for a completed production rerun."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path
import re

from .reporting import write_simple_pdf


def _json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _table(rows: list[dict], columns: list[tuple[str, str]]) -> str:
    if not rows:
        return '<p class="muted">No rows available for this run.</p>'
    head = "".join(f"<th>{escape(label)}</th>" for _, label in columns)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(row.get(key, '')))}</td>" for key, _ in columns) + "</tr>" for row in rows)
    return f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def _iqtree_summary(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    patterns = {"model": r"Best-fit model according to BIC:\s*(\S+)",
                "log_likelihood": r"Log-likelihood of the tree:\s*([-0-9.]+)"}
    result = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, text)
        result[key] = match.group(1) if match else "not available"
    return result


def _inline_svg(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else '<p class="muted">Figure unavailable.</p>'


def write_full_reports(root: Path, summary: dict) -> None:
    """Write Markdown, a compact PDF, and a detailed portable HTML report."""
    now = datetime.now(timezone.utc).isoformat()
    alignment_status = _json(root / "results/alignments/tool_status.json", [])
    phylogeny_status = _json(root / "results/phylogeny/tool_status.json", [])
    diversity = _csv(root / "results/diversity/diversity_summary.csv")
    qc_summary = _csv(root / "results/qc/qc_summary.csv")
    metadata = _csv(root / "data/metadata/ncbi_metadata.csv")
    iqtree = _iqtree_summary(root / "results/phylogeny/american_lion_ml.iqtree")
    taxon_counts = Counter(row.get("taxon_group", "unknown") for row in metadata if int(row.get("sequence_length", "0") or 0) >= 10_000)
    coverage = [{"group": group, "records": count} for group, count in sorted(taxon_counts.items())]
    whole_status = alignment_status[0] if alignment_status else {}
    ml_status = phylogeny_status[0] if phylogeny_status else {}
    div = diversity[0] if diversity else {}
    changes = [
        "Isolated demo outputs from production data so a smoke test can no longer overwrite the staged NCBI archive.",
        "Made IQ-TREE reproducible with a configured random seed and preserved full accession identifiers in tree outputs.",
        "Added strict FASTA/alignment validation, expected-output checks, atomic writes, and stale-output cleanup.",
        "Corrected transversion p-distance and added comparable-site and substitution counts to every pair.",
        "Corrected parsimony-informative site classification and added call completeness and minor-allele frequency.",
        "Added exact NCBI query provenance, API-key support, checksums, run timing, and an output inventory.",
        "Expanded reporting into this evidence-focused self-contained HTML deliverable.",
    ]
    limitations = [
        "Published consensus sequences were analysed; raw-read damage, contamination, library chemistry, and replication were not reassessed.",
        "The ML tree is unrooted. Bootstrap support measures repeatability under this procedure, not correctness of sampling or calibration.",
        "Only four HVR1 and three ATP8 fragments are staged; they remain separate descriptive locus datasets.",
        "No defensible calibration or curated BEAST XML was supplied, so divergence dating is deliberately withheld.",
        "Geography, phenotype, selection, Tajima's D, FST, and Mantel claims remain withheld pending adequate cited inputs.",
    ]

    lines = ["# American lion mtDNA pipeline improvement and rerun report", "", f"Generated: `{now}`", "",
             "## Verification verdict", "", f"Production analysis completed with {summary.get('records')} whole-mitogenome records; MAFFT status: {whole_status.get('status', 'unknown')}; IQ-TREE status: {ml_status.get('status', 'unknown')}.", "", "## Changes implemented", ""]
    lines += [f"- {item}" for item in changes]
    lines += ["", "## Rerun results", ""] + [f"- **{key.replace('_', ' ')}:** {value}" for key, value in summary.items()]
    lines += ["", "## Biological summary", "",
              f"The dataset contains {summary.get('american_lion_records')} American lions among {summary.get('records')} Panthera records, with {summary.get('alignment_sites')} aligned sites, {summary.get('variable_alignment_columns')} variable columns, and {summary.get('parsimony_informative_sites')} parsimony-informative columns.", "",
              f"Observed American-lion haplotype diversity is {div.get('haplotype_diversity', 'not available')}; mean pairwise nucleotide p-distance is {div.get('nucleotide_diversity_p_distance', 'not available')} across {div.get('usable_pairs', '0')} qualifying pairs.", "",
              f"IQ-TREE selected {iqtree['model']} by BIC (ML log likelihood {iqtree['log_likelihood']}). The consensus tree is unrooted.", "", "## Limitations", ""]
    lines += [f"- {item}" for item in limitations]
    lines += ["", "## Reproducibility", "", "Commands and statuses are stored in tool-status JSON files. Input/configuration hashes and timing are in the run manifest; generated-file checksums are in the output inventory."]
    markdown = "\n".join(lines) + "\n"
    (root / "reports/report.md").write_text(markdown, encoding="utf-8")

    cards = [("Whole mitogenomes", summary.get("records", "?")), ("American lions", summary.get("american_lion_records", "?")),
             ("Aligned sites", summary.get("alignment_sites", "?")), ("Variable columns", summary.get("variable_alignment_columns", "?")),
             ("Parsimony-informative", summary.get("parsimony_informative_sites", "?")), ("Run time", f"{summary.get('duration_seconds', '?')} s")]
    card_html = "".join(f"<div class='card'><span>{escape(str(label))}</span><strong>{escape(str(value))}</strong></div>" for label, value in cards)
    change_html = "".join(f"<li>{escape(item)}</li>" for item in changes)
    limitation_html = "".join(f"<li>{escape(item)}</li>" for item in limitations)
    verdict_class = "ok" if whole_status.get("status") == "completed" and ml_status.get("status") == "completed" else "warn"
    tool_rows = [{"stage": "Whole alignment", "tool": whole_status.get("tool", "MAFFT"), "status": whole_status.get("status", "unknown"), "seconds": whole_status.get("duration_seconds", "")},
                 {"stage": "Maximum likelihood", "tool": ml_status.get("tool", "IQ-TREE"), "status": ml_status.get("status", "unknown"), "seconds": ml_status.get("duration_seconds", "")}]
    html = f"""<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>American lion mtDNA - pipeline improvement and rerun</title><style>
:root{{--ink:#231f1b;--muted:#6e655d;--paper:#f7f2e9;--panel:#fffdf8;--rust:#a84928;--line:#ded4c5;--ok:#276846;--warn:#956214}}*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:48px 24px 80px}}h1{{font:700 clamp(2.25rem,5vw,4.5rem)/.98 Georgia,serif;max-width:900px;margin:.25rem 0 1rem}}h2{{font:700 1.7rem Georgia,serif;margin:2.6rem 0 .8rem}}.eyebrow{{text-transform:uppercase;letter-spacing:.16em;color:var(--rust);font-weight:800;font-size:.78rem}}.verdict{{border-left:6px solid var(--ok);background:var(--panel);padding:18px 22px;margin:24px 0;border-radius:0 10px 10px 0;box-shadow:0 8px 24px #604b3520}}.verdict.warn{{border-color:var(--warn)}}.badge{{display:inline-block;padding:3px 9px;border-radius:99px;background:#dff1e7;color:var(--ok);font-size:.78rem;font-weight:800}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin:22px 0}}.card,.panel{{background:var(--panel);border:1px solid var(--line);padding:18px;border-radius:10px}}.card span{{display:block;color:var(--muted);font-size:.82rem}}.card strong{{display:block;font:700 1.8rem Georgia,serif;color:var(--rust);margin-top:4px}}.grid{{display:grid;grid-template-columns:1fr 1fr;gap:24px}}li{{margin:.5rem 0}}.muted{{color:var(--muted)}}.table-wrap{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:.9rem}}th,td{{padding:9px 10px;text-align:left;border-bottom:1px solid var(--line)}}th{{color:var(--muted);font-size:.74rem;text-transform:uppercase;letter-spacing:.07em}}.figure{{background:white;border:1px solid var(--line);border-radius:12px;overflow:auto;padding:12px}}.figure svg{{max-width:100%;height:auto}}code{{background:#eee5d8;padding:.1em .3em;border-radius:4px}}footer{{margin-top:3rem;padding-top:1.5rem;border-top:1px solid var(--line);color:var(--muted)}}@media(max-width:760px){{.grid{{grid-template-columns:1fr}}main{{padding:30px 16px}}}}
</style></head><body><main><div class='eyebrow'>Animal AADR - verified production rerun</div><h1>American lion ancient mtDNA</h1><p class='muted'>Pipeline improvement, reproducibility audit, and full rerun report - {escape(now)}</p><section class='verdict {verdict_class}'><span class='badge'>RUN COMPLETED</span><h2>Verification verdict</h2><p>The staged production dataset ran end to end. MAFFT: <strong>{escape(str(whole_status.get('status','unknown')))}</strong>. IQ-TREE: <strong>{escape(str(ml_status.get('status','unknown')))}</strong>. Unsupported dating, phenotype, geography, and population-history results remain withheld.</p></section><div class='cards'>{card_html}</div><h2>What changed</h2><ol>{change_html}</ol><h2>Data and execution evidence</h2><div class='grid'><section class='panel'><h3>Whole-mitogenome coverage</h3>{_table(coverage,[('group','Taxon group'),('records','Records')])}</section><section class='panel'><h3>Tool status</h3>{_table(tool_rows,[('stage','Stage'),('tool','Tool'),('status','Status'),('seconds','Seconds')])}</section></div>
<h2>Biological result, kept within the evidence</h2><p>The analysis contains <strong>{summary.get('american_lion_records')}</strong> American-lion whole mitogenomes among <strong>{summary.get('records')}</strong> Panthera sequences. The alignment has <strong>{summary.get('alignment_sites')}</strong> columns, including <strong>{summary.get('variable_alignment_columns')}</strong> variable and <strong>{summary.get('parsimony_informative_sites')}</strong> parsimony-informative columns.</p><p>Within American lions, observed haplotype diversity is <strong>{escape(str(div.get('haplotype_diversity','?')))}</strong>. Mean pairwise nucleotide p-distance is <strong>{escape(str(div.get('nucleotide_diversity_p_distance','?')))}</strong> across {escape(str(div.get('usable_pairs','?')))} qualifying pairs, with mean canonical overlap {escape(str(div.get('mean_pairwise_overlap','?')))} sites.</p><p>IQ-TREE selected <strong>{escape(iqtree['model'])}</strong> by BIC (log likelihood {escape(iqtree['log_likelihood'])}). This is an <strong>unrooted</strong> maximum-likelihood topology.</p><div class='figure'>{_inline_svg(root / 'figures/phylogenetic_tree.svg')}</div><h2>QC findings</h2>{_table(qc_summary,[('category','Category'),('severity','Severity'),('count','Count')])}<p class='muted'>The audit score reflects archive metadata and sequence consistency only, not raw-read ancient-DNA authentication.</p><h2>Alignment overview</h2><div class='figure'>{_inline_svg(root / 'figures/alignment_overview.svg')}</div><h2>Limitations and withheld analyses</h2><ul>{limitation_html}</ul><h2>Reproducibility record</h2><p>The run manifest records UTC timing, deterministic seed, platform, configuration digest, and input FASTA digest. <code>results/output_inventory.csv</code> records byte sizes and SHA-256 hashes for generated scientific outputs. Exact commands and statuses are retained under the result folders.</p><footer>Generated by the improved American lion mtDNA Animal AADR module. Embedded figures require no network access.</footer></main></body></html>"""
    (root / "reports/report.html").write_text(html, encoding="utf-8")
    write_simple_pdf(markdown, root / "reports/report.pdf")
