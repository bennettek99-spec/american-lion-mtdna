# Configuration

`config/pipeline.yaml` is the sole location for taxa, locus labels, NCBI settings, thresholds, and executable names. It is kept separate from code so a future extinct-felid module can use the same package with a different configuration.

## Taxa

Each `comparison_taxa` entry has a `label` (the group name used everywhere downstream) and either:

- `accessions:` — a pinned list of GenBank accession.versions, fetched directly. Use this for comparison sets so a rerun analyses the same genomes. The shipped config pins every published cave-lion mitogenome from Salis et al. (2022, doi:10.1111/mec.16267) and Barnett et al. (2016), plus the NCBI RefSeq mitogenome for each living *Panthera* species.
- `organism:` plus optional `query_suffix` and `max_records` — a live E-utilities query. The focal American-lion set uses this so new deposits are picked up; the IDs a query returned are written to `data/metadata/acquisition_provenance.json`.

## NCBI

`project.ncbi.email` is optional but recommended for `--mode acquire`; it is not committed as a personal value. An `NCBI_API_KEY` environment variable (name configurable via `api_key_env`) raises the request rate. Records are fetched in batches of 50 and the raw GenBank XML is kept under `data/raw/genbank/`.

## Analyses

- `random_seed` and `threads: 1` make IQ-TREE reruns byte-identical. Raising `threads` speeds inference but can change floating-point search paths.
- `min_informative_sites` gates tree inference; `min_pairwise_overlap` marks distance pairs and excludes inadequately overlapping pairs from diversity means.
- `outgroup_groups` lists taxon groups used to root the *displayed* tree. If together they are not a clade, the first group that is becomes the root, and the figure caption says so. Inference itself is unrooted.
- `sliding_window` sets `window` and `step` (alignment columns) and an optional `reference_accession` whose coordinates and gene annotations label the x axis. It defaults to the first circular American-lion mitogenome.
- `protein_reference_accession` (optional) sets the top row of the ATP8 protein figure; it defaults to the sliding-window reference.

## External tools

`external_tools` entries may be a single path or a list. Each entry is tried as an absolute path, then relative to the module directory, then on `PATH`; standard names (`mafft`; `iqtree2`, `iqtree3`, `iqtree`) are tried last. The resolved path and how it was found are recorded in `results/run_manifest.json`.

## Metadata overrides

Copy `config/specimen_overrides.example.csv` to `config/specimen_overrides.csv` to correct or add archive metadata by accession. Only `specimen_id`, `locality`, `latitude`, `longitude`, and `radiocarbon_age_yr_bp` are overridable, and every row must name its source in `publication`; uncited rows are skipped with a warning. Each changed field is logged with its archive value and citation in `results/qc/metadata_overrides.csv`.
