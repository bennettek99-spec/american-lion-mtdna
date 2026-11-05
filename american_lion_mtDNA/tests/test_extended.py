"""Regression tests for acquisition parsing, QC, haplotypes, divergence, translation, trees, figures, and reports.

Standard library only; external tools are optional and their absence is exercised.
"""
import logging
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from animal_aadr.acquisition import apply_specimen_overrides, format_reference, parse_gbseq
from animal_aadr.analysis import complete_deletion_haplotypes, diversity_rows, haplotype_rows
from animal_aadr.cli import execute
from animal_aadr.configuration import DEFAULT_CONFIG
from animal_aadr.extended import (cds_translation_rows, group_divergence_rows, minimum_spanning_network,
                                  near_identical_pairs, protein_alignment_rows, sliding_window_rows, translate,
                                  translate_feature)
from animal_aadr.figures import clade_support, parse_newick, reroot, root_for_display, tree_leaves
from animal_aadr.full_report import verdict
from animal_aadr.io import ensure_layout
from animal_aadr.models import SequenceRecord
from animal_aadr.qc import one_record_per_voucher, run_qc
from animal_aadr.tools import resolve_tool

# A trimmed GenBank XML record in the shape NCBI returns: a source feature with
# /geo_loc_name (not /country), a later CDS whose qualifiers must not leak into
# record metadata, a published reference, and a "Direct Submission" reference.
GBSEQ = """<GBSet><GBSeq>
<GBSeq_locus>TEST1</GBSeq_locus><GBSeq_topology>circular</GBSeq_topology>
<GBSeq_definition>Panthera leo atrox voucher X1 mitochondrion, complete genome</GBSeq_definition>
<GBSeq_accession-version>TEST1.1</GBSeq_accession-version><GBSeq_organism>Panthera leo atrox</GBSeq_organism>
<GBSeq_references>
 <GBReference><GBReference_authors><GBAuthor>Salis,A.T.</GBAuthor><GBAuthor>Bray,S.C.E.</GBAuthor><GBAuthor>Lee,M.S.Y.</GBAuthor><GBAuthor>Cooper,A.</GBAuthor></GBReference_authors>
  <GBReference_title>Lions and brown bears colonised North America</GBReference_title><GBReference_journal>Mol Ecol (2021) In press</GBReference_journal><GBReference_pubmed>34748674</GBReference_pubmed></GBReference>
 <GBReference><GBReference_authors><GBAuthor>Salis,A.T.</GBAuthor></GBReference_authors><GBReference_title>Direct Submission</GBReference_title><GBReference_journal>Submitted (14-OCT-2021)</GBReference_journal></GBReference>
</GBSeq_references>
<GBSeq_feature-table>
 <GBFeature><GBFeature_key>source</GBFeature_key><GBFeature_location>1..18</GBFeature_location>
  <GBFeature_intervals><GBInterval><GBInterval_from>1</GBInterval_from><GBInterval_to>18</GBInterval_to></GBInterval></GBFeature_intervals>
  <GBFeature_quals><GBQualifier><GBQualifier_name>specimen_voucher</GBQualifier_name><GBQualifier_value>KU 38992</GBQualifier_value></GBQualifier>
  <GBQualifier><GBQualifier_name>geo_loc_name</GBQualifier_name><GBQualifier_value>USA: Natural Trap Cave, Wyoming</GBQualifier_value></GBQualifier>
  <GBQualifier><GBQualifier_name>lat_lon</GBQualifier_name><GBQualifier_value>44.97 N 108.19 W</GBQualifier_value></GBQualifier></GBFeature_quals></GBFeature>
 <GBFeature><GBFeature_key>CDS</GBFeature_key><GBFeature_location>4..15</GBFeature_location>
  <GBFeature_intervals><GBInterval><GBInterval_from>4</GBInterval_from><GBInterval_to>15</GBInterval_to></GBInterval></GBFeature_intervals>
  <GBFeature_quals><GBQualifier><GBQualifier_name>gene</GBQualifier_name><GBQualifier_value>ATP8</GBQualifier_value></GBQualifier>
  <GBQualifier><GBQualifier_name>codon_start</GBQualifier_name><GBQualifier_value>1</GBQualifier_value></GBQualifier>
  <GBQualifier><GBQualifier_name>transl_table</GBQualifier_name><GBQualifier_value>2</GBQualifier_value></GBQualifier>
  <GBQualifier><GBQualifier_name>country</GBQualifier_name><GBQualifier_value>WRONG</GBQualifier_value></GBQualifier>
  <GBQualifier><GBQualifier_name>translation</GBQualifier_name><GBQualifier_value>MKW</GBQualifier_value></GBQualifier></GBFeature_quals></GBFeature>
</GBSeq_feature-table>
<GBSeq_sequence>cccataaaatgataaccc</GBSeq_sequence>
</GBSeq></GBSet>"""


