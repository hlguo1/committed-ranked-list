#!/usr/bin/env python3
"""Validate GPAW DFT settings against Materials Project uncorrected PBE formation energies.

Selects 8 on-hull compounds (<=16 sites), 6 above-hull polymorphs (<=16 sites,
0.005 <= e_above_hull <= 0.15 eV/atom), and their unique elemental reference phases
(~13 elements -> ~27 total structures) from mp.jsonl restricted to Cycle 3 elements.
Compares GPAW formation energy per atom against MP uncorrected PBE formation energy
and checks hull-side match (<=0 vs >0 relative to MP reference decomposition).
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import sys
from collections import defaultdict

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP_PATH = os.path.join(BASE, "data", "cache", "mp.jsonl")
WORKER = os.path.join(BASE, "code", "gpaw_worker.py")
OUT_JSON = os.path.join(BASE, "data", "cycles", "gpaw_mp_validation.json")

sys.path.insert(0, os.path.join(BASE, "code"))
from run_ternary_cycle import C3_ELS


def select_27_structures() -> tuple[list[dict], list[dict], list[dict], dict]:
    """Return (8 compounds, 6 polymorphs, elemental refs, full mp_lookup)."""
    from pymatgen.core import Composition, Structure

    elems: dict[str, list[dict]] = defaultdict(list)
    comps_on: list[dict] = []
    comps_poly: list[dict] = []

    with open(MP_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("run_type") != "GGA":
                continue
            els = set(d["species"])
            if not els.issubset(C3_ELS):
                continue
            nsites = len(d["species"])
            if nsites > 12:
                continue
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
            if len(els) == 1 and eh <= 1e-9:
                elems[rec["elements"][0]].append(rec)
            elif len(els) in (2, 3) and eh <= 1e-9 and nsites <= 8:
                comps_on.append(rec)
            elif len(els) in (2, 3) and 0.005 <= eh <= 0.15 and nsites <= 8:
                comps_poly.append(rec)

    # Pick lowest-nsites elemental ground state per element
    best_elem = {}
    for el, lst in elems.items():
        lst.sort(key=lambda r: (r["nsites"], r["mp_corr_e_per_atom"], r["id"]))
        best_elem[el] = lst[0]

    # Build formula -> on-hull ground state lookup
    on_by_rf = {}
    for r in sorted(comps_on, key=lambda x: (x["nsites"], x["mp_corr_e_per_atom"], x["id"])):
        if r["formula"] not in on_by_rf and all(e in best_elem for e in r["elements"]):
            on_by_rf[r["formula"]] = r

    # Pick 6 above-hull polymorphs that have an on-hull partner (so hull-side / ordering is tested directly)
    comps_poly = [r for r in comps_poly if r["formula"] in on_by_rf and all(e in best_elem for e in r["elements"])]
    comps_poly.sort(key=lambda r: (0 if len(r["elements"]) == 3 else 1, r["nsites"], r["id"]))
    chosen_poly: list[dict] = []
    chosen_on: list[dict] = []
    seen_rf: set[str] = set()
    used_els: set[str] = set()
    for r in comps_poly:
        if r["formula"] in seen_rf:
            continue
        cand_els = used_els | set(r["elements"])
        if len(cand_els) <= 13:
            chosen_poly.append(r)
            chosen_on.append(on_by_rf[r["formula"]])
            seen_rf.add(r["formula"])
            used_els = cand_els
            if len(chosen_poly) == 6:
                break
    # Add 2 more ternary on-hull compounds covering new elements up to 13 total
    extra_on = [r for r in on_by_rf.values() if r["formula"] not in seen_rf and len(r["elements"]) == 3]
    extra_on.sort(key=lambda r: (r["nsites"], -len(set(r["elements"]) - used_els), r["id"]))
    for r in extra_on:
        cand_els = used_els | set(r["elements"])
        if len(cand_els) <= 13:
            chosen_on.append(r)
            seen_rf.add(r["formula"])
            used_els = cand_els
            if len(chosen_on) == 8:
                break
    chosen_elems = [best_elem[e] for e in sorted(used_els)]

    def to_atoms(r: dict) -> dict:
        st = Structure(r["lattice"], r["species"], r["frac_coords"], coords_are_cartesian=False)
        return {
            "symbols": [sp.symbol for sp in st.species],
            "positions": st.cart_coords.tolist(),
            "cell": st.lattice.matrix.tolist(),
            "pbc": [True, True, True],
        }

    def pack(r: dict, kind: str) -> dict:
        return {
            "id": r["id"],
            "kind": kind,
            "formula": r["formula"],
            "elements": r["elements"],
            "nsites": r["nsites"],
            "mp_e_above_hull": r["mp_e_above_hull"],
            "mp_uncorr_e_per_atom": r["mp_uncorr_e_per_atom"],
            "comp_frac": r["comp_frac"],
            "atoms": to_atoms(r),
        }

    return (
        [pack(r, "on_hull") for r in chosen_on],
        [pack(r, "polymorph") for r in chosen_poly],
        [pack(r, "element") for r in chosen_elems],
        {e: best_elem[e]["mp_uncorr_e_per_atom"] for e in sorted(used_els)},
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ecut", type=int, default=350)
    ap.add_argument("--kdens", type=float, default=2.0)
    ap.add_argument("--relax-steps", type=int, default=0)
    ap.add_argument("--fmax-relax", type=float, default=0.05)
    ap.add_argument("--convergence", default=None)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--select-only", action="store_true")
    args = ap.parse_args()

    on_hull, polys, elems, mp_el_ref = select_27_structures()
    all_jobs = elems + on_hull + polys
    print(f"Selected {len(on_hull)} on-hull + {len(polys)} polymorphs + {len(elems)} elements = {len(all_jobs)} structures", flush=True)
    print("Elements:", [e["formula"] for e in elems], flush=True)
    print("On-hull:", [(c["formula"], c["nsites"]) for c in on_hull], flush=True)
    print("Polymorphs:", [(c["formula"], c["nsites"], round(c["mp_e_above_hull"], 4)) for c in polys], flush=True)
    if args.select_only:
        return

    conv_cfg = json.loads(args.convergence) if args.convergence else None
    jobs_path = os.path.join(BASE, "data", "cache", "gpaw_mp_val_jobs.json")
    out_path = os.path.join(BASE, "data", "cache", "gpaw_mp_val_results.jsonl")
    if os.path.exists(out_path):
        os.remove(out_path)
    spec = {
        "ecut": args.ecut,
        "kdens": args.kdens,
        "relax_steps": args.relax_steps,
        "fmax_relax": args.fmax_relax,
        "jobs": all_jobs,
    }
    if conv_cfg:
        spec["convergence"] = conv_cfg
    with open(jobs_path, "w", encoding="utf-8") as f:
        json.dump(spec, f)

    cmd = ["/usr/bin/python3", WORKER, "--jobs", jobs_path, "--out", out_path, "--workers", str(args.workers), "--timeout", str(args.timeout)]
    subprocess.check_call(cmd)

    res_by_id = {}
    with open(out_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                res_by_id[r["id"]] = r

    gpaw_el = {e["formula"]: res_by_id[e["id"]]["energy_per_atom"] for e in elems if res_by_id.get(e["id"], {}).get("resolved")}
    rows = []
    errs = []
    side_ok = 0
    side_tot = 0
    for rec in on_hull + polys:
        gr = res_by_id.get(rec["id"], {})
        if not gr.get("resolved") or not all(el in gpaw_el for el in rec["elements"]):
            rows.append({"id": rec["id"], "kind": rec["kind"], "formula": rec["formula"], "resolved": False, "error": gr.get("error")})
            continue
        ef_mp = rec["mp_uncorr_e_per_atom"] - sum(frac * mp_el_ref[el] for el, frac in rec["comp_frac"].items())
        ef_gpaw = gr["energy_per_atom"] - sum(frac * gpaw_el[el] for el, frac in rec["comp_frac"].items())
        diff = ef_gpaw - ef_mp
        errs.append(abs(diff))
        # Compare sign of formation energy (hull side relative to elements)
        mp_below = ef_mp <= 0.0
        gp_below = ef_gpaw <= 0.0
        side_tot += 1
        if mp_below == gp_below:
            side_ok += 1
        rows.append({
            "id": rec["id"],
            "kind": rec["kind"],
            "formula": rec["formula"],
            "nsites": rec["nsites"],
            "resolved": True,
            "ef_mp_uncorr": round(ef_mp, 5),
            "ef_gpaw": round(ef_gpaw, 5),
            "delta_eV_per_atom": round(diff, 5),
            "mp_e_above_hull": round(rec["mp_e_above_hull"], 5),
            "sign_match": mp_below == gp_below,
            "elapsed_s": gr.get("elapsed_s"),
        })

    mae = sum(errs) / len(errs) if errs else None
    max_err = max(errs) if errs else None
    on_e_gpaw = {r["formula"]: res_by_id[r["id"]]["energy_per_atom"] for r in on_hull if res_by_id.get(r["id"], {}).get("resolved")}
    poly_ok = 0
    poly_tot = 0
    for r in polys:
        gr = res_by_id.get(r["id"], {})
        if gr.get("resolved") and r["formula"] in on_e_gpaw:
            poly_tot += 1
            if gr["energy_per_atom"] > on_e_gpaw[r["formula"]]:
                poly_ok += 1
    summary = {
        "settings": {"ecut": args.ecut, "kdens": args.kdens, "relax_steps": args.relax_steps, "fmax_relax": args.fmax_relax, "convergence": conv_cfg, "niggli_reduce": True, "symmetry": "auto (blowup<=1.5 -> {}, else {'point_group': False})"},
        "n_total": len(all_jobs),
        "n_elements": len(elems),
        "n_compounds_resolved": len(errs),
        "n_compounds_total": len(on_hull) + len(polys),
        "formation_energy_mae_eV_per_atom": round(mae, 5) if mae is not None else None,
        "formation_energy_max_abs_err_eV_per_atom": round(max_err, 5) if max_err is not None else None,
        "element_formation_sign_match": f"{side_ok}/{side_tot}",
        "polymorph_above_ground_match": f"{poly_ok}/{poly_tot}",
        "records": rows,
        "elements": [
            {
                "id": e["id"],
                "formula": e["formula"],
                "nsites": e["nsites"],
                "resolved": bool(res_by_id.get(e["id"], {}).get("resolved")),
                "elapsed_s": res_by_id.get(e["id"], {}).get("elapsed_s"),
                "error": res_by_id.get(e["id"], {}).get("error"),
            }
            for e in elems
        ],
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(json.dumps({k: v for k, v in summary.items() if k not in ("records", "elements")}, indent=2), flush=True)


if __name__ == "__main__":
    main()
