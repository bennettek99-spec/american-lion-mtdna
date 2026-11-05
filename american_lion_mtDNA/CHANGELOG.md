# Changelog

## 0.3.0

### Fixed
- **MAFFT/IQ-TREE were never found on Linux or macOS.** The config pointed only at Windows `.bat`/`.exe` paths, so the pipeline silently fell back to right-padded "alignments" (16,981 of 17,085 columns variable) while the report still showed a green "RUN COMPLETED" badge. Tools are now resolved across configured paths and standard `PATH` names, and the report verdict reflects the real tool status.
- **Locality was blank for every record.** NCBI replaced `/country` with `/geo_loc_name` in 2024. Metadata now comes from the `source` feature only; previously qualifiers from every feature were merged, so whole mitogenomes were labelled `gene=CYTB`.
- Publication strings now cite the published reference (authors, title, journal, PMID) instead of the first reference, which was sometimes the depositor's "Direct Submission".
- `config/specimen_overrides.csv` was documented but never read; cited overrides are now applied and audited.
- The standalone compiled report and field guide hard-coded numbers from one historical run (model, alignment length, variable columns, comparator accessions). They now read `results/key_results.json`.
- Python 3.10/3.11 compatibility: no f-strings with nested same-type quotes.

### Corrected scientific claims
- "All 11 American-lion mitogenomes are distinct haplotypes (h = 1.0)" was an artefact of counting gaps and `N`s as differences. Over the 15,779 sites every genome covers there are **8** haplotypes (h = 0.927).
- Voucher **KU 38992** is cited by two accessions (OK513015.1, OK512988.1) that are identical at all 16,552 shared sites; OK513020.1 (no voucher) is identical to both. Diversity is now also reported with one record per voucher.

### Added
- Pinned comparison set: 30 published cave-lion mitogenomes (including Beringian lions from Alaska and Yukon) and RefSeq mitogenomes for six living *Panthera*, replacing "newest two records" queries that returned the most incomplete cave-lion genomes.
- Batch E-utilities fetching (about 8 s for 54 records) with the raw GenBank XML kept for audit.
- New analyses: complete-deletion haplotypes, group dxy/Da, near-identical pairs, minimum spanning network, sliding-window diversity on the gene map, and a CDS translation check against GenBank.
- New figures: phylogram and cladogram, bootstrap support, Natural Earth map, haplotype network, sliding windows, distance heatmap, ATP8 protein grid, and sequence completeness. Figure colours are validated for colour-vision deficiency.
- Display rooting on the configured outgroup, with a caption stating whether the outgroup was a clade.
- `results/key_results.json`, MAFFT/IQ-TREE versions in `software_versions.json`, and resolved tool paths in the manifest.
- 23 new tests (28 total), including an end-to-end demo run, and GitHub Actions CI with and without MAFFT/IQ-TREE.

### Changed
- `requirements.txt` now lists only what the pipeline imports (PyYAML). Report-builder dependencies moved to `requirements-reports.txt` and the `reports` extra.