def rec(accession, sequence, group="american_lion", specimen="", locality="", latitude=""):
    return SequenceRecord(accession, "x", sequence, specimen_id=specimen, locality=locality, latitude=latitude, taxon_group=group)


class AcquisitionParsingTests(unittest.TestCase):
    def setUp(self):
        self.gb = ET.fromstring(GBSEQ).find("GBSeq")
        self.record, self.features = parse_gbseq(self.gb, "american_lion")

    def test_geo_loc_name_is_read_from_the_source_feature(self):
        self.assertEqual(self.record.locality, "USA: Natural Trap Cave, Wyoming")
        self.assertEqual((self.record.latitude, self.record.longitude), ("44.97", "-108.19"))
        self.assertEqual(self.record.specimen_id, "KU 38992")
        self.assertEqual(self.record.topology, "circular")

    def test_feature_qualifiers_do_not_leak_into_record_metadata(self):
        self.assertNotEqual(self.record.locality, "WRONG")

    def test_publication_skips_direct_submission(self):
        citation, pubmed = format_reference(self.gb)
        self.assertIn("Lions and brown bears", citation)
        self.assertIn("et al.", citation)
        self.assertEqual(pubmed, "34748674")
        self.assertEqual(self.record.pubmed, "34748674")

    def test_cds_translation_reproduces_genbank(self):
        rows = cds_translation_rows([self.record], {self.record.accession: {"features": self.features}})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["protein"], "MKW")
        self.assertTrue(rows[0]["matches_genbank_translation"])


class TranslationTests(unittest.TestCase):
    def test_vertebrate_mitochondrial_code(self):
        # AGA/AGG are stops, ATA is Met, TGA is Trp under NCBI table 2.
        self.assertEqual(translate("ATAAGATGAAGG"), "M*W*")
        self.assertEqual(translate("ATANNNTGA"), "MXW")

    def test_partial_fragment_uses_codon_start_and_no_forced_methionine(self):
        feature = {"intervals": [[1, 10]], "strand": "+", "codon_start": 2, "transl_table": 2, "location": "<1..>10"}
        self.assertEqual(translate_feature("GATTAAAATG", feature), "IKM")

    def test_alternative_start_codon_becomes_methionine_at_complete_5prime_end(self):
        feature = {"intervals": [[1, 6]], "strand": "+", "codon_start": 1, "transl_table": 2, "location": "1..6"}
        self.assertEqual(translate_feature("ATTAAA", feature), "MK")

    def test_minus_strand_feature(self):
        feature = {"intervals": [[1, 6]], "strand": "-", "codon_start": 1, "transl_table": 2, "location": "complement(1..6)"}
        self.assertEqual(translate_feature("TTTCAT", feature), "MK")

    def test_fragment_is_placed_at_best_offset(self):
        rows = [{"accession": "full", "taxon_group": "a", "gene": "ATP8", "protein": "MPQLDTSTW"},
                {"accession": "frag", "taxon_group": "a", "gene": "ATP8", "protein": "LDTSAW"}]
        placed = {row["accession"]: row for row in protein_alignment_rows(rows, "ATP8")}
        self.assertEqual(placed["frag"]["offset"], 3)
        self.assertEqual(placed["frag"]["differences_from_reference"], "T8A")


