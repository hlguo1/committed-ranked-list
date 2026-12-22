#!/usr/bin/env python3
"""Benchmark MACE-MP-0 on first 20 Cycle-1 WBM structures (4 CPU workers).

Also verifies MP2020-corrected formation energies against wbm-summary.csv.gz
and prepares 4 representative structures for the GPAW DFT benchmark.
"""
from __future__ import annotations

import csv
import gzip
import json
import multiprocessing as mp
import os
import random
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WBM_INIT = os.path.join(BASE, "data", "cache", "wbm-init-structs.jsonl.gz")
WBM_SUM = os.path.join(BASE, "data", "cache", "wbm-summary.csv.gz")
MP_ELEM_REF = os.path.join(BASE, "data", "cache", "mp-elemental-reference-entries.json.gz")
MP_PATH = os.path.join(BASE, "data", "cache", "mp.jsonl")
MACE_MODEL = os.path.join(BASE, "data", "cache", "2023-12-03-mace-128-L1_epoch-199.model")
OUT_DIR = os.path.join(BASE, "data", "cycles")
os.makedirs(OUT_DIR, exist_ok=True)


_CALC = None
_COMPAT = None
_ELEM_REFS = None


def _init_worker() -> None:
    import torch
    from mace.calculators import MACECalculator
    from pymatgen.entries.compatibility import MaterialsProject2020Compatibility

    torch.set_num_threads(1)
    torch.set_default_dtype(torch.float64)
    global _CALC, _COMPAT, _ELEM_REFS
    _CALC = MACECalculator(model_paths=MACE_MODEL, device="cpu", default_dtype="float64")
    _COMPAT = MaterialsProject2020Compatibility(check_potcar=False)
    with gzip.open(MP_ELEM_REF, "rt", encoding="utf-8") as f:
        _ELEM_REFS = json.load(f)


def _relax_one(item: dict) -> dict:
    from ase.filters import FrechetCellFilter
    from ase.optimize import FIRE
    from pymatgen.core import Structure
    from pymatgen.entries.computed_entries import ComputedStructureEntry
    from pymatgen.io.ase import AseAtomsAdaptor

    t0 = time.time()
    struct = Structure.from_dict(item["initial_structure"])
    atoms = AseAtomsAdaptor.get_atoms(struct)
    atoms.calc = _CALC
    ecf = FrechetCellFilter(atoms)
    opt = FIRE(ecf, logfile=None)
    converged = bool(opt.run(fmax=0.05, steps=500))
    nsteps = int(opt.nsteps)
    e_tot = float(atoms.get_potential_energy())
    fmax = float(((atoms.get_forces() ** 2).sum(axis=1) ** 0.5).max()) if len(atoms) else 0.0
    dt = time.time() - t0

    # MP2020 corrected formation energy
    rel_struct = AseAtomsAdaptor.get_structure(atoms)
    comp = rel_struct.composition
    params = {"run_type": "GGA"}
    if any(el.symbol in ("O", "F") for el in comp.elements):
        # Standard MP GGA+U triggers
        u_els = {"Co", "Cr", "Fe", "Mn", "Mo", "Ni", "V", "W"}
        hub = {el.symbol: 3.0 for el in comp.elements if el.symbol in u_els}
        if hub:
            params["run_type"] = "GGA+U"
            params["hubbards"] = hub
            params["is_hubbard"] = True
    cse = ComputedStructureEntry(rel_struct, e_tot, parameters=params)
    proc = _COMPAT.process_entry(cse)
    e_corr = proc.energy if proc is not None else e_tot
    e_ref = 0.0
    for el, amt in comp.get_el_amt_dict().items():
        ref_ent = _ELEM_REFS[el]
        e_ref += amt * (ref_ent["energy"] / ref_ent["composition"][el] if "composition" in ref_ent else ref_ent["energy_per_atom"])
    e_form = (e_corr - e_ref) / comp.num_atoms

    return {
        "id": item["material_id"],
        "formula": comp.reduced_formula,
        "nsites": len(atoms),
        "converged": converged,
        "steps": nsteps,
        "energy_eV": e_tot,
        "e_form_mace_mp2020": e_form,
        "e_form_wbm_ref": item["e_form_ref"],
        "fmax": fmax,
        "elapsed_s": dt,
        "relaxed_structure": rel_struct.as_dict(),
    }


