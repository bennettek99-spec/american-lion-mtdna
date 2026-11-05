# Workflow

```mermaid
flowchart LR
    A[NCBI GenBank E-utilities<br/>pinned + queried accessions] --> B[raw XML, FASTA,<br/>source-feature metadata]
    O[cited specimen overrides] --> B
    B --> C[QC: ambiguity, vouchers,<br/>metadata, duplicates]
    B --> D[whole mitogenomes + separate HVR1/ATP8 loci]
    D --> E[MAFFT alignment<br/>FASTA PHYLIP NEXUS]
    E --> F[variants, diversity<br/>pairwise + complete deletion]
    E --> G[group divergence, haplotype network,<br/>sliding windows]
    E --> T[IQ-TREE ModelFinder + UFBoot]
    B --> P[CDS translation check, ATP8 proteins]
    C --> R[figures, report, key_results.json]
    F --> R
    G --> R
    T --> R
    P --> R
```

Each stage writes an inspectable intermediate. Inference stages record a reason when they cannot validly run rather than filling output with placeholders.

Production runs clear only their known generated products before starting, preventing a failed optional stage from inheriting a stale success artifact. FASTA, alignment membership/width, external expected outputs, and input identity are validated. Demo mode writes to a separate `demo_output/` tree.

## Module coverage

1. NCBI retrieval and accession provenance.
2. Ambiguity, duplication, length, metadata, and orientation-hint QC.
3. Alignment export in three interoperable formats.
4. Variant table and informative-site flags.
5. Haplotype identifiers, frequency, diversity, and pairwise distances.
6. Optional external-tool ML status; explicit Bayesian/NJ/MP handoffs.
7. Dataset-specific placement-stability register.
8. Coordinates table reserved for cited geographic data.
9. Conservative sequence/metadata authentication audit.
10. ATP8 output reservation for curated coding input.
11. Cross-taxon pairwise distance table.
12. Underpowered statistics are withheld and labelled.
13. Dependency-free SVG overview figures.
14. Markdown and HTML reports with limitation text.
15. Versioned config, deterministic seed, hashed run manifest/output inventory, and a one-command entry point.
16. Standard-library regression tests for distances, site classification, identifier preservation, and demo behavior.
17. Shared-voucher detection and a one-record-per-voucher diversity sensitivity row.
18. Complete-deletion haplotypes and diversity alongside pairwise deletion.
19. Between-group dxy and Nei's net divergence (Da).
20. Minimum spanning haplotype network with equal-length alternative links.
21. Sliding-window diversity and divergence mapped to archive gene annotations.
22. Translation of every annotated CDS under NCBI table 2, checked against GenBank `/translation`.
23. Display-only outgroup rooting that states exactly which rooting was possible.
24. `results/key_results.json`: every headline number for downstream documents, so nothing is hard-coded.
