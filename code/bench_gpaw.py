#!/usr/bin/env python3
"""GPAW MPI benchmark (run via: mpiexec -n 4 /usr/bin/python3 code/bench_gpaw.py).

Tests 4 pre-relaxed representative Cycle-3 structures under:
  (a) Paper settings: PW(520), xc='PBE', kpts={'density': 3.5, 'gamma': True},
      spinpol=False, FermiDirac(0.05), BFGS FrechetCellFilter fmax=0.03 max 80 steps + fresh SP
  (b) Lighter settings: PW(400), kpts={'density': 2.5, 'gamma': True}, same relax + SP
"""
from __future__ import annotations

import json
import os
import time

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

from ase import Atoms
from ase.constraints import ExpCellFilter
from ase.optimize import BFGS
from gpaw import GPAW, FermiDirac, PW
from gpaw.mpi import rank

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN_PATH = os.path.join(BASE, "data", "cycles", "bench_gpaw_inputs.json")
OUT_PATH = os.path.join(BASE, "data", "cycles", "bench_gpaw.json")


def run_one(entry: dict, mode_name: str, ecut: int, kdens: float) -> dict:
    atoms = Atoms(
        symbols=entry["symbols"],
        positions=entry["positions"],
        cell=entry["cell"],
        pbc=entry["pbc"],
    )
    t0 = time.time()
    calc = GPAW(
        mode=PW(ecut),
        xc="PBE",
        kpts={"density": kdens, "gamma": True},
        spinpol=False,
        occupations=FermiDirac(0.05),
        maxiter=300,
        symmetry={"point_group": False},
        txt=None,
    )
    atoms.calc = calc
    # Check if ExpCellFilter/FrechetCellFilter available in ASE 3.22
    try:
        from ase.filters import FrechetCellFilter
        flt = FrechetCellFilter(atoms)
    except ImportError:
        flt = ExpCellFilter(atoms)
    opt = BFGS(flt, logfile=None, maxstep=0.1)
    conv = bool(opt.run(fmax=0.03, steps=80))
    nsteps = int(opt.nsteps)
    t_relax = time.time() - t0

    # Fresh single point
    t1 = time.time()
    sp_atoms = atoms.copy()
    sp_calc = GPAW(
        mode=PW(ecut),
        xc="PBE",
        kpts={"density": kdens, "gamma": True},
        spinpol=False,
        occupations=FermiDirac(0.05),
        maxiter=300,
        symmetry={"point_group": False},
        txt=None,
    )
    sp_atoms.calc = sp_calc
    e_sp = float(sp_atoms.get_potential_energy())
    t_sp = time.time() - t1

    res = {
        "tag": entry["tag"],
        "mp_id": entry["mp_id"],
        "formula": entry["formula"],
        "nsites": entry["nsites"],
        "mode": mode_name,
        "ecut": ecut,
        "kdens": kdens,
        "converged": conv,
        "relax_steps": nsteps,
        "relax_s": round(t_relax, 2),
        "sp_s": round(t_sp, 2),
        "total_s": round(t_relax + t_sp, 2),
        "e_per_atom_gpaw": e_sp / entry["nsites"],
        "e_per_atom_mp": entry["mp_energy_per_atom"],
    }
    if rank == 0:
        print(f"  [{mode_name}] {entry['tag']:8s} {entry['formula']:12s} ({entry['nsites']:2d} at): "
              f"steps={nsteps:2d} conv={conv} relax={t_relax:.1f}s sp={t_sp:.1f}s total={t_relax+t_sp:.1f}s "
              f"e/at={res['e_per_atom_gpaw']:.4f} (MP={res['e_per_atom_mp']:.4f})", flush=True)
    return res


def main() -> None:
    with open(IN_PATH, encoding="utf-8") as f:
        entries = json.load(f)
    results = []
    for mode_name, ecut, kdens in [("paper_PW520_d3.5", 520, 3.5), ("light_PW400_d2.5", 400, 2.5)]:
        if rank == 0:
            print(f"=== MODE: {mode_name} ===", flush=True)
        for entry in entries:
            try:
                results.append(run_one(entry, mode_name, ecut, kdens))
            except Exception as exc:
                if rank == 0:
                    print(f"  [{mode_name}] {entry['tag']} FAILED: {exc}", flush=True)
                results.append({"tag": entry["tag"], "mode": mode_name, "error": str(exc)})
    if rank == 0:
        with open(OUT_PATH, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print("Saved", OUT_PATH, flush=True)


if __name__ == "__main__":
    main()