def main() -> None:
    t0 = time.time()
    # Load WBM summary reference
    wbm_ref = {}
    with gzip.open(WBM_SUM, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                ns = int(float(row["n_sites"]))
                ef = float(row["e_form_per_atom_mp2020_corrected"])
            except Exception:
                continue
            if ns <= 40:
                wbm_ref[row["material_id"]] = ef
    ids_sorted = sorted(wbm_ref.keys())
    draw_ids = set(random.Random(7351).sample(ids_sorted, 20))
    print(f"WBM <=40 sites: {len(ids_sorted)} IDs; drawing 20 (seed=7351) in {time.time()-t0:.1f}s")

    items = []
    with gzip.open(WBM_INIT, "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            mid = d["material_id"]
            if mid in draw_ids:
                d["e_form_ref"] = wbm_ref[mid]
                items.append(d)
                if len(items) == 20:
                    break
    items.sort(key=lambda x: x["material_id"])
    print(f"Loaded {len(items)} WBM structures; nsites={[len(x['initial_structure']['sites']) for x in items]}")

    t_bench = time.time()
    with mp.Pool(processes=4, initializer=_init_worker) as pool:
        results = pool.map(_relax_one, items)
    wall = time.time() - t_bench

    sum_cpu = sum(r["elapsed_s"] for r in results)
    n_conv = sum(1 for r in results if r["converged"])
    errs = [abs(r["e_form_mace_mp2020"] - r["e_form_wbm_ref"]) for r in results]
    mae = sum(errs) / len(errs)
    summary = {
        "n_structures": len(results),
        "n_workers": 4,
        "wall_s": wall,
        "sum_worker_s": sum_cpu,
        "mean_s_per_struct": sum_cpu / len(results),
        "extrap_1000_wall_s": wall * (1000.0 / len(results)),
        "extrap_1000_wall_min": wall * (1000.0 / len(results)) / 60.0,
        "converged": n_conv,
        "e_form_mae_eV_per_atom": mae,
        "per_struct": [{k: v for k, v in r.items() if k != "relaxed_structure"} for r in results],
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "per_struct"}, indent=2))
    with open(os.path.join(OUT_DIR, "bench_mace.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    # Also build 4 representative MP structures for GPAW benchmark (pre-relaxed with MACE)
    # 1) 2-atom elemental ref (e.g. Si or Al or Mg), 2) 4-atom ternary, 3) 8-atom ternary, 4) 12-16-atom ref phase
    C3_ELS = {"Li","Na","K","Rb","Cs","Be","Mg","Ca","Sr","Ba","Sc","Y","Ti","Zr","Hf","Zn","Cd","Al","Ga","In","Si","Ge","Sn","P","As","Sb","Bi","Se","Te","Br","I"}
    picks = {"elem2": None, "tern4": None, "tern8": None, "ref12_16": None}
    with open(MP_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d.get("run_type") != "GGA" or d.get("e_above_hull") is None or d["e_above_hull"] > 1e-9:
                continue
            els = set(d["species"])
            if not els.issubset(C3_ELS):
                continue
            ns = len(d["species"])
            if picks["elem2"] is None and len(els) == 1 and ns == 2:
                picks["elem2"] = d
            elif picks["tern4"] is None and len(els) == 3 and ns == 4:
                picks["tern4"] = d
            elif picks["tern8"] is None and len(els) == 3 and ns == 8:
                picks["tern8"] = d
            elif picks["ref12_16"] is None and len(els) in (2, 3) and 12 <= ns <= 16:
                picks["ref12_16"] = d
            if all(picks.values()):
                break

    # Pre-relax the 4 GPAW benchmark structures with MACE-MP-0
    from pymatgen.core import Structure
    from ase.filters import FrechetCellFilter
    from ase.optimize import FIRE
    from pymatgen.io.ase import AseAtomsAdaptor
    import torch
    from mace.calculators import MACECalculator
    torch.set_num_threads(4)
    torch.set_default_dtype(torch.float64)
    calc = MACECalculator(model_paths=MACE_MODEL, device="cpu", default_dtype="float64")
    gpaw_inputs = []
    for tag, d in picks.items():
        if d is None:
            continue
        st = Structure(d["lattice"], d["species"], d["frac_coords"])
        at = AseAtomsAdaptor.get_atoms(st)
        at.calc = calc
        opt = FIRE(FrechetCellFilter(at), logfile=None)
        opt.run(fmax=0.05, steps=200)
        gpaw_inputs.append({
            "tag": tag,
            "mp_id": d["id"],
            "formula": d["reduced_formula"],
            "nsites": len(at),
            "mp_energy_per_atom": d["energy_per_atom"],
            "mp_formation_energy_per_atom": d["formation_energy_per_atom"],
            "cell": at.get_cell().tolist(),
            "symbols": at.get_chemical_symbols(),
            "positions": at.get_positions().tolist(),
            "pbc": [bool(x) for x in at.get_pbc()],
        })
        print(f"Prepared GPAW bench struct {tag}: {d['id']} {d['reduced_formula']} ({len(at)} atoms)")
    with open(os.path.join(OUT_DIR, "bench_gpaw_inputs.json"), "w", encoding="utf-8") as f:
        json.dump(gpaw_inputs, f, indent=2)


if __name__ == "__main__":
    main()
