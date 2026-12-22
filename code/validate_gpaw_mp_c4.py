#!/usr/bin/env python3
"""Cycle 4 expanded-element GPAW DFT validation against Materials Project PBE.

Selects ~8 binaries with polymorphs covering the 8 Cycle-4-only elements
(La, Nb, Ta, Cu, Ag, Au, Tl, Pb) plus ZrAl3 (mp-395) and their unique elemental
reference phases, runs gpaw_worker.py at the locked Cycle-3/4 settings, and
combines results with data/cycles/gpaw_mp_validation.json (Cycle 3's 27 structures).
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP_PATH = os.path.join(BASE, "data", "cache", "mp.jsonl")
WORKER = os.path.join(BASE, "code", "gpaw_worker.py")
C3_VAL = os.path.join(BASE, "data", "cycles", "gpaw_mp_validation.json")
OUT_JSON = os.path.join(BASE, "data", "cycles", "gpaw_mp_validation_c4.json")

NEW_ELS = {"La", "Nb", "Ta", "Cu", "Ag", "Au", "Tl", "Pb"}
sys.path.insert(0, os.path.join(BASE, "code"))
from run_ternary_cycle import C4_ELS


def select_c4_extra() -> tuple[list[dict], list[dict], list[dict], dict[str, float]]:
    from pymatgen.core import Composition, Structure

    elems: dict[str, list[dict]] = defaultdict(list)
    comps_on: list[dict] = []
    comps_poly: list[dict] = []
    zral3_rec = None

    with open(MP_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("run_type") != "GGA":
                continue
            els = set(d["species"])
            if not els.issubset(C4_ELS):
                continue
            nsites = len(d["species"])
            eh = d.get("e_above_hull")
            uncorr = d.get("uncorrected_energy_per_atom", d.get("energy_per_atom"))
            if eh is None or uncorr is None:
                continue
            comp = Composition(d["formula"])
            rec = {
                "id": d["id"],
                "formula": comp.reduced_formula,
                "elements": sorted(els),
                "nsites": nsites,
                "mp_e_above_hull": float(eh),
                "mp_uncorr_e_per_atom": float(uncorr),
                "mp_corr_e_per_atom": float(d["corrected_energy_per_atom"]),
                "comp_frac": {el: amt / comp.num_atoms for el, amt in comp.get_el_amt_dict().items()},
                "lattice": d["lattice"],
                "species": d["species"],
                "frac_coords": d["frac_coords"],
            }
            if d["id"] == "mp-395":
                zral3_rec = rec
            if len(els) == 1 and eh <= 1e-9 and nsites <= 8:
                elems[rec["elements"][0]].append(rec)
            elif len(els) == 2 and (els & NEW_ELS) and eh <= 1e-9 and nsites <= 6:
                comps_on.append(rec)
            elif len(els) == 2 and (els & NEW_ELS) and 0.005 <= eh <= 0.15 and nsites <= 6:
                comps_poly.append(rec)

    best_elem = {}
    for el, lst in elems.items():
        lst.sort(key=lambda r: (r["nsites"], r["mp_corr_e_per_atom"], r["id"]))
        best_elem[el] = lst[0]

    on_by_rf = {}
    for r in sorted(comps_on, key=lambda x: (x["nsites"], x["mp_corr_e_per_atom"], x["id"])):
        if r["formula"] not in on_by_rf and all(e in best_elem for e in r["elements"]):
            on_by_rf[r["formula"]] = r

    # Pick 1 binary with polymorph covering each of the 8 new elements (prefer partner already in C3 val)
    c3_data = json.load(open(C3_VAL, encoding="utf-8"))
    c3_els_covered = {e["formula"] for e in c3_data["elements"]}

    chosen_on, chosen_poly, seen_rf = [], [], set()
    used_els = set(NEW_ELS)
    for target_el in sorted(NEW_ELS):
        cands = [
            r for r in comps_poly
            if target_el in r["elements"] and r["formula"] in on_by_rf and r["formula"] not in seen_rf
        ]
        # Prefer partner in c3_els_covered or NEW_ELS, smallest total nsites
        cands.sort(key=lambda r: (
            0 if set(r["elements"]).issubset(c3_els_covered | NEW_ELS) else 1,
            r["nsites"] + on_by_rf[r["formula"]]["nsites"],
            r["id"],
        ))
        if cands:
            pr = cands[0]
            chosen_poly.append(pr)
            chosen_on.append(on_by_rf[pr["formula"]])
            seen_rf.add(pr["formula"])
            used_els.update(pr["elements"])
        else:
            on_cands = [r for r in on_by_rf.values() if target_el in r["elements"] and r["formula"] not in seen_rf]
            on_cands.sort(key=lambda r: (0 if set(r["elements"]).issubset(c3_els_covered | NEW_ELS) else 1, r["nsites"], r["id"]))
            if on_cands:
                chosen_on.append(on_cands[0])
                seen_rf.add(on_cands[0]["formula"])
                used_els.update(on_cands[0]["elements"])

    if zral3_rec is not None:
        chosen_on.append(zral3_rec)
        used_els.update(zral3_rec["elements"])

    new_ref_els = sorted(used_els - c3_els_covered)
    chosen_elems = [best_elem[e] for e in new_ref_els]
    mp_el_ref = {e: best_elem[e]["mp_uncorr_e_per_atom"] for e in sorted(used_els)}

    def pack(r: dict, kind: str) -> dict:
        st = Structure(r["lattice"], r["species"], r["frac_coords"], coords_are_cartesian=False)
        return {
            "id": r["id"],
            "kind": kind,
            "formula": r["formula"],
            "elements": r["elements"],
            "nsites": r["nsites"],
            "mp_e_above_hull": r["mp_e_above_hull"],
            "mp_uncorr_e_per_atom": r["mp_uncorr_e_per_atom"],
            "comp_frac": r["comp_frac"],
            "atoms": {
                "symbols": [sp.symbol for sp in st.species],
                "positions": st.cart_coords.tolist(),
                "cell": st.lattice.matrix.tolist(),
                "pbc": [True, True, True],
            },
        }

    return (
        [pack(r, "on_hull") for r in chosen_on],
        [pack(r, "polymorph") for r in chosen_poly],
        [pack(r, "element") for r in chosen_elems],
        mp_el_ref,
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ecut", type=int, default=400)
    ap.add_argument("--kdens", type=float, default=2.0)
    ap.add_argument("--relax-steps", type=int, default=0)
    ap.add_argument("--convergence", default='{"density": 1e-3, "eigenstates": 1e-6}')
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--select-only", action="store_true")
    args = ap.parse_args()

    on_hull, polys, elems, mp_el_ref = select_c4_extra()
    all_jobs = elems + on_hull + polys
    print(f"Selected {len(on_hull)} on-hull (incl mp-395) + {len(polys)} polymorphs + {len(elems)} new elements = {len(all_jobs)} extra structures", flush=True)
    for j in all_jobs:
        print(f"  {j['kind']:9s} {j['id']:12s} {j['formula']:10s} ns={j['nsites']} eh={j['mp_e_above_hull']:.4f}")
    if args.select_only:
        return

    conv = json.loads(args.convergence)
    spec_path = "/tmp/gpaw_val_c4_spec.json"
    out_path = "/tmp/gpaw_val_c4_out.jsonl"
    if os.path.exists(out_path):
        os.remove(out_path)
    spec = {
        "ecut": args.ecut,
        "kdens": args.kdens,
        "relax_steps": args.relax_steps,
        "fmax_relax": 0.05,
        "convergence": conv,
        "workers": args.workers,
        "timeout": args.timeout,
        "jobs": [
            {"id": j["id"], "kind": j["kind"], "formula": j["formula"], "nsites": j["nsites"], "atoms": j["atoms"]}
            for j in all_jobs
        ],
    }
    with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec, f)
    cmd = [
        "/usr/bin/python3", WORKER,
        "--jobs", spec_path,
        "--out", out_path,
        "--workers", str(args.workers),
        "--timeout", str(args.timeout),
    ]
    rc = subprocess.run(cmd, check=False).returncode
    if rc != 0:
        raise SystemExit(f"gpaw_worker failed with rc={rc}")

    res = {json.loads(l)["id"]: json.loads(l) for l in open(out_path, encoding="utf-8")}
    c3 = json.load(open(C3_VAL, encoding="utf-8"))
    # Merge elemental GPAW energies (need C3 element energies — fetch from shared ref cache if present)
    el_gpaw: dict[str, float] = {}
    ref_cache = os.path.join(BASE, "data", "cache", "gpaw_refs_shared.jsonl")
    ref_by_id = {}
    if os.path.exists(ref_cache):
        for l in open(ref_cache, encoding="utf-8"):
            r = json.loads(l)
            if r.get("resolved"):
                ref_by_id[r["id"]] = r["energy_per_atom"]
    for el_rec in c3["elements"]:
        if el_rec["id"] in ref_by_id:
            el_gpaw[el_rec["formula"]] = ref_by_id[el_rec["id"]]
    for j in elems:
        r = res[j["id"]]
        if r.get("resolved"):
            el_gpaw[j["formula"]] = r["energy_per_atom"]

    # Check if any C3 elemental ref missing from shared cache; compute if needed
    missing_c3 = [e for e in c3["elements"] if e["formula"] not in el_gpaw]
    extra_records = []
    for j in on_hull + polys:
        r = res[j["id"]]
        ef_mp = j["mp_uncorr_e_per_atom"] - sum(frac * mp_el_ref[el] for el, frac in j["comp_frac"].items())
        if r.get("resolved") and all(el in el_gpaw for el in j["comp_frac"]):
            ef_gpaw = r["energy_per_atom"] - sum(frac * el_gpaw[el] for el, frac in j["comp_frac"].items())
            delta = ef_gpaw - ef_mp
            sign_match = (ef_gpaw <= 0) == (ef_mp <= 0)
        else:
            ef_gpaw = delta = sign_match = None
        extra_records.append({
            "id": j["id"], "kind": j["kind"], "formula": j["formula"], "nsites": j["nsites"],
            "resolved": bool(r.get("resolved")),
            "ef_mp_uncorr": round(ef_mp, 5),
            "ef_gpaw": round(ef_gpaw, 5) if ef_gpaw is not None else None,
            "delta_eV_per_atom": round(delta, 5) if delta is not None else None,
            "mp_e_above_hull": round(j["mp_e_above_hull"], 5),
            "sign_match": sign_match,
            "elapsed_s": r.get("elapsed_s"),
            "error": r.get("error"),
        })

    # Polymorph ordering
    on_map = {r["formula"]: r["ef_gpaw"] for r in extra_records if r["kind"] == "on_hull" and r["ef_gpaw"] is not None}
    poly_ok = [r["ef_gpaw"] > on_map[r["formula"]] for r in extra_records if r["kind"] == "polymorph" and r["ef_gpaw"] is not None and r["formula"] in on_map]

    resolved_extra = [r for r in extra_records if r["delta_eV_per_atom"] is not None]
    combined_deltas = [abs(r["delta_eV_per_atom"]) for r in c3["records"] if r["delta_eV_per_atom"] is not None] + [abs(r["delta_eV_per_atom"]) for r in resolved_extra]
    combined_signs = sum(1 for r in c3["records"] if r["sign_match"]) + sum(1 for r in resolved_extra if r["sign_match"])
    combined_total_comp = len(c3["records"]) + len(resolved_extra)

    summary = {
        "settings": c3["settings"],
        "c3_n_total": c3["n_total"],
        "c4_extra_n_total": len(all_jobs),
        "c4_extra_missing_c3_refs": [e["formula"] for e in missing_c3],
        "c4_extra_compounds_resolved": len(resolved_extra),
        "c4_extra_compounds_total": len(extra_records),
        "c4_extra_mae_eV_per_atom": round(sum(abs(r["delta_eV_per_atom"]) for r in resolved_extra) / len(resolved_extra), 5) if resolved_extra else None,
        "c4_extra_max_abs_err_eV_per_atom": round(max(abs(r["delta_eV_per_atom"]) for r in resolved_extra), 5) if resolved_extra else None,
        "c4_extra_sign_match": f"{sum(1 for r in resolved_extra if r['sign_match'])}/{len(resolved_extra)}",
        "c4_extra_polymorph_above_ground": f"{sum(poly_ok)}/{len(poly_ok)}",
        "combined_n_total": c3["n_total"] + len(all_jobs),
        "combined_compounds_resolved": combined_total_comp,
        "combined_mae_eV_per_atom": round(sum(combined_deltas) / len(combined_deltas), 5) if combined_deltas else None,
        "combined_max_abs_err_eV_per_atom": round(max(combined_deltas), 5) if combined_deltas else None,
        "combined_sign_match": f"{combined_signs}/{combined_total_comp}",
        "extra_elements": [{"id": j["id"], "formula": j["formula"], "nsites": j["nsites"], "resolved": res[j["id"]].get("resolved"), "elapsed_s": res[j["id"]].get("elapsed_s"), "error": res[j["id"]].get("error")} for j in elems],
        "extra_records": extra_records,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("extra_elements", "extra_records")}, indent=2))


if __name__ == "__main__":
    main()
