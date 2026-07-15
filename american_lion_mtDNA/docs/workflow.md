# Workflow

```mermaid
flowchart LR
    A[NCBI GenBank E-utilities] --> B[raw FASTA + accession metadata]
    B --> C[QC and audit flags]
    B --> D[Curated homologous loci]
    D --> E[FASTA PHYLIP NEXUS]
    E --> F[Variants diversity haplotypes]
    E --> G[MAFFT IQ-TREE BEAST optional]
    C --> H[Confidence audit]
    F --> I[Figures and reports]
    G --> I
    H --> I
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
