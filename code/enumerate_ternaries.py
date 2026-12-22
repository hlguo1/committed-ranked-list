#!/usr/bin/env python3
"""Verify MP hull reference and enumerate Cycle 3 & 4 ternary candidates (Appendix E)."""
from __future__ import annotations

import csv
import gzip
import itertools
import json
import os
import random
import time
from collections import defaultdict

from pymatgen.analysis.phase_diagram import PDEntry, PhaseDiagram
from pymatgen.core import Composition

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP_PATH = os.path.join(BASE, "data", "cache", "mp.jsonl")
WBM_SUM_PATH = os.path.join(BASE, "data", "cache", "wbm-summary.csv.gz")

C4_GROUPS = [
    ["Li", "Na", "K", "Rb", "Cs"],
    ["Be", "Mg", "Ca", "Sr", "Ba"],
    ["Sc", "Y", "La"],
    ["Ti", "Zr", "Hf"],
    ["Nb", "Ta"],
    ["Cu", "Ag", "Au"],
    ["Zn", "Cd"],
    ["Al", "Ga", "In", "Tl"],
    ["Si", "Ge", "Sn", "Pb"],
    ["P", "As", "Sb", "Bi"],
    ["Se", "Te"],
    ["Br", "I"],
]
C4_NEW_ELS = {"La", "Nb", "Ta", "Cu", "Ag", "Au", "Tl", "Pb"}
C3_GROUPS = [[e for e in g if e not in C4_NEW_ELS] for g in C4_GROUPS]
C3_GROUPS = [g for g in C3_GROUPS if g]
C3_ELS = {e for g in C3_GROUPS for e in g}
C4_ELS = {e for g in C4_GROUPS for e in g}


