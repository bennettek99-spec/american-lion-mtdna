# Configuration

`config/pipeline.yaml` is the sole location for taxa, locus labels, NCBI settings, thresholds, and executable names. It is deliberately kept separate from code so a future extinct-felid module can use the same package with a different configuration.

`project.ncbi.email` is required only for `--mode acquire`; it is not committed as a personal value. An optional `NCBI_API_KEY` environment variable may be used by a deployment-specific acquisition wrapper.

`project.analyses.random_seed` and the default single inference thread make IQ-TREE reruns deterministic for this small dataset. Raising `threads` may improve speed but can change floating-point search paths. `min_informative_sites` gates tree inference, while `min_pairwise_overlap` marks distance pairs and excludes inadequately overlapping focal pairs from the diversity mean.

`config/specimen_overrides.example.csv` documents optional metadata reconciliation. Each non-archive field must be traceable to a source; do not replace GenBank metadata without preserving the accession and citation.
