import tempfile
import unittest
from pathlib import Path

from animal_aadr.analysis import pairwise_distance, pairwise_metrics, variant_rows, write_alignment_formats
from animal_aadr.cli import demo_records
from animal_aadr.io import read_fasta
from animal_aadr.models import SequenceRecord
from animal_aadr.qc import run_qc


class CoreTests(unittest.TestCase):
    def test_pairwise_distance_ignores_gaps(self):
        """Only comparable canonical bases contribute to p-distance."""
        self.assertEqual(pairwise_distance("ACG-T", "ATGAT"), 0.25)

    def test_transversion_distance_uses_all_comparable_sites(self):
        metrics = pairwise_metrics("ACGT", "GAGT")
        self.assertEqual(metrics["comparable_sites"], 4)
        self.assertEqual(metrics["transitions"], 1)
        self.assertEqual(metrics["transversions"], 1)
        self.assertEqual(metrics["transversion_p_distance"], 0.25)

    def test_parsimony_informative_requires_repeated_alleles(self):
        records = [SequenceRecord(f"s{i}", "x", base, taxon_group="x")
                   for i, base in enumerate(("A", "A", "G", "T"), 1)]
        self.assertFalse(variant_rows(records)[0]["parsimony_informative"])

    def test_demo_variants_and_qc_are_deterministic(self):
        records = demo_records()
        self.assertGreater(len(variant_rows(records)), 0)
        self.assertEqual(len(run_qc(records)), len(records))

    def test_full_accessions_survive_alignment_exports(self):
        records = [SequenceRecord("NC_028302.1", "Panthera leo", "ACGT", taxon_group="lion"),
                   SequenceRecord("NC_018053.1", "Panthera leo persica", "ACGA", taxon_group="lion")]
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "alignment"
            write_alignment_formats(records, output)
            self.assertIn("NC_028302.1", output.with_suffix(".phy").read_text(encoding="utf-8"))
            self.assertEqual([record.accession for record in read_fasta(output.with_suffix(".fasta"))],
                             ["NC_028302.1", "NC_018053.1"])


if __name__ == "__main__":
    unittest.main()