def load_mp() -> list[dict]:
    rows = []
    with open(MP_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            comp = Composition(d["formula"])
            d["_comp"] = comp
            d["_red_formula"] = comp.reduced_formula
            d["_els"] = frozenset(el.symbol for el in comp.elements)
            d["_nsites"] = len(d["species"])
            d["_num_atoms"] = comp.num_atoms
            rows.append(d)
    return rows


def verify_hull(mp_rows: list[dict], n_check: int = 2000, seed: int = 1) -> dict:
    # Build entries by chemical system subset
    by_chemsys: dict[frozenset[str], list[PDEntry]] = defaultdict(list)
    for d in mp_rows:
        # corrected_energy_per_atom is total corrected energy / num_atoms
        e_tot = d["corrected_energy_per_atom"] * d["_num_atoms"]
        by_chemsys[d["_els"]].append(PDEntry(d["_comp"], e_tot, name=d["id"]))

    sample_entries = random.Random(seed).sample(mp_rows, n_check)
    matched = 0
    checked = 0
    max_err = 0.0
    errs = []
    for d in sample_entries:
        els = d["_els"]
        # Collect all subsets of els
        all_entries = []
        els_list = list(els)
        for r in range(1, len(els_list) + 1):
            for sub in itertools.combinations(els_list, r):
                all_entries.extend(by_chemsys.get(frozenset(sub), ()))
        if not all_entries:
            continue
        pd = PhaseDiagram(all_entries)
        e_tot = d["corrected_energy_per_atom"] * d["_num_atoms"]
        entry = PDEntry(d["_comp"], e_tot, name=d["id"])
        eah = pd.get_e_above_hull(entry)
        ref = d.get("e_above_hull")
        if ref is None:
            continue
        err = abs(eah - ref)
        errs.append(err)
        max_err = max(max_err, err)
        if err <= 0.001:
            matched += 1
        checked += 1
    return {
        "checked": checked,
        "matched_1meV": matched,
        "match_pct": 100.0 * matched / checked if checked else 0.0,
        "max_err_eV": max_err,
        "median_err_eV": sorted(errs)[len(errs) // 2] if errs else None,
    }


def enumerate_cycle(
    mp_rows: list[dict],
    known_formulas: set[str],
    groups: list[list[str]],
    el_set: set[str],
    require_any: set[str] | None = None,
) -> dict:
    el_to_group = {}
    for g in groups:
        for e in g:
            el_to_group[e] = g

    # Pre-index MP entries by exact reduced chemical system for fast eligibility check
    by_chemsys: dict[frozenset[str], list[dict]] = defaultdict(list)
    for d in mp_rows:
        by_chemsys[d["_els"]].append(d)

    # Check if a chemical system (all subsets of 3 elements) has computable hull phases <= 16 sites
    chemsys_ok_cache: dict[frozenset[str], bool] = {}

    def chemsys_eligible(els3: frozenset[str]) -> bool:
        if els3 in chemsys_ok_cache:
            return chemsys_ok_cache[els3]
        els_list = list(els3)
        ok = True
        for r in range(1, len(els_list) + 1):
            for sub in itertools.combinations(els_list, r):
                sub_fs = frozenset(sub)
                entries = by_chemsys.get(sub_fs, ())
                hull = [e for e in entries if e.get("e_above_hull") is not None and e["e_above_hull"] <= 1e-9]
                if not hull:
                    continue
                # Group hull phases by reduced formula (or check each hull entry)
                by_rf: dict[str, list[dict]] = defaultdict(list)
                for h in hull:
                    by_rf[h["_red_formula"]].append(h)
                for rf, hlist in by_rf.items():
                    if all(h["_nsites"] > 16 for h in hlist):
                        # Check lowest-energy polymorph of same reduced formula with <= 16 sites within 0.02 eV/atom
                        cand_polys = [
                            e for e in entries
                            if e["_red_formula"] == rf and e["_nsites"] <= 16 and e.get("e_above_hull") is not None and e["e_above_hull"] <= 0.02
                        ]
                        if not cand_polys:
                            ok = False
                            break
                if not ok:
                    break
            if not ok:
                break
        chemsys_ok_cache[els3] = ok
        return ok

    # Prototypes: on hull (<=1e-9), 3 elements, run_type == GGA, <= 8 sites, all elements in el_set
    prototypes = [
        d for d in mp_rows
        if d.get("e_above_hull") is not None and d["e_above_hull"] <= 1e-9
        and len(d["_els"]) == 3
        and d.get("run_type") == "GGA"
        and d["_nsites"] <= 8
        and d["_els"].issubset(el_set)
    ]

    all_cand_formulas: dict[str, frozenset[str]] = {}
    for p in prototypes:
        comp_dict = p["_comp"].get_el_amt_dict()
        orig_els = sorted(comp_dict.keys())
        counts = [comp_dict[e] for e in orig_els]
        sub_lists = [el_to_group[e] for e in orig_els]
        for new_els in itertools.product(*sub_lists):
            if tuple(new_els) == tuple(orig_els):
                continue
            if len(set(new_els)) != 3:
                continue
            if require_any and not (set(new_els) & require_any):
                continue
            new_comp = Composition({ne: c for ne, c in zip(new_els, counts)})
            rf = new_comp.reduced_formula
            if rf not in all_cand_formulas:
                all_cand_formulas[rf] = frozenset(new_els)

    novel_formulas = {rf: els for rf, els in all_cand_formulas.items() if rf not in known_formulas}
    eligible_formulas = {rf: els for rf, els in novel_formulas.items() if chemsys_eligible(els)}
    chem_systems = len(set(eligible_formulas.values()))
    return {
        "prototypes": len(prototypes),
        "generated_formulas": len(all_cand_formulas),
        "novel_formulas": len(novel_formulas),
        "eligible_formulas": len(eligible_formulas),
        "eligible_chem_systems": chem_systems,
        "sample_eligible": sorted(eligible_formulas.keys())[:10],
    }


def main() -> None:
    t0 = time.time()
    print("Loading mp.jsonl...")
    mp_rows = load_mp()
    print(f"Loaded {len(mp_rows)} MP rows in {time.time()-t0:.1f}s")

    # Known reduced formulas from MP + WBM
    known = {d["_red_formula"] for d in mp_rows}
    wbm_n = 0
    with gzip.open(WBM_SUM_PATH, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            known.add(Composition(row["formula"]).reduced_formula)
            wbm_n += 1
    print(f"Loaded {wbm_n} WBM formulas; total known reduced formulas: {len(known)}")

    out_path = os.path.join(BASE, "data", "cycles", "phase1_mp_and_enum.json")
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as f:
            hull = json.load(f)["hull_check"]
        print(f"\nReused verified MP hull check: {hull}")
    else:
        t1 = time.time()
        hull = verify_hull(mp_rows, n_check=2000, seed=1)
        print(f"\nMP hull check (2000 random entries, seed=1) in {time.time()-t1:.1f}s:")
        print(json.dumps(hull, indent=2))

    # Print run_type breakdown on 3-el hull <=8 sites in C3_ELS
    from collections import Counter
    rt = Counter(
        d.get("run_type") for d in mp_rows
        if d.get("e_above_hull") is not None and d["e_above_hull"] <= 1e-9 and len(d["_els"]) == 3 and d["_nsites"] <= 8 and d["_els"].issubset(C3_ELS)
    )
    print("\nC3 prototype candidates by run_type:", dict(rt))

    c3 = enumerate_cycle(mp_rows, known, C3_GROUPS, C3_ELS, require_any=None)
    print("\nCycle 3 enumeration (target: 356 protos, 3666 gen, 1687 novel, 396 eligible):")
    print(json.dumps(c3, indent=2))

    c4 = enumerate_cycle(mp_rows, known, C4_GROUPS, C4_ELS, require_any=C4_NEW_ELS)
    print("\nCycle 4 enumeration (target: 852 protos, 3325 novel, 978 eligible):")
    print(json.dumps(c4, indent=2))

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"hull_check": hull, "c3": c3, "c4": c4, "mp_rows": len(mp_rows), "wbm_rows": wbm_n}, f, indent=2)


if __name__ == "__main__":
    main()
