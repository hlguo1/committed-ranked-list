#!/usr/bin/env python3
"""Appendix F example pre-synthesis record: equimolar 4- and 5-cation A2O3 oxides.

Computes the 446 candidate compositions (C(10,4) + C(10,5) = 462 minus the
16 attempted by Mancilla et al., 2026) using Shannon (1976) six-coordinate
M3+ ionic radii (Fe high spin), applies the filter (r_bar <= 0.70 A, no Sb/Bi),
and outputs the ranked top 8 list.
"""
from __future__ import annotations

import itertools
import json
import math
import os

# Shannon (1976), Acta Cryst. A 32, 751-767: 6-coordinate M3+ ionic radii (A).
SHANNON_M3_6COORD = {
    "Al": 0.535,
    "Bi": 1.030,
    "Cr": 0.615,
    "Fe": 0.645,  # high spin
    "Ga": 0.620,
    "In": 0.800,
    "Rh": 0.665,
    "Sb": 0.760,
    "Sc": 0.745,
    "Y": 0.900,
}

# Expected top-8 table from Appendix F for verification.
APPENDIX_F_TOP8 = [
    ("(Fe,Ga,Rh,Sc)2O3", 0.6687, 0.0700),
    ("(Al,Cr,Ga,Rh)2O3", 0.6088, 0.0769),
    ("(Cr,Ga,Rh,Sc)2O3", 0.6613, 0.0788),
    ("(Al,Fe,Ga,Rh)2O3", 0.6162, 0.0804),
    ("(Al,Cr,Fe,Rh)2O3", 0.6150, 0.0805),
    ("(Fe,Ga,In,Rh,Sc)2O3", 0.6950, 0.0966),
    ("(Cr,Fe,In,Rh,Sc)2O3", 0.6940, 0.0984),
    ("(Fe,Ga,In,Rh)2O3", 0.6825, 0.1021),
]


def _fmt_comp(cations: tuple[str, ...]) -> str:
    return "(" + ",".join(sorted(cations)) + ")2O3"


def compute_example_record(excluded_mancilla: set[tuple[str, ...]] | None = None) -> dict:
    """Compute full space, filtered set, and ranked list for Appendix F."""
    els = sorted(SHANNON_M3_6COORD.keys())
    all_combos = list(itertools.combinations(els, 4)) + list(itertools.combinations(els, 5))
    assert len(all_combos) == 462

    excl = excluded_mancilla or set()
    space = [c for c in all_combos if tuple(sorted(c)) not in excl]

    rows = []
    for c in space:
        radii = [SHANNON_M3_6COORD[e] for e in c]
        r_bar_raw = sum(radii) / len(radii)
        sigma_raw = math.sqrt(sum((r - r_bar_raw) ** 2 for r in radii) / len(radii))
        delta_raw = sigma_raw / r_bar_raw
        r_bar = round(r_bar_raw, 4)
        delta = round(delta_raw, 4)
        rows.append({
            "cations": list(c),
            "composition": _fmt_comp(c),
            "r_bar_raw": r_bar_raw,
            "delta_raw": delta_raw,
            "r_bar": r_bar,
            "delta": delta,
            "has_sb_or_bi": ("Sb" in c) or ("Bi" in c),
            "passes_filter": (r_bar <= 0.70) and ("Sb" not in c) and ("Bi" not in c),
        })

    filtered = [r for r in rows if r["passes_filter"]]
    filtered.sort(key=lambda r: (r["delta"], r["r_bar"], r["composition"]))
    for rank, r in enumerate(filtered, 1):
        r["rank"] = rank

    return {
        "total_all": len(all_combos),
        "excluded_count": len(all_combos) - len(space),
        "space_size": len(space),
        "filtered_size": len(filtered),
        "top8": filtered[:8],
        "all_filtered": filtered,
    }


def main() -> None:
    excl_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data",
        "five_records",
        "mancilla_16.json",
    )
    excl: set[tuple[str, ...]] = set()
    if os.path.exists(excl_path):
        with open(excl_path, encoding="utf-8") as f:
            data = json.load(f)
        for item in data.get("compositions", []):
            excl.add(tuple(sorted(item["cations"])))
    res = compute_example_record(excl)
    print(f"All combos: {res['total_all']}, excluded: {res['excluded_count']}, space: {res['space_size']}, filtered: {res['filtered_size']}")
    print("Top 8:")
    for r in res["top8"]:
        print(f"  #{r['rank']} {r['composition']:22s} r_bar={r['r_bar']:.4f}  delta={r['delta']:.4f}")
    # Check against Appendix F table
    mismatches = 0
    for r, exp in zip(res["top8"], APPENDIX_F_TOP8):
        if (r["composition"], r["r_bar"], r["delta"]) != exp:
            print(f"  MISMATCH: got {(r['composition'], r['r_bar'], r['delta'])} vs expected {exp}")
            mismatches += 1
    print(f"Appendix F top-8 exact match: {8 - mismatches}/8")


if __name__ == "__main__":
    main()
