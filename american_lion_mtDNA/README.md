# American lion (*Panthera atrox*) ancient mtDNA reanalysis

This is an Animal AADR-compatible module for reproducible reanalysis of publicly available mitochondrial sequences. It deliberately separates archive retrieval, QC, descriptive sequence summaries, optional inference tools, and interpretation. It does **not** manufacture results when required inputs or scientific assumptions are absent, and its report says so in a verdict badge (`COMPLETE`, `PARTIAL`, `DEGRADED`, or `DEMO`).

## Install

The pipeline needs Python 3.10+ and PyYAML; everything else is the standard library.

macOS / Linux:

```bash
cd american_lion_mtDNA
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell):

```powershell
cd american_lion_mtDNA
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**MAFFT** and **IQ-TREE 2** provide the inferred alignment and the maximum-likelihood tree. Install them with your package manager (`sudo apt-get install mafft iqtree`, `brew install mafft iqtree`, or `conda install -c bioconda mafft iqtree`), or unpack the Windows builds under `tools/` as configured. Tools are found by trying each configured path, then standard names on `PATH` (`mafft`; `iqtree2`, `iqtree3`, `iqtree`), and the choice is recorded in `results/run_manifest.json`. Without MAFFT the run is marked `DEGRADED` and no tree is inferred.

The standalone PDF/DOCX builders in `scripts/` need `pip install -r requirements-reports.txt`.

## Run

Prove the installation without biological data (outputs go to `demo_output/` and never touch production files):

```bash
python run_pipeline.py --mode demo
```

Retrieve the archive from NCBI and run everything (about 2 minutes with MAFFT and IQ-TREE installed):

```bash
python run_pipeline.py --mode acquire
```

Re-run the analysis on already staged data without contacting NCBI:

```bash
python run_pipeline.py --mode analyse
```

Optionally set `project.ncbi.email` in `config/pipeline.yaml` and an `NCBI_API_KEY` environment variable for faster, identified E-utilities access.

## What the run produces

| Area | Key output |
| --- | --- |
| Acquisition | `data/raw/ncbi_all_sequences.fasta`, raw GenBank XML under `data/raw/genbank/`, `data/metadata/ncbi_metadata.csv`, `genbank_features.json`, provenance JSON |
| QC | `results/qc/qc_findings.csv` (incl. shared specimen vouchers), `authentication_audit_scores.csv`, `metadata_overrides.csv` |
| Alignment and variants | `results/alignments/concatenated.{fasta,phy,nex}`, `variant_table.csv`, per-locus HVR1/ATP8 alignments |
| Diversity | `results/diversity/diversity_summary.csv` (pairwise and complete deletion, plus a one-record-per-voucher sensitivity row), `group_divergence.csv` (dxy, Nei's Da), `near_identical_pairs.csv`, `sliding_window.csv`, `pairwise_distances.csv` |
| Haplotypes | `results/haplotypes/haplotypes_complete_deletion.csv`, `haplotype_network.json` (minimum spanning network) |
| Phylogeny | IQ-TREE outputs, `american_lion_ml.display_rooted.nwk`, `tool_status.json` |
| Proteins | `results/amino_acids/cds_translation_check.csv` (every CDS vs GenBank `/translation`), `atp8_translation.csv` |
| Figures | `figures/*.svg`: tree (phylogram and cladogram), bootstrap support, map, haplotype network, sliding-window diversity with gene map, distance heatmap, ATP8 protein grid, sequence completeness |
| Report | `reports/report.{html,md,pdf}`; `results/key_results.json` holds every headline number for downstream documents |
| Reproducibility | `results/run_manifest.json`, `software_versions.json` (incl. MAFFT/IQ-TREE), `output_inventory.csv` (SHA-256 of every output) |

The historical `concatenated` basename is retained for compatibility; it contains a single whole-mitogenome alignment, not concatenated loci.

## Scientific guardrails

- Comparison genomes are **pinned by accession** in `config/pipeline.yaml`, so reruns analyse the same data. The focal American-lion set is a live query, and its returned IDs are recorded in the provenance file.
- NCBI annotations come from each record's `source` feature only (`/geo_loc_name`, falling back to the pre-2024 `/country`). Manual locality, age, or coordinate corrections go in `config/specimen_overrides.csv` (see the `.example`), and every row must cite a source or it is skipped.
- Haplotypes and diversity are reported under both **pairwise deletion** and **complete deletion**, so a gap or `N` can never inflate the haplotype count unnoticed.
- Accessions that share a specimen voucher are flagged as possible duplicate individuals, and diversity is recomputed with one record per voucher.
- The QC authentication score is an archive/sequence consistency audit. Raw-read terminal damage, library chemistry, and independent replication are needed for molecular ancient-DNA authentication.
- Tajima's D, FST, Mantel tests, calibrated BEAST dating, and phenotype inference are withheld unless their inputs meet stated requirements. Protein translations are consistency checks against GenBank, never phenotype predictions.
- IQ-TREE runs use the configured seed on a single thread; two runs produce byte-identical consensus trees. The displayed tree is rooted on the configured outgroup only if it forms a clade, and the figure states which rooting was used.

## Test

```bash
python -m unittest discover -s tests -v
```

The suite covers acquisition parsing, QC, haplotypes, divergence, translation, tree rooting, the report verdict, and an end-to-end demo run, with or without MAFFT/IQ-TREE installed. GitHub Actions runs it on Python 3.10, 3.12, and 3.13, and once more with MAFFT and IQ-TREE installed.

See [workflow documentation](docs/workflow.md), [configuration documentation](docs/configuration.md), and the [changelog](CHANGELOG.md).
