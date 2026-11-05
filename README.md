# American Lion Ancient mtDNA Reanalysis

A reproducible, conservative reanalysis workflow for published mitochondrial genomes from *Panthera atrox*, compared against every published cave-lion mitogenome and the living *Panthera*. The project is an Animal AADR module: inputs, taxonomy, loci, and methods are configured rather than hard-coded, and every reported number is traceable to a run product.

```bash
cd american_lion_mtDNA
pip install -r requirements.txt   # plus MAFFT and IQ-TREE 2 for the full analysis
python run_pipeline.py --mode acquire
```

See [the module README](american_lion_mtDNA/README.md) for installation on each platform, outputs, and scientific guardrails, and the [changelog](american_lion_mtDNA/CHANGELOG.md) for what changed in 0.3.0.
