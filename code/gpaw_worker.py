#!/usr/bin/env python3
"""Parallel 1-rank GPAW DFT worker pool (run via /usr/bin/python3, OMP_NUM_THREADS=1).

Each job relaxes a pre-relaxed MACE structure with BFGS + FrechetCellFilter/ExpCellFilter,
then performs a fresh single-point evaluation. Uses per-job subprocess isolation with a
hard timeout so a single pathological cell cannot stall the pool.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time

os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"


def _choose_symmetry(atoms, ecut: int) -> tuple[dict, float]:
    """Return ({}, blowup) if symmetry-enforced FFT grid grows <=1.5x, else ({'point_group': False}, blowup)."""
    import numpy as np
    from gpaw import PW
    from gpaw.symmetry import Symmetry
    from gpaw.utilities.gpts import get_number_of_grid_points

    syms = atoms.get_chemical_symbols()
    uniq = {s: i for i, s in enumerate(sorted(set(syms)))}
    ids = [uniq[s] for s in syms]
    cell_bohr = atoms.cell.array / 0.529177210903
    sym = Symmetry(ids, cell_bohr, atoms.pbc)
    sym.analyze(atoms.get_scaled_positions())
    n_no = get_number_of_grid_points(cell_bohr, h=0.20, mode=PW(ecut))
    try:
        n_sy = get_number_of_grid_points(cell_bohr, h=0.20, mode=PW(ecut), symmetry=sym)
        blowup = float(np.prod(n_sy)) / float(np.prod(n_no))
    except Exception:
        return {"point_group": False}, 99.0
    if blowup <= 1.5:
        return {}, blowup
    return {"point_group": False}, blowup


def _run_single_job_inline(payload: dict) -> dict:
    from ase import Atoms
    from ase.build import niggli_reduce
    from ase.optimize import BFGS
    from gpaw import GPAW, FermiDirac, PW

    try:
        from ase.filters import FrechetCellFilter
        flt_cls = FrechetCellFilter
    except ImportError:
        from ase.constraints import ExpCellFilter
        flt_cls = ExpCellFilter

    job = payload["job"]
    ecut = payload["ecut"]
    kdens = payload["kdens"]
    relax_steps = payload["relax_steps"]
    fmax_relax = payload["fmax_relax"]
    conv_cfg = payload.get("convergence")
    ad = job["atoms"]
    t0 = time.time()

    def make_calc(mixer_retry: bool = False, sym_cfg: dict | None = None):
        kw = dict(
            mode=PW(ecut),
            xc="PBE",
            kpts={"density": kdens, "gamma": True},
            spinpol=False,
            occupations=FermiDirac(0.10 if mixer_retry else 0.05),
            maxiter=300,
            symmetry={} if sym_cfg is None else sym_cfg,
            txt=None,
        )
        if conv_cfg:
            kw["convergence"] = conv_cfg
        if mixer_retry:
            from gpaw import Mixer
            kw["mixer"] = Mixer(0.05, 5, 100)
        return GPAW(**kw)

    def attempt(mixer_retry: bool, sym_cfg: dict, blowup: float) -> dict:
        atoms = Atoms(symbols=ad["symbols"], positions=ad["positions"], cell=ad["cell"], pbc=ad["pbc"])
        niggli_reduce(atoms)
        if relax_steps > 0:
            atoms.calc = make_calc(mixer_retry, sym_cfg)
            flt = flt_cls(atoms)
            opt = BFGS(flt, logfile=None, maxstep=0.1)
            opt.run(fmax=fmax_relax, steps=relax_steps)
            nsteps = int(opt.nsteps)
        else:
            nsteps = 0
        sp_atoms = atoms.copy()
        sp_atoms.calc = make_calc(mixer_retry, sym_cfg)
        e_sp = float(sp_atoms.get_potential_energy())
        if relax_steps == 0:
            fmax_final = None
            resolved = True
        else:
            forces = sp_atoms.get_forces()
            fmax_final = float(((forces ** 2).sum(axis=1) ** 0.5).max()) if len(sp_atoms) else 0.0
            resolved = fmax_final <= 0.10
        return {
            "id": job["id"],
            "kind": job["kind"],
            "formula": job["formula"],
            "nsites": len(sp_atoms),
            "ecut": ecut,
            "kdens": kdens,
            "relax_steps": nsteps,
            "retry": mixer_retry,
            "no_pg_sym": bool(sym_cfg.get("point_group") is False),
            "grid_blowup": round(blowup, 2),
            "energy_eV": e_sp,
            "energy_per_atom": e_sp / len(sp_atoms),
            "fmax_final": fmax_final,
            "resolved": resolved,
            "elapsed_s": round(time.time() - t0, 2),
            "error": None if resolved else f"fmax={fmax_final:.4f}>0.10",
        }

    # Pre-reduce once to pick safe symmetry without FFT grid blowup
    try:
        a0 = Atoms(symbols=ad["symbols"], positions=ad["positions"], cell=ad["cell"], pbc=ad["pbc"])
        niggli_reduce(a0)
        auto_sym, blowup = _choose_symmetry(a0, ecut)
    except Exception:
        auto_sym, blowup = {"point_group": False}, 99.0

    errs = []
    try:
        return attempt(False, auto_sym, blowup)
    except Exception as exc0:
        errs.append(f"(mix=False,sym={auto_sym}) {type(exc0).__name__}: {exc0}")
        fallbacks = ([(False, {"point_group": False}), (True, auto_sym), (True, {"point_group": False})]
                     if auto_sym == {} else [(True, {"point_group": False})])
        for mixer_retry, sym_cfg in fallbacks:
            try:
                return attempt(mixer_retry, sym_cfg, blowup)
            except Exception as exc1:
                errs.append(f"(mix={mixer_retry},sym={sym_cfg}) {type(exc1).__name__}: {exc1}")
    return {
        "id": job["id"],
        "kind": job["kind"],
        "formula": job["formula"],
        "nsites": job["nsites"],
        "ecut": ecut,
        "kdens": kdens,
        "relax_steps": 0,
        "retry": True,
        "no_pg_sym": True,
        "grid_blowup": round(blowup, 2),
        "energy_eV": None,
        "energy_per_atom": None,
        "fmax_final": None,
        "resolved": False,
        "elapsed_s": round(time.time() - t0, 2),
        "error": " | ".join(errs[:2]),
    }


def _run_subprocess(args_tuple):
    payload, timeout_s = args_tuple
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
        json.dump(payload, tf)
        in_path = tf.name
    out_path = in_path + ".out.json"
    env = os.environ.copy()
    env["OMP_NUM_THREADS"] = "1"
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["MKL_NUM_THREADS"] = "1"
    try:
        subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--single-in", in_path, "--single-out", out_path],
            env=env,
            timeout=timeout_s,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        return json.load(open(out_path, encoding="utf-8"))
    except subprocess.TimeoutExpired:
        j = payload["job"]
        return {"id": j["id"], "kind": j["kind"], "formula": j["formula"], "nsites": j["nsites"], "resolved": False, "energy_eV": None, "energy_per_atom": None, "fmax_final": None, "elapsed_s": timeout_s, "error": f"timeout>{timeout_s}s"}
    except Exception as exc:
        j = payload["job"]
        return {"id": j["id"], "kind": j["kind"], "formula": j["formula"], "nsites": j["nsites"], "resolved": False, "energy_eV": None, "energy_per_atom": None, "fmax_final": None, "elapsed_s": 0.0, "error": f"subproc: {exc}"}
    finally:
        for p in (in_path, out_path):
            try:
                os.remove(p)
            except OSError:
                pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs")
    ap.add_argument("--out")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--chunk", type=int, default=0)
    ap.add_argument("--single-in")
    ap.add_argument("--single-out")
    args = ap.parse_args()

    if args.single_in:
        payload = json.load(open(args.single_in, encoding="utf-8"))
        res = _run_single_job_inline(payload)
        with open(args.single_out, "w", encoding="utf-8") as f:
            json.dump(res, f)
        return

    spec = json.load(open(args.jobs, encoding="utf-8"))
    done = set()
    if os.path.exists(args.out):
        with open(args.out, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done.add(json.loads(line)["id"])
    todo_all = [j for j in spec["jobs"] if j["id"] not in done]
    todo = todo_all[: args.chunk] if args.chunk and args.chunk > 0 else todo_all
    print(f"GPAW pool: {len(done)} done, {len(todo_all)} remaining (running {len(todo)}) on {args.workers} workers (ecut={spec['ecut']}, kdens={spec['kdens']}, relax_steps={spec['relax_steps']}, convergence={spec.get('convergence')})", flush=True)
    if not todo:
        return
    t0 = time.time()
    tasks = [
        (
            {
                "job": j,
                "ecut": spec["ecut"],
                "kdens": spec["kdens"],
                "relax_steps": spec["relax_steps"],
                "fmax_relax": spec["fmax_relax"],
                "convergence": spec.get("convergence"),
            },
            args.timeout,
        )
        for j in todo
    ]
    n_res = 0
    with open(args.out, "a", encoding="utf-8") as wf:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for i, res in enumerate(ex.map(_run_subprocess, tasks), 1):
                wf.write(json.dumps(res) + "\n")
                wf.flush()
                if res.get("resolved"):
                    n_res += 1
                if i % 10 == 0 or i == len(todo):
                    print(f"  [{i}/{len(todo)}] resolved={n_res}/{i} last={res['formula']}({res['nsites']}at, {res.get('elapsed_s')}s, ok={res.get('resolved')}) elapsed={time.time()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
