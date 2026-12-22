#!/usr/bin/env python3
"""Audit the 5 published records of Section 7 (Tables 5 & 6) and Mancilla rank test."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checker
import stats_lib

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE, "data", "five_records")


def main() -> None:
    # 1. Verify Mancilla et al. (2026) exact rank-order placement test
    with open(os.path.join(OUT_DIR, "mancilla_16.json"), encoding="utf-8") as f:
        mdata = json.load(f)
    ordered = sorted(mdata["compositions"], key=lambda x: x["rho"])
    ranks = []
    print("=== MANCILLA RANKING BY rho ===")
    for i, item in enumerate(ordered, 1):
        flag = "  <-- PHASE PURE" if item["phase_pure"] else ""
        print(f"  #{i:2d} {item['label']:4s} {item['formula']:22s} rho={item['rho']:.3f}{flag}")
        if item["phase_pure"]:
            ranks.append(i)
    pt = stats_lib.exact_placement_test(len(ordered), ranks)
    print(f"Placement test: ranks={pt['success_ranks']}, concordance={pt['concordance']:.4f}, "
          f"top_half={pt['top_half_successes']}, bottom_half={pt['bottom_half_successes']}, "
          f"p_exact={pt['p_exact']:.4f} ({pt['placements_le_obs']}/{pt['total_placements']})")

    # 2. Grade author_facts.json under both main-text and stricter-text rules
    with open(os.path.join(OUT_DIR, "author_facts.json"), encoding="utf-8") as f:
        records = json.load(f)

    table5 = {}
    table6_diffs = []
    print("\n=== TABLE 5 (Main-text rules) ===")
    for rec in records:
        name = rec["name"]
        m_main = checker.grade_record(rec["facts"], stricter_text=False)
        m_strict = checker.grade_record(rec["facts"], stricter_text=True)
        table5[name] = {"main": m_main, "strict": m_strict}
        print(f"  {name:20s}: {checker.format_marks(m_main)}")
        for el in checker.ELEMENTS:
            if el == "R":
                continue  # R not graded in stricter-text variant
            if m_main[el] != m_strict[el]:
                table6_diffs.append({
                    "record": name,
                    "element": el,
                    "main": m_main[el],
                    "variant": m_strict[el],
                })

    print(f"\n=== TABLE 6 (Stricter-text variant diffs on P0-P4: {len(table6_diffs)}) ===")
    for d in table6_diffs:
        print(f"  {d['record']:20s} {d['element']:3s}: main={checker.MARK_SYMBOL[d['main']]} -> variant={checker.MARK_SYMBOL[d['variant']]}")

    out = {"mancilla_placement_test": pt, "table5": table5, "table6_diffs": table6_diffs}
    with open(os.path.join(OUT_DIR, "audit_summary.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)


if __name__ == "__main__":
    main()
