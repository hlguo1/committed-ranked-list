#!/usr/bin/env python3
"""Integration and integrity tests over released data/ artifacts and summary_results.json."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(BASE, "code"))

import checker
import example_record
import stats_lib

ELEMS = ["P0", "P1", "T1", "T2", "T3", "T4", "P3", "P4", "R"]


def _load(rel: str):
    with open(os.path.join(BASE, rel), encoding="utf-8") as f:
        return json.load(f)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class TestReleasedArtifacts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sr = _load("data/summary_results.json")
        cls.final_100 = _load("data/sample/sample_100_final.json")
        cls.raw_agree = _load("data/sample/agreement_raw.json")
        cls.rt = _load("data/sample/rank_test_100.json")
        cls.spot = _load("data/sample/spotcheck_20.json")
        cls.rep = _load("data/sample/orig3_replacement_W4407258550.json")

    def test_sample_100_shape_and_no_open(self):
        self.assertEqual(len(self.final_100), 100)
        ids = [r["id"] for r in self.final_100]
        self.assertEqual(len(set(ids)), 100)
        for r in self.final_100:
            for el in ELEMS:
                self.assertIn(r["marks"][el], ("met", "partly_met", "not_met", "not_applicable"))

    def test_table2_sums_and_first40(self):
        for el in ELEMS:
            c = self.sr["table2"][el]["final_100"]
            self.assertEqual(sum(c.values()), 100, msg=f"Table 2 sum != 100 for {el}")
            f40 = self.sr["table2"][el]["first_40"]
            self.assertEqual(sum(f40.values()), 40, msg=f"First-40 sum != 40 for {el}")
        self.assertTrue(self.sr["agreement_raw_matches_saved"])
        self.assertEqual(self.sr["agreement_raw_overall"]["raw_count"], 822)
        self.assertEqual(self.sr["agreement_raw_overall"]["n"], 900)
        self.assertAlmostEqual(self.sr["agreement_raw_overall"]["kappa"], self.raw_agree["overall"]["kappa"], places=10)
        self.assertAlmostEqual(self.sr["agreement_raw_overall"]["ac1"], self.raw_agree["overall"]["ac1"], places=10)

    def test_table3_year_bins_sum_100(self):
        self.assertEqual(self.sr["year_bins"]["2019_2023"] + self.sr["year_bins"]["2024_2026"], 100)
        for el in ("P1", "P3", "R", "T1", "P4"):
            y1 = self.sr["table3"][el]["2019_2023"]
            y2 = self.sr["table3"][el]["2024_2026"]
            self.assertEqual(y1["n"] + y2["n"], 100)
            self.assertEqual(y1["k"] + y2["k"], self.sr["table2"][el]["final_100"]["met"])
            lo1, hi1 = stats_lib.clopper_pearson_ci(y1["k"], y1["n"])
            self.assertAlmostEqual(y1["ci95"][0], lo1, places=10)
            self.assertAlmostEqual(y1["ci95"][1], hi1, places=10)

    def test_table5_6_7_and_mancilla(self):
        m = self.sr["table5_and_6"]["mancilla_placement_test"]
        self.assertEqual(m["total_placements"], 560)
        self.assertAlmostEqual(m["p_exact"], 0.4, places=10)
        self.assertEqual(self.sr["table7"]["total_marks"], 45)
        self.assertEqual(self.sr["table7"]["a_eq_b_total"], 45)
        self.assertEqual(len(self.sr["table5_and_6"]["table6_diffs"]), 7)

    def test_table8_orig3_replacement(self):
        t8 = self.sr["table8"]
        self.assertEqual(t8["n_shared"] + t8["n_added_route_in_main"], 100)
        self.assertEqual(t8["replacement_id"], "W4407258550")
        self.assertEqual(self.rep["replaces_id"], t8["replaced_id"])
        for el in ELEMS:
            self.assertEqual(sum(t8["by_element"][el]["main_all_routes"].values()), 100)
            self.assertEqual(sum(t8["by_element"][el]["orig3_only"].values()), 100)
        self.assertEqual(sum(v["n"] for v in t8["per_route_met"].values()), 100)

    def test_table10_spotcheck_consistency(self):
        self.assertEqual(self.spot["n_papers"], 20)
        self.assertEqual(self.spot["n_grades"], 180)
        self.assertEqual(self.spot["n_errors_corrected"] + self.spot["n_debatable"] + self.spot["n_confirmed"], 180)
        lo, hi = stats_lib.clopper_pearson_ci(self.spot["n_errors_corrected"], 180)
        self.assertAlmostEqual(self.spot["error_rate_ci95_clopper_pearson"][0], lo, places=10)
        self.assertAlmostEqual(self.spot["error_rate_ci95_clopper_pearson"][1], hi, places=10)

    def test_table11_rank_test_consistency(self):
        self.assertEqual(self.rt["n_dual_extracted_candidates"] + self.rt["n_triaged_out_no_cue"], 100)
        ps = self.rt["primary_summary"]
        papers = self.rt["primary_papers"]
        self.assertEqual(ps["n_testable"], len(papers))
        pos = sum(1 for p in papers if p["spearman_rho"] > 0)
        self.assertEqual(ps["n_positive"], pos)
        self.assertAlmostEqual(ps["sign_test_p_one_sided"], stats_lib.binomial_sign_test_one_sided(pos, len(papers)), places=12)
        self.assertAlmostEqual(ps["expected_chance_sum"], sum(p["best_meas_ties"] / p["k"] for p in papers), places=12)
        for p in papers:
            self.assertGreaterEqual(p["k"], 3)
            self.assertEqual(len(p["candidates"]), p["k"])

    def test_example_record_a2o3(self):
        mancilla = _load("data/five_records/mancilla_16.json")
        excl = {tuple(sorted(item["cations"])) for item in mancilla["compositions"]}
        ex = example_record.compute_example_record(excl)
        self.assertEqual(ex["total_all"], 462)
        self.assertEqual(ex["excluded_count"], 16)
        self.assertEqual(ex["space_size"], 446)
        self.assertEqual(ex["filtered_size"], 61)
        self.assertEqual(len(ex["top8"]), 8)
        self.assertEqual(self.sr["example_record_a2o3"]["appendix_f_exact_matches"], 8)

    def test_committed_cycles_sha256_verified(self):
        present_any = False
        for c in (1, 2, 3, 4):
            cdir = os.path.join(BASE, "data", "cycles", f"cycle{c}")
            cpath = os.path.join(cdir, "commitment.json")
            if not os.path.exists(cpath):
                continue
            present_any = True
            with open(cpath, encoding="utf-8") as cf:
                comm = json.load(cf)
            with open(os.path.join(cdir, "reviewer_receipt.json"), encoding="utf-8") as rf:
                rcpt = json.load(rf)
            self.assertTrue(rcpt.get("all_ok"), msg=f"Cycle {c} reviewer_receipt not all_ok")
            for fname, exp in comm["hashes"].items():
                fpath = os.path.join(BASE, "code", fname) if fname.endswith(".py") else os.path.join(cdir, fname)
                self.assertEqual(_sha256(fpath), exp, msg=f"SHA-256 mismatch for cycle {c} {fname}")
        self.assertTrue(present_any)

    def test_cycle1_and_cycle2_outcomes(self):
        c1 = self.sr["table4_cycles"]["cycle1"]
        c2 = self.sr["table4_cycles"]["cycle2"]
        self.assertTrue(c1["present"] and c2["present"])
        self.assertEqual(c1["summary"]["top50"]["stable"], 13)
        self.assertEqual(c1["summary"]["random50"]["stable"], 13)
        self.assertFalse(c1["summary"]["T1"]["pass"])
        self.assertTrue(c1["summary"]["T2"]["pass"])
        self.assertTrue(c1["summary"]["F1"]["fired"])
        self.assertTrue(c1["summary"]["F2"]["fired"])
        self.assertFalse(c1["summary"]["F3"]["fired"])
        self.assertEqual(c2["summary"]["top50"]["stable"], 40)
        self.assertEqual(c2["summary"]["random50"]["stable"], 4)
        self.assertTrue(c2["summary"]["T1"]["pass"])
        self.assertFalse(c2["summary"]["T2"]["pass"])
        self.assertFalse(c2["summary"]["F1"]["fired"])
        self.assertFalse(c2["summary"]["F2"]["fired"])
        self.assertFalse(c2["summary"]["F3"]["fired"])

    def test_cycle3_and_cycle4_outcomes(self):
        c3 = self.sr["table4_cycles"]["cycle3"]
        c4 = self.sr["table4_cycles"]["cycle4"]
        self.assertTrue(c3["present"] and c4["present"])
        self.assertEqual(c3["summary"]["top"]["stable_resolved"], 10)
        self.assertEqual(c3["summary"]["top"]["unresolved"], 0)
        self.assertEqual(c3["summary"]["random"]["stable_resolved"], 1)
        self.assertEqual(c3["summary"]["bottom"]["stable_resolved"], 0)
        self.assertEqual(c3["summary"]["T1"]["verdict"], "pass")
        self.assertTrue(c3["summary"]["T2"]["pass"])
        self.assertEqual(c3["summary"]["F1"]["verdict"], "not_fired")
        self.assertFalse(c3["summary"]["F2"]["fired"])
        self.assertEqual(c3["summary"]["F3"]["verdict"], "not_fired")

        c4_out = _load("data/cycles/cycle4/outcome.json")
        self.assertEqual(c4["summary"]["top"], c4_out["top"])
        self.assertEqual(c4["summary"]["random"], c4_out["random"])
        self.assertEqual(c4["summary"]["bottom"], c4_out["bottom"])
        self.assertEqual(c4["summary"]["T1"]["verdict"], "pass")
        self.assertTrue(c4["summary"]["T2"]["pass"])
        self.assertEqual(c4["summary"]["F1"]["verdict"], "not_fired")
        self.assertFalse(c4["summary"]["F2"]["fired"])
        self.assertEqual(c4["summary"]["F3"]["verdict"], "not_fired")

        g4 = self.sr["gpaw_mp_validation_c4"]
        self.assertEqual(g4["combined_n_total"], 52)
        self.assertEqual(g4["c4_extra_missing_c3_refs"], [])


if __name__ == "__main__":
    unittest.main()
