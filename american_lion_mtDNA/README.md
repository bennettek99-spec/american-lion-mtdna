# American lion (*Panthera atrox*) ancient mtDNA reanalysis

This is an Animal AADR-compatible module for reproducible reanalysis of publicly available mitochondrial sequences. It deliberately separates archive retrieval, QC, descriptive sequence summaries, optional inference tools, and interpretation. It does **not** manufacture results when required inputs or scientific assumptions are absent.

## Install

Use Python 3.10+ and an isolated environment:

```powershell
cd american_lion_mtDNA
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Optional system executables provide the full inference methods: MAFFT, IQ-TREE 2, and BEAST 2. Their absence is recorded as a skip in `results/phylogeny/tool_status.json`, never treated as a successful analysis.

## Run

First prove the installation and output layout without using biological data:

```powershell
python run_pipeline.py --mode demo
```

Demo products are isolated under `demo_output/`; they never overwrite staged production data or reports.

For live NCBI retrieval, preferably set `project.ncbi.email` in `config/pipeline.yaml` to an appropriate contact address, then run:

```powershell
python run_pipeline.py --mode acquire
```

To reproduce analysis from an already retrieved/staged archive instead of contacting NCBI:

```powershell
python run_pipeline.py --mode analyse
```

Place reviewed locus-specific, homologous FASTAs at `data/raw/HVR1.fasta` and `data/raw/ATP8.fasta` to emit their corresponding FASTA, PHYLIP, and NEXUS alignments. Do not combine non-homologous fragments merely to increase sample size.

## Outputs

| Area | Key output |
| --- | --- |
| Acquisition | `data/raw/ncbi_all_sequences.fasta`, `data/metadata/ncbi_metadata.csv`, provenance JSON |
| QC/authentication audit | `results/qc/qc_findings.csv`, `authentication_audit_scores.csv` |
| Alignment/variants | `results/alignments/concatenated.{fasta,phy,nex}`, `variant_table.csv` |
| Population descriptions | `results/haplotypes/haplotype_frequencies.csv`, `results/diversity/` |
| Phylogeny/stability | `results/phylogeny/tool_status.json`, `placement_stability.csv` |
| Geography/protein | reserved, explicitly empty tables until cited coordinates and curated ATP8 inputs exist |
| Report | `reports/report.{md,html,pdf}`, source table, software versions, and `results/run_manifest.json` |

The historical `concatenated` basename is retained for compatibility, but it contains a single whole-mitogenome alignment, not concatenated loci. The self-contained HTML report is the primary human-readable deliverable. `results/output_inventory.csv` supplies byte sizes and SHA-256 checksums for generated scientific outputs.

The built-in PDF is a compact archival report. Use the HTML report with a reviewed renderer if a journal-specific PDF layout is required.

## Scientific guardrails

- NCBI annotations are preserved at accession level; manually supplied locality, age, and literature data must be cited in the specimen override table.
- The QC authentication score is an archive/sequence consistency audit. Raw-read terminal damage, library chemistry, and independent replication are needed for molecular ancient-DNA authentication.
- Tajima's D, FST, Mantel tests, calibrated BEAST dating, and topology comparisons are withheld unless their inputs meet stated sample-size, locus, and calibration requirements.
- ATP8 translation is only performed from curated coding-region inputs; no phenotype inference is automated.
- IQ-TREE runs use the configured random seed, and inference is gated on a completed MAFFT alignment plus the configured minimum number of parsimony-informative sites.
- Pairwise distance tables include canonical overlap counts; pairs below `min_pairwise_overlap` are explicitly marked.

## Test

The core verification suite needs no third-party test runner:

```powershell
python -m unittest discover -s tests -v
```

See [workflow documentation](docs/workflow.md) and [configuration documentation](docs/configuration.md).
