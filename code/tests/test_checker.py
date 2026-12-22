#!/usr/bin/env python3
"""Unit and integration tests for checker.py, stats_lib.py, and example_record.py."""
from __future__ import annotations

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import checker
import example_record
import stats_lib


class TestCheckerRules(unittest.TestCase):
    def test_elements_constant(self):
        self.assertEqual(checker.ELEMENTS, ["P0", "P1", "T1", "T2", "T3", "T4", "P3", "P4", "R"])

    def test_p0_full_met(self):
        self.assertEqual(checker.grade_element("P0", {"P0": {"space_size_stated": True}}, record_completeness="full"), "met")

    def test_p0_full_not_met(self):
        self.assertEqual(checker.grade_element("P0", {"P0": {"space_size_stated": False}}, record_completeness="full"), "not_met")

    def test_p0_partial_open(self):
        self.assertEqual(checker.grade_element("P0", {"P0": {"space_size_stated": False}}, record_completeness="partial"), "open")

    def test_p0_partial_met_if_stated(self):
        self.assertEqual(checker.grade_element("P0", {"P0": {"space_size_stated": True}}, record_completeness="partial"), "met")

    def test_p1_committed(self):
        self.assertEqual(checker.grade_element("P1", {"P1": {"selection": "committed"}}), "met")

    def test_p1_uncommitted_ranking_main_vs_strict(self):
        facts = {"P1": {"selection": "uncommitted_ranking"}}
        self.assertEqual(checker.grade_element("P1", facts, stricter_text=False), "not_met")
        self.assertEqual(checker.grade_element("P1", facts, stricter_text=True), "open")

    def test_p1_non_ranking_strict_still_not_met(self):
        facts = {"P1": {"selection": "non_ranking"}}
        self.assertEqual(checker.grade_element("P1", facts, stricter_text=False), "not_met")
        self.assertEqual(checker.grade_element("P1", facts, stricter_text=True), "not_met")

    def test_p1_partial_open(self):
        self.assertEqual(checker.grade_element("P1", {"P1": {"selection": "not_described"}}, record_completeness="partial"), "open")

    def test_p1_validation_na(self):
        self.assertEqual(checker.grade_element("P1", {"P1": {"selection": "not_described"}}, record_type="validation"), "not_applicable")

    def test_validation_p0_t2_t3_na(self):
        for el in ("P0", "P1", "T2", "T3"):
            self.assertEqual(checker.grade_element(el, {}, record_type="validation"), "not_applicable")

    def test_tier_met_prior_threshold(self):
        facts = {"T1": {"applicable": True, "has_prior_threshold": True, "measured_in_text_or_table": True, "reported_against_threshold": True}}
        self.assertEqual(checker.grade_element("T1", facts), "met")

    def test_tier_partly_met_no_prior(self):
        facts = {"T1": {"applicable": True, "has_prior_threshold": False, "measured_in_text_or_table": True}}
        self.assertEqual(checker.grade_element("T1", facts), "partly_met")

    def test_tier_figure_only_main_vs_strict(self):
        facts = {"T2": {"applicable": True, "has_prior_threshold": False, "measured_in_text_or_table": False, "measured_in_figure_only": True}}
        self.assertEqual(checker.grade_element("T2", facts, record_completeness="partial", stricter_text=False), "partly_met")
        self.assertEqual(checker.grade_element("T2", facts, record_completeness="partial", stricter_text=True), "open")
        self.assertEqual(checker.grade_element("T2", facts, record_completeness="full", stricter_text=False), "partly_met")
        self.assertEqual(checker.grade_element("T2", facts, record_completeness="full", stricter_text=True), "not_met")

    def test_tier_na_main_vs_strict_discovery(self):
        facts = {"T2": {"applicable": False}}
        self.assertEqual(checker.grade_element("T2", facts, record_type="discovery", stricter_text=False), "not_applicable")
        self.assertEqual(checker.grade_element("T2", facts, record_type="discovery", stricter_text=True), "partly_met")

    def test_p3_rules(self):
        self.assertEqual(checker.grade_element("P3", {"P3": {"falsifier_named_before": True}}), "met")
        self.assertEqual(checker.grade_element("P3", {"P3": {"falsifier_named_before": False}}, record_completeness="full"), "not_met")
        self.assertEqual(checker.grade_element("P3", {"P3": {"falsifier_named_before": False}}, record_completeness="partial"), "open")

    def test_p4_rules(self):
        self.assertEqual(checker.grade_element("P4", {"P4": {"reporting": "all"}}), "met")
        self.assertEqual(checker.grade_element("P4", {"P4": {"reporting": "declared_exclusions"}}), "partly_met")
        self.assertEqual(checker.grade_element("P4", {"P4": {"reporting": "declared_exclusions_with_results"}}, stricter_text=False), "met")
        self.assertEqual(checker.grade_element("P4", {"P4": {"reporting": "declared_exclusions_with_results"}}, stricter_text=True), "partly_met")
        self.assertEqual(checker.grade_element("P4", {"P4": {"reporting": "missing"}}, record_completeness="full"), "not_met")
        self.assertEqual(checker.grade_element("P4", {"P4": {"reporting": "open"}}, record_completeness="partial"), "open")

    def test_r_rules_main_vs_strict(self):
        self.assertEqual(checker.grade_element("R", {"R": {"public_before": True}}), "met")
        self.assertEqual(checker.grade_element("R", {"R": {"committed_before_public_after": True}}), "partly_met")
        self.assertEqual(checker.grade_element("R", {"R": {}}, record_completeness="full"), "not_met")
        self.assertEqual(checker.grade_element("R", {"R": {}}, record_completeness="partial"), "open")
        self.assertIsNone(checker.grade_element("R", {"R": {"public_before": True}}, stricter_text=True))

    def test_post_sampling_r_sensitivity_mapping(self):
        ex = {"has_public_presynthesis_record": False, "committed_before_public_after": True, "space_size_stated": True, "selection": "non_ranking", "tiers": {}, "falsifier_named": False, "reporting": "all"}
        f_on = checker.map_sample_extraction_to_facts(ex, record_completeness="full", apply_post_sampling_rules=True)
        f_off = checker.map_sample_extraction_to_facts(ex, record_completeness="full", apply_post_sampling_rules=False)
        self.assertEqual(checker.grade_element("R", f_on), "partly_met")
        self.assertEqual(checker.grade_element("R", f_off), "not_met")

    def test_full_record_vepa_like(self):
        facts = {
            "record_completeness": "full",
            "record_type": "validation",
            "T1": {"applicable": True, "has_prior_threshold": True, "measured_in_text_or_table": True},
            "T4": {"applicable": True, "has_prior_threshold": True, "measured_in_text_or_table": True},
            "P3": {"falsifier_named_before": True},
            "P4": {"reporting": "declared_exclusions_with_results"},
            "R": {"committed_before_public_after": True},
        }
        m_main = checker.grade_record(facts, stricter_text=False)
        m_strict = checker.grade_record(facts, stricter_text=True)
        self.assertEqual(m_main, {
            "P0": "not_applicable", "P1": "not_applicable", "T1": "met",
            "T2": "not_applicable", "T3": "not_applicable", "T4": "met",
            "P3": "met", "P4": "met", "R": "partly_met",
        })
        self.assertEqual(m_strict["P4"], "partly_met")
        self.assertIsNone(m_strict["R"])

    def test_invalid_element_raises(self):
        with self.assertRaises(ValueError):
            checker.grade_element("Z9", {})

    def test_invalid_completeness_raises(self):
        with self.assertRaises(ValueError):
            checker.grade_element("P0", {}, record_completeness="unknown")