class QualityControlTests(unittest.TestCase):
    def test_shared_voucher_is_flagged_and_collapsed(self):
        records = [rec("A", "ACGTNACGT", specimen="KU 38992"), rec("B", "ACGTAACGT", specimen="ku38992"), rec("C", "ACGTAACGA", specimen="KU 1")]
        specimen = [finding for finding in run_qc(records) if finding.category == "specimen"]
        self.assertEqual(sorted(finding.accession for finding in specimen), ["A", "B"])
        kept = [record.accession for record in one_record_per_voucher(records)]
        self.assertEqual(kept, ["B", "C"])  # B has more called bases than A

    def test_cited_overrides_apply_and_uncited_rows_are_skipped(self):
        records = [rec("A", "ACGT", locality="old"), rec("B", "ACGT", locality="old")]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "overrides.csv"
            path.write_text("# comment\naccession,locality,publication\nA,new place,Doe 2020\nB,uncited place,\n", encoding="utf-8")
            updated, audit = apply_specimen_overrides(records, path, logging.getLogger("test"))
        self.assertEqual([record.locality for record in updated], ["new place", "old"])
        self.assertEqual(audit[0]["citation"], "Doe 2020")


class HaplotypeTests(unittest.TestCase):
    def setUp(self):
        # A and B differ only where B has missing data; C differs at a covered site.
        self.records = [rec("A", "ACGTACGT"), rec("B", "ACGNACG-"), rec("C", "ACTTACGT"), rec("D", "ACGTACGT", group="other")]

    def test_complete_deletion_removes_missing_data_artefacts(self):
        keys, columns = complete_deletion_haplotypes([r for r in self.records if r.taxon_group == "american_lion"])
        self.assertEqual(columns, [0, 1, 2, 4, 5, 6])
        self.assertEqual(keys["A"], keys["B"])
        exact = haplotype_rows(self.records)
        complete = haplotype_rows(self.records, method="complete_deletion")
        self.assertEqual((len(exact), len(complete)), (3, 2))

    def test_diversity_reports_both_missing_data_treatments(self):
        row = diversity_rows(self.records)[0]
        self.assertEqual(row["n_haplotypes"], 3)
        self.assertEqual(row["n_haplotypes_complete_deletion"], 2)
        self.assertEqual(row["complete_deletion_sites"], 6)
        self.assertEqual(row["segregating_sites_complete_deletion"], 1)

    def test_near_identical_pairs(self):
        pairs = near_identical_pairs(self.records, max_differences=0)
        self.assertEqual([(p["accession_a"], p["accession_b"]) for p in pairs], [("A", "B")])


class DivergenceAndNetworkTests(unittest.TestCase):
    def test_net_divergence_needs_two_sequences_per_group(self):
        records = [rec("a1", "AAAAAAAAAA"), rec("a2", "AAAAAAAAAC"), rec("c1", "CCAAAAAAAA", "cave_lion"),
                   rec("c2", "CCAAAAAAAT", "cave_lion"), rec("t1", "GGGGAAAAAA", "tiger")]
        rows = {(r["group_a"], r["group_b"]): r for r in group_divergence_rows(records)}
        american_cave = rows[("american_lion", "cave_lion")]
        # Cross pairs differ at 2, 3, 3, 3 of 10 sites -> dxy 0.275; each group has pi 0.1 -> Da 0.175.
        self.assertAlmostEqual(american_cave["mean_dxy_p_distance"], 0.275)
        self.assertAlmostEqual(american_cave["net_divergence_da"], 0.175)
        self.assertEqual(rows[("american_lion", "tiger")]["net_divergence_da"], "")

    def test_minimum_spanning_network(self):
        records = [rec("a", "AAAAAA"), rec("b", "AAAAAC"), rec("c", "AAAACC"), rec("d", "AAAAAA")]
        network = minimum_spanning_network(records)
        self.assertEqual(len(network["nodes"]), 3)
        self.assertEqual(network["total_length"], 2)
        self.assertEqual(sorted(edge["differences"] for edge in network["edges"]), [1, 1])

    def test_sliding_windows_cover_the_alignment(self):
        records = [rec("a", "A" * 40), rec("b", "A" * 39 + "C"), rec("c", "C" * 40, "cave_lion")]
        rows = sliding_window_rows(records, window=10, step=10)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[-1]["american_lion_pi"], 0.1)
        self.assertEqual(rows[0]["american_lion_vs_cave_lion_dxy"], 1.0)


