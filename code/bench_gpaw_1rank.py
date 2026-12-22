#!/usr/bin/env python3
"""1-rank GPAW timing & accuracy calibration (run via /usr/bin/python3, OMP=1, 4 parallel workers).

Tests 3 fidelity modes on the 4 structures in data/cycles/bench_gpaw_inputs.json:
  Mode A: PW(520), d=3.5, relax(fmax=0.03, steps=80) + fresh SP (paper exact)
  Mode B: PW(400), d=2.5, relax(fmax=0.05, steps=20) + fresh SP (moderate relax)
  Mode C: PW(400), d=2.5, relax_steps=0 (single-point on pre-relaxed geometry)
"""
from __future__ import annotations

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

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN_PATH = os.path.join(BASE, "data", "cycles", "bench_gpaw_inputs.json")
OUT_PATH = os.path.join(BASE, "data", "cycles", "bench_gpaw_1rank.json")
WORKER = os.path.join(BASE, "code", "gpaw_worker.py")

MODES = [
    ("mode_A_PW520_d3.5_r80", 520, 3.5, 80, 0.03),
    ("mode_B_PW400_d2.5_r20", 400, 2.5, 20, 0.05),
    ("mode_C_PW400_d2.5_sp", 400, 2.5, 0, 0.05),
    ("mode_D_PW350_d2.0_sp", 350, 2.0, 0, 0.05),
]


def _run_task(args):
    mode_name, ecut, kdens, rsteps, fmax_r, entry, timeout_s = args
    payload = {
        "job": {
            "id": f"{mode_name}_{entry['tag']}",
            "kind": "bench",
            "formula": entry["formula"],
            "nsites": entry["nsites"],
            "atoms": {
                "symbols": entry["symbols"],
                "positions": entry["positions"],
                "cell": entry["cell"],
                "pbc": entry["pbc"],
            },
        },
        "ecut": ecut,
        "kdens": kdens,
        "relax_steps": rsteps,
        "fmax_relax": fmax_r,
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
        json.dump(payload, tf)
        in_p = tf.name
    out_p = in_p + ".out.json"
    env = os.environ.copy()
    env["OMP_NUM_THREADS"] = "1"
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["MKL_NUM_THREADS"] = "1"
    t0 = time.time()
    try:
        subprocess.run(
            [sys.executable, WORKER, "--single-in", in_p, "--single-out", out_p],
            env=env,
            timeout=timeout_s,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        res = json.load(open(out_p, encoding="utf-8"))
    except subprocess.TimeoutExpired:
        res = {"id": payload["job"]["id"], "formula": entry["formula"], "nsites": entry["nsites"], "resolved": False, "energy_per_atom": None, "elapsed_s": timeout_s, "error": f"timeout>{timeout_s}s"}
    except Exception as exc:
        res = {"id": payload["job"]["id"], "formula": entry["formula"], "nsites": entry["nsites"], "resolved": False, "energy_per_atom": None, "elapsed_s": round(time.time() - t0, 2), "error": str(exc)}
    finally:
        for p in (in_p, out_p):
            try:
                os.remove(p)
            except OSError:
                pass
    res["mode"] = mode_name
    res["tag"] = entry["tag"]
    res["mp_energy_per_atom"] = entry["mp_energy_per_atom"]
    if res.get("energy_per_atom") is not None:
        res["delta_vs_mp_eV_per_atom"] = round(res["energy_per_atom"] - entry["mp_energy_per_atom"], 5)
    return res


def main() -> None:
    entries = json.load(open(IN_PATH, encoding="utf-8"))
    all_res = []
    for mode_name, ecut, kdens, rsteps, fmax_r in MODES:
        print(f"=== {mode_name} ===", flush=True)
        t0 = time.time()
        tasks = [(mode_name, ecut, kdens, rsteps, fmax_r, e, 120) for e in entries]
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            rows = list(ex.map(_run_task, tasks))
        wall = round(time.time() - t0, 2)
        for r in rows:
            print(f"  {r['tag']:8s} {r['formula']:10s} ({r['nsites']:2d}at): ok={r.get('resolved')} t={r.get('elapsed_s')}s steps={r.get('relax_steps')} e/at={r.get('energy_per_atom')} dMP={r.get('delta_vs_mp_eV_per_atom')} err={r.get('error')}", flush=True)
        ok_t = [r["elapsed_s"] for r in rows if r.get("elapsed_s") is not None]
        mean_t = sum(ok_t) / len(ok_t)
        print(f"  wall={wall}s mean_1core={mean_t:.1f}s extrap_590jobs_4cores={590*mean_t/4/60:.1f}min", flush=True)
        all_res.extend(rows)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(all_res, f, indent=2)
    print("Saved", OUT_PATH, flush=True)


if __name__ == "__main__":
    main()
