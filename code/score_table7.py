#!/usr/bin/env python3
"""Score Table 7 dual blind extraction against author marks and compute A-B agreement."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checker

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(BASE, "data", "five_records")


def main() -> None:
    with open(os.path.join(DIR, "author_facts.json"), encoding="utf-8") as f:
        authors = json.load(f)
    with open(os.path.join(DIR, "extractor_a.json"), encoding="utf-8") as f:
        ea = json.load(f)
    with open(os.path.join(DIR, "extractor_b.json"), encoding="utf-8") as f:
        eb = json.load(f)

    id_map = {
        "Vepa (2026)": "vepa2026",
        "Yuan et al. (2024)": "yuan2024",
        "Bai et al. (2019)": "bai2019",
        "Li et al. (2026)": "li2026",
        "Mancilla et al. (2026)": "mancilla2026",
    }

    rows = []
    tot_a_auth = 0
    tot_b_auth = 0
    tot_ab = 0
    tot_n = 0
    print("=== TABLE 7 (Authors vs Extractor A vs Extractor B) ===")
    for rec in authors:
        name = rec["name"]
        rid = id_map[name]
        rtype = rec["facts"].get("record_type", "discovery")
        rcomp = rec["facts"].get("record_completeness", "full")

        m_auth = checker.grade_record(rec["facts"], record_type=rtype, record_completeness=rcomp)
        f_a = checker.map_sample_extraction_to_facts(ea[rid], record_completeness=rcomp, apply_post_sampling_rules=True)
        f_a["record_type"] = rtype
        m_a = checker.grade_record(f_a, record_type=rtype, record_completeness=rcomp)
        f_b = checker.map_sample_extraction_to_facts(eb[rid], record_completeness=rcomp, apply_post_sampling_rules=True)
        f_b["record_type"] = rtype
        m_b = checker.grade_record(f_b, record_type=rtype, record_completeness=rcomp)

        a_auth = sum(1 for el in checker.ELEMENTS if m_a[el] == m_auth[el])
        b_auth = sum(1 for el in checker.ELEMENTS if m_b[el] == m_auth[el])
        ab = sum(1 for el in checker.ELEMENTS if m_a[el] == m_b[el])
        tot_a_auth += a_auth
        tot_b_auth += b_auth
        tot_ab += ab
        tot_n += len(checker.ELEMENTS)
        print(f"  {name:22s} | A={a_auth}/9  B={b_auth}/9  A-B={ab}/9")
        print(f"    Auth: {checker.format_marks(m_auth)}")
        print(f"    ExtA: {checker.format_marks(m_a)}")
        print(f"    ExtB: {checker.format_marks(m_b)}")
        rows.append({
            "name": name, "id": rid,
            "author": m_auth, "extractor_a": m_a, "extractor_b": m_b,
            "a_eq_author": a_auth, "b_eq_author": b_auth, "a_eq_b": ab,
        })

    summary = {
        "records": rows,
        "total_marks": tot_n,
        "a_eq_author_total": tot_a_auth,
        "b_eq_author_total": tot_b_auth,
        "a_eq_b_total": tot_ab,
    }
    print(f"\nTOTAL: A=Author {tot_a_auth}/{tot_n}, B=Author {tot_b_auth}/{tot_n}, A=B {tot_ab}/{tot_n}")
    with open(os.path.join(DIR, "table7_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)


if __name__ == "__main__":
    main()
