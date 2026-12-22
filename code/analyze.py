#!/usr/bin/env python3
"""Pure-stdlib reproducible analysis script for Committing the Ranked List.

Reads ONLY released files under data/ (never data/cache/, never network, zero
third-party imports) and writes deterministic data/summary_results.json
covering Tables 1-11, the sample funnel, Example Record A2O3, Cycle 1-4
outcomes and SHA-256 commitment verification, GPAW vs MP validation summaries,
the five-record audit (Tables 5-7 & Mancilla placement test), and the rank test.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "code"))

import checker
import example_record
import stats_lib

ELEMS = ["P0", "P1", "T1", "T2", "T3", "T4", "P3", "P4", "R"]
MARKS = ("met", "partly_met", "not_met", "open", "not_applicable")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(rel: str):
    with open(os.path.join(BASE, rel), encoding="utf-8") as f:
        return json.load(f)


def load_jsonl(rel: str) -> list[dict]:
    with open(os.path.join(BASE, rel), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def mark_counts(records: list[dict], elem: str) -> dict[str, int]:
    c = Counter(r["marks"][elem] for r in records)
    return {m: int(c.get(m, 0)) for m in MARKS}


def verify_cycle_commitment(cycle: int) -> dict:
    cdir = os.path.join(BASE, "data", "cycles", f"cycle{cycle}")
    cpath = os.path.join(cdir, "commitment.json")
    rpath = os.path.join(cdir, "reviewer_receipt.json")
    if not os.path.exists(cpath):
        return {"present": False}
    comm = json.load(open(cpath, encoding="utf-8"))
    rcpt = json.load(open(rpath, encoding="utf-8")) if os.path.exists(rpath) else {}
    recomputed = {}
    for fname, expected in comm.get("hashes", {}).items():
        if fname.endswith(".py"):
            fpath = os.path.join(BASE, "code", fname)
        else:
            fpath = os.path.join(cdir, fname)
        if os.path.exists(fpath):
            actual = sha256_file(fpath)
            recomputed[fname] = {"expected": expected, "actual": actual, "ok": actual == expected}
        else:
            recomputed[fname] = {"expected": expected, "actual": None, "ok": False}
    all_ok = bool(recomputed) and all(v["ok"] for v in recomputed.values())
    return {
        "present": True,
        "committed_utc": comm.get("committed_utc"),
        "receipt_all_ok": bool(rcpt.get("all_ok", False)),
        "recomputed_all_ok": all_ok,
        "files": recomputed,
    }


def analyze_cycle(cycle: int) -> dict:
    opath = os.path.join(BASE, "data", "cycles", f"cycle{cycle}", "outcome.json")
    if not os.path.exists(opath):
        return {"present": False, "commitment": verify_cycle_commitment(cycle)}
    out = json.load(open(opath, encoding="utf-8"))
    res = {
        "present": True,
        "cycle": cycle,
        "commitment": verify_cycle_commitment(cycle),
        "summary": {k: v for k, v in out.items() if k not in ("arm_records", "dft_config")},
    }
    if cycle == 1 and "arm_records" in out:
        recs = out["arm_records"]
        ef_pred_all = [r["e_form_pred"] for r in recs if r.get("e_form_pred") is not None and r.get("e_form_wbm") is not None]
        ef_true_all = [r["e_form_wbm"] for r in recs if r.get("e_form_pred") is not None and r.get("e_form_wbm") is not None]
        eh_true_all = [r["e_above_hull_wbm"] for r in recs if r.get("e_form_pred") is not None and r.get("e_above_hull_wbm") is not None]
        conv = [r for r in recs if r.get("converged")]
        ef_pred_c = [r["e_form_pred"] for r in conv if r.get("e_form_pred") is not None and r.get("e_form_wbm") is not None]
        ef_true_c = [r["e_form_wbm"] for r in conv if r.get("e_form_pred") is not None and r.get("e_form_wbm") is not None]
        eh_true_c = [r["e_above_hull_wbm"] for r in conv if r.get("e_form_pred") is not None and r.get("e_above_hull_wbm") is not None]
        res["exploratory_unsealed_120"] = {
            "n_all": len(ef_pred_all),
            "ef_pred_vs_true_mae_all": sum(abs(a - b) for a, b in zip(ef_pred_all, ef_true_all)) / len(ef_pred_all),
            "ef_pred_vs_true_rho_all": stats_lib.spearman_rho(ef_pred_all, ef_true_all),
            "ef_true_vs_ehull_rho_all": stats_lib.spearman_rho(ef_true_all, eh_true_all),
            "n_converged": len(ef_pred_c),
            "ef_pred_vs_true_mae_converged": sum(abs(a - b) for a, b in zip(ef_pred_c, ef_true_c)) / len(ef_pred_c),
            "ef_pred_vs_true_rho_converged": stats_lib.spearman_rho(ef_pred_c, ef_true_c),
            "ef_true_vs_ehull_rho_converged": stats_lib.spearman_rho(ef_true_c, eh_true_c),
            "non_converged_unsealed": [
                {"arm": r["arm"], "id": r["id"], "rank": r["rank"], "formula": r["formula"], "e_form_pred": r["e_form_pred"], "e_form_wbm": r["e_form_wbm"], "e_above_hull_wbm": r["e_above_hull_wbm"]}
                for r in recs if not r.get("converged")
            ],
        }
    return res


def main() -> None:
    funnel = load_json("data/sample/funnel_counts.json")
    s100_ids = load_json("data/sample/sample_100_ids.json")
    final_100 = load_json("data/sample/sample_100_final.json")
    raw_agree = load_json("data/sample/agreement_raw.json")
    adj_100 = load_json("data/sample/adjudications_100.json")
    spot_20 = load_json("data/sample/spotcheck_20.json")
    rep_w4407 = load_json("data/sample/orig3_replacement_W4407258550.json")
    rank_test = load_json("data/sample/rank_test_100.json")
    ext_a = {r["id"]: r for r in load_jsonl("data/sample/extractions_a.jsonl")}
    ext_b = {r["id"]: r for r in load_jsonl("data/sample/extractions_b.jsonl")}

    # Recompute raw agreement deterministically from frozen extractions_a/b to cross-check agreement_raw.json
    ids = [r["id"] for r in final_100]
    assert len(ids) == 100
    assert ids == s100_ids["ids"]
    marks_a_all, marks_b_all = [], []
    per_elem_recomp = {}
    for el in ELEMS:
        ea_el = [
            checker.grade_element(el, checker.map_sample_extraction_to_facts(ext_a[wid], record_completeness="full"), record_completeness="full")
            for wid in ids
        ]
        eb_el = [
            checker.grade_element(el, checker.map_sample_extraction_to_facts(ext_b[wid], record_completeness="full"), record_completeness="full")
            for wid in ids
        ]
        marks_a_all.extend(ea_el)
        marks_b_all.extend(eb_el)
        per_elem_recomp[el] = stats_lib.agreement_summary(ea_el, eb_el)
    overall_recomp = stats_lib.agreement_summary(marks_a_all, marks_b_all)

    # Table 2: final 100, first 40, and unaltered raw agreement
    first_40 = final_100[:40]
    table2 = {}
    for el in ELEMS:
        table2[el] = {
            "final_100": mark_counts(final_100, el),
            "first_40": mark_counts(first_40, el),
            "raw_agreement": {
                "raw": overall_recomp["raw"] if False else per_elem_recomp[el]["raw"],
                "raw_count": per_elem_recomp[el]["raw_count"],
                "n": per_elem_recomp[el]["n"],
                "kappa": per_elem_recomp[el]["kappa"],
                "ac1": per_elem_recomp[el]["ac1"],
            },
        }

    # P1 upper bound (Clopper-Pearson 95% exact two-sided)
    p1_met_100 = sum(1 for r in final_100 if r["marks"]["P1"] == "met")
    p1_met_40 = sum(1 for r in first_40 if r["marks"]["P1"] == "met")
    p1_ci_100 = list(stats_lib.clopper_pearson_ci(p1_met_100, 100))
    p1_ci_40 = list(stats_lib.clopper_pearson_ci(p1_met_40, 40))

    # Selection distribution (raw A vs B)
    sel_a = dict(sorted(Counter(ext_a[wid].get("selection", "?") for wid in ids).items()))
    sel_b = dict(sorted(Counter(ext_b[wid].get("selection", "?") for wid in ids).items()))
    sel_rank_agree = sum(
        1 for wid in ids
        if (ext_a[wid].get("selection") == "uncommitted_ranking") == (ext_b[wid].get("selection") == "uncommitted_ranking")
    )

    # Table 3: met rates by publication year bin (2019-2023 vs 2024-2026) with exact 95% Clopper-Pearson CIs
    y_early = [r for r in final_100 if r["year"] <= 2023]
    y_late = [r for r in final_100 if r["year"] >= 2024]
    table3 = {}
    for el in ("P1", "P3", "R", "T1", "P4"):
        k1 = sum(1 for r in y_early if r["marks"][el] == "met")
        k2 = sum(1 for r in y_late if r["marks"][el] == "met")
        table3[el] = {
            "2019_2023": {"k": k1, "n": len(y_early), "ci95": list(stats_lib.clopper_pearson_ci(k1, len(y_early)))},
            "2024_2026": {"k": k2, "n": len(y_late), "ci95": list(stats_lib.clopper_pearson_ci(k2, len(y_late)))},
        }

    # Key CIs for prose
    prose_cis = {}
    for el in ("P0", "P1", "T1", "P3", "P4", "R"):
        k = sum(1 for r in final_100 if r["marks"][el] == "met")
        prose_cis[el] = {"k": k, "n": 100, "ci95": list(stats_lib.clopper_pearson_ci(k, 100))}

    # Table 8: Main (all routes, n=100) vs Original three routes only (n=100: 99 shared + W4407258550) + per-route breakdown
    orig3_100 = [r for r in final_100 if r["orig3"]] + [{"id": rep_w4407["id"], "marks": rep_w4407["marks"]}]
    assert len(orig3_100) == 100
    route_counts = dict(sorted(Counter(r["route"] for r in final_100).items()))
    table8 = {
        "n_shared": sum(1 for r in final_100 if r["orig3"]),
        "n_added_route_in_main": sum(1 for r in final_100 if not r["orig3"]),
        "replacement_id": rep_w4407["id"],
        "replaced_id": rep_w4407["replaces_id"],
        "route_counts_main": route_counts,
        "by_element": {
            el: {
                "main_all_routes": mark_counts(final_100, el),
                "orig3_only": mark_counts(orig3_100, el),
            }
            for el in ELEMS
        },
        "per_route_met": {
            rt: {
                "n": sum(1 for r in final_100 if r["route"] == rt),
                "met": {el: sum(1 for r in final_100 if r["route"] == rt and r["marks"][el] == "met") for el in ELEMS},
            }
            for rt in sorted(route_counts)
        },
    }

    # Five-record audit (Tables 5-7 & Mancilla placement test)
    five_audit = load_json("data/five_records/audit_summary.json")
    table7 = load_json("data/five_records/table7_summary.json")

    # Example Record A2O3 (exact deterministic check with Mancilla 16 excluded)
    mancilla = load_json("data/five_records/mancilla_16.json")
    excl_m16 = {tuple(sorted(item["cations"])) for item in mancilla.get("compositions", [])}
    ex_full = example_record.compute_example_record(excl_m16)
    ex_rec = {k: v for k, v in ex_full.items() if k != "all_filtered"}
    ex_rec["appendix_f_exact_matches"] = sum(
        1 for r, exp in zip(ex_full["top8"], example_record.APPENDIX_F_TOP8)
        if (r["composition"], r["r_bar"], r["delta"]) == exp
    )

    # Cycles 1-4 + MP hull check + GPAW validations
    phase1 = load_json("data/cycles/phase1_mp_and_enum.json")
    gpaw_val_c3 = load_json("data/cycles/gpaw_mp_validation.json")
    gpaw_val_c4_path = os.path.join(BASE, "data", "cycles", "gpaw_mp_validation_c4.json")
    gpaw_val_c4 = load_json("data/cycles/gpaw_mp_validation_c4.json") if os.path.exists(gpaw_val_c4_path) else {"present": False}

    cycles = {f"cycle{c}": analyze_cycle(c) for c in (1, 2, 3, 4)}

    summary = {
        "funnel": funnel,
        "year_bins": {
            "2019_2023": len(y_early),
            "2024_2026": len(y_late),
            "by_year": dict(sorted((str(k), v) for k, v in Counter(r["year"] for r in final_100).items())),
        },
        "selection_raw": {"A": sel_a, "B": sel_b, "ranking_vs_other_agreement": sel_rank_agree},
        "agreement_raw_overall": overall_recomp,
        "agreement_raw_matches_saved": (
            overall_recomp["raw_count"] == raw_agree["overall"]["raw_count"]
            and abs(overall_recomp["kappa"] - raw_agree["overall"]["kappa"]) < 1e-12
            and abs(overall_recomp["ac1"] - raw_agree["overall"]["ac1"]) < 1e-12
        ),
        "adjudications_summary": {
            "n_entries": adj_100["n_entries"],
            "n_papers_touched": adj_100["n_papers_touched"],
            "n_third_value": adj_100["n_third_value"],
        },
        "p1_ci95_100": p1_ci_100,
        "p1_ci95_40": p1_ci_40,
        "prose_cis": prose_cis,
        "table2": table2,
        "table3": table3,
        "table4_cycles": cycles,
        "phase1_mp_and_enum": phase1,
        "gpaw_mp_validation_c3": {k: v for k, v in gpaw_val_c3.items() if k not in ("records", "elements")},
        "gpaw_mp_validation_c4": (
            {k: v for k, v in gpaw_val_c4.items() if k not in ("extra_records", "extra_elements")}
            if gpaw_val_c4.get("present", True) else {"present": False}
        ),
        "table5_and_6": five_audit,
        "table7": {
            "total_marks": table7["total_marks"],
            "a_eq_author_total": table7["a_eq_author_total"],
            "b_eq_author_total": table7["b_eq_author_total"],
            "a_eq_b_total": table7["a_eq_b_total"],
            "records": table7["records"],
        },
        "table8": table8,
        "table9": final_100,
        "table10_spotcheck": spot_20,
        "table11_rank_test": {
            "n_sample": rank_test["n_sample"],
            "n_dual_extracted_candidates": rank_test["n_dual_extracted_candidates"],
            "n_triaged_out_no_cue": rank_test["n_triaged_out_no_cue"],
            "primary_summary": rank_test["primary_summary"],
            "primary_papers": [
                {k: v for k, v in p.items() if k != "candidates"} for p in rank_test["primary_papers"]
            ],
            "sensitivity_summaries": rank_test["sensitivity_summaries"],
        },
        "example_record_a2o3": ex_rec,
    }

    out_path = os.path.join(BASE, "data", "summary_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    print(f"Wrote {out_path}")
    print(f"  raw agreement match={summary['agreement_raw_matches_saved']} ({overall_recomp['raw_count']}/900, kappa={overall_recomp['kappa']:.4f}, AC1={overall_recomp['ac1']:.4f})")
    print(f"  P1={p1_met_100}/100 (95% CI {100*p1_ci_100[0]:.1f}-{100*p1_ci_100[1]:.1f}%), P3={prose_cis['P3']['k']}/100, R={prose_cis['R']['k']}/100, T1={prose_cis['T1']['k']}/100, P4={prose_cis['P4']['k']}/100")
    print(f"  Rank test: {rank_test['primary_summary']['n_positive']}/{rank_test['primary_summary']['n_testable']} positive (p={rank_test['primary_summary']['sign_test_p_one_sided']:.6f}, median_rho={rank_test['primary_summary']['median_rho']:.4f})")
    print(f"  Cycles present: {[c for c in (1,2,3,4) if cycles[f'cycle{c}']['present']]}")


if __name__ == "__main__":
    main()