class TestStatsLib(unittest.TestCase):
    def test_clopper_pearson_0_of_100(self):
        lo, hi = stats_lib.clopper_pearson_ci(0, 100)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.0362167, places=5)

    def test_clopper_pearson_0_of_40(self):
        lo, hi = stats_lib.clopper_pearson_ci(0, 40)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.0881167, places=4)

    def test_clopper_pearson_14_of_100(self):
        lo, hi = stats_lib.clopper_pearson_ci(14, 100)
        self.assertAlmostEqual(lo, 0.07867, places=4)
        self.assertAlmostEqual(hi, 0.22368, places=4)

    def test_clopper_pearson_all_n(self):
        lo, hi = stats_lib.clopper_pearson_ci(10, 10)
        self.assertEqual(hi, 1.0)
        self.assertAlmostEqual(lo, 0.025 ** 0.1, places=5)

    def test_kappa_and_ac1_constant(self):
        a = ["not_met"] * 100
        b = ["not_met"] * 100
        self.assertIsNone(stats_lib.cohens_kappa(a, b))
        self.assertEqual(stats_lib.gwets_ac1(a, b), 1.0)

    def test_kappa_and_ac1_disagreement(self):
        a = ["met"] * 70 + ["not_met"] * 25 + ["not_met"] * 5
        b = ["met"] * 70 + ["not_met"] * 25 + ["met"] * 5
        k = stats_lib.cohens_kappa(a, b)
        ac1 = stats_lib.gwets_ac1(a, b)
        self.assertIsNotNone(k)
        self.assertGreater(k, 0.85)
        self.assertGreater(ac1, 0.85)

    def test_fisher_exact_cycle1_and_cycle2(self):
        # Cycle 1: 13/50 vs 13/50
        p1 = stats_lib.fisher_exact_one_sided(13, 37, 13, 37, alternative="greater")
        self.assertAlmostEqual(p1, 0.59, places=2)
        # Cycle 2: 40/50 vs 4/50
        p2 = stats_lib.fisher_exact_one_sided(40, 10, 4, 46, alternative="greater")
        self.assertLess(p2, 1e-12)

    def test_spearman_rho_and_ties(self):
        self.assertAlmostEqual(stats_lib.spearman_rho([1, 2, 3, 4], [10, 20, 30, 40]), 1.0)
        self.assertAlmostEqual(stats_lib.spearman_rho([1, 2, 3, 4], [4, 3, 2, 1]), -1.0)
        self.assertTrue(math.isnan(stats_lib.spearman_rho([1, 1, 1], [1, 2, 3])))

    def test_rank_permutation_exact(self):
        rho, p, mode = stats_lib.rank_permutation_pvalue([1, 2, 3, 4], [1, 2, 3, 4])
        self.assertEqual(mode, "exact")
        self.assertAlmostEqual(rho, 1.0)
        self.assertAlmostEqual(p, 1.0 / 24.0)

    def test_binomial_sign_test(self):
        # 11 of 13 positive -> paper reports p = 0.011
        p = stats_lib.binomial_sign_test_one_sided(11, 13)
        self.assertAlmostEqual(p, 0.01123, places=4)

    def test_mann_whitney_u(self):
        u, p = stats_lib.mann_whitney_u_one_sided([10, 11, 12, 13, 14], [1, 2, 3, 4, 5], alternative="greater")
        self.assertEqual(u, 25.0)
        self.assertLess(p, 0.01)

    def test_exact_placement_mancilla(self):
        # Appendix / Section 7: ranks 1, 7, 15 out of 16
        res = stats_lib.exact_placement_test(16, [1, 7, 15])
        self.assertEqual(res["total_placements"], 560)
        self.assertAlmostEqual(res["concordance"], 0.56, places=2)
        self.assertAlmostEqual(res["p_exact"], 0.40, places=2)
        self.assertEqual(res["top_half_successes"], 2)
        self.assertEqual(res["bottom_half_successes"], 1)


class TestExampleRecord(unittest.TestCase):
    def test_without_exclusions_count(self):
        res = example_record.compute_example_record(set())
        self.assertEqual(res["total_all"], 462)
        self.assertEqual(res["space_size"], 462)

    def test_first_row_radii_exact(self):
        res = example_record.compute_example_record(set())
        by_comp = {r["composition"]: r for r in res["all_filtered"]}
        for comp, exp_r, exp_d in example_record.APPENDIX_F_TOP8:
            self.assertIn(comp, by_comp)
            self.assertAlmostEqual(by_comp[comp]["r_bar"], exp_r, places=4)
            self.assertAlmostEqual(by_comp[comp]["delta"], exp_d, places=4)


if __name__ == "__main__":
    unittest.main()