class TreeTests(unittest.TestCase):
    NEWICK = "(T:0.3,J:0.2,(S:0.2,((a1:0.01,a2:0.01)99:0.02,(c1:0.01,c2:0.01)100:0.02)88:0.1)95:0.05);"

    def test_clade_support_handles_unrooted_splits(self):
        self.assertEqual(clade_support(self.NEWICK, {"a1", "a2"})["support"], "99")
        self.assertTrue(clade_support(self.NEWICK, {"T", "J"})["monophyletic"])  # complement split
        self.assertFalse(clade_support(self.NEWICK, {"a1", "c1"})["monophyletic"])

    def test_reroot_keeps_leaves_and_supports(self):
        rooted = reroot(self.NEWICK, {"T"})
        self.assertEqual(sorted(tree_leaves(parse_newick(rooted))), sorted(tree_leaves(parse_newick(self.NEWICK))))
        self.assertEqual(clade_support(rooted, {"a1", "a2"})["support"], "99")
        self.assertTrue(rooted.startswith("(T:0.15,"))

    def test_rooting_note_is_honest_when_outgroups_are_not_a_clade(self):
        _, note = root_for_display(self.NEWICK, [("tiger", {"T"}), ("snow leopard", {"S"})])
        self.assertIn("do not form a clade", note)
        self.assertIn("tiger alone", note)
        _, note = root_for_display(self.NEWICK, [("tiger", {"T"}), ("jaguar", {"J"})])
        self.assertIn("Displayed rooted on tiger + jaguar", note)


class ToolAndReportTests(unittest.TestCase):
    def test_windows_only_configured_path_falls_back_to_path_names(self):
        info = resolve_tool("definitely_missing_tool", ["tools/win/x.exe"], [Path(".")])
        self.assertIsNone(info["resolved"])
        self.assertIn("PATH:definitely_missing_tool", info["tried"])

    def test_verdict_never_calls_a_fallback_alignment_complete(self):
        self.assertEqual(verdict({"mode": "demo"}, {"status": "completed"}, {"status": "completed"})[0], "warn")
        self.assertEqual(verdict({"mode": "acquire"}, {"status": "fallback", "reason": "x"}, {"status": "skipped"})[1], "DEGRADED — NO INFERRED ALIGNMENT")
        self.assertEqual(verdict({"mode": "acquire"}, {"status": "completed"}, {"status": "completed"})[1], "COMPLETE")

    def test_demo_run_end_to_end_writes_well_formed_figures_and_honest_report(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ensure_layout(root)
            logger = logging.getLogger("test-demo")
            logger.addHandler(logging.NullHandler())
            summary = execute(root, DEFAULT_CONFIG, "demo", logger, project_root=root)
            self.assertEqual(summary["records"], 4)
            for svg in (root / "figures").glob("*.svg"):
                ET.parse(svg)  # raises if any figure is malformed XML
            html = (root / "reports/report.html").read_text(encoding="utf-8")
            self.assertIn("DEMO — SYNTHETIC DATA", html)
            self.assertTrue((root / "results/key_results.json").exists())


if __name__ == "__main__":
    unittest.main()
