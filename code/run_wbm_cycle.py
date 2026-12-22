#!/usr/bin/env python3
"""Run Cycle 1 and Cycle 2 on WBM (<=40 sites) with MACE-MP-0 (Appendix E & G).

Supports resumable chunked relaxation, blind commitment (hashes written BEFORE
reading WBM labels), and post-commitment evaluation.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import hashlib
import itertools
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import defaultdict

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats_lib

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WBM_INIT = os.path.join(BASE, "data", "cache", "wbm-init-structs.jsonl.gz")
WBM_SUM = os.path.join(BASE, "data", "cache", "wbm-summary.csv.gz")
MP_ELEM_REF = os.path.join(BASE, "data", "cache", "mp-elemental-reference-entries.json.gz")
MP_PATH = os.path.join(BASE, "data", "cache", "mp.jsonl")
MACE_MODEL = os.path.join(BASE, "data", "cache", "2023-12-03-mace-128-L1_epoch-199.model")

# Standard Materials Project GGA+U Hubbard U values (oxide/fluoride only)
MP_U = {"Co": 3.32, "Cr": 3.7, "Fe": 5.3, "Mn": 3.9, "Mo": 4.38, "Ni": 6.2, "V": 3.25, "W": 6.2}

_CALC = None
_COMPAT = None
_ELEM_REFS = None


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_wbm_ids_le40() -> list[str]:
    cache_path = os.path.join(BASE, "data", "cache", "wbm_ids_le40.txt")
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]
    ids = []
    with gzip.open(WBM_SUM, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                if int(float(row["n_sites"])) <= 40:
                    ids.append(row["material_id"])
            except Exception:
                continue
    ids.sort()
    with open(cache_path, "w", encoding="utf-8") as f:
        f.write("\n".join(ids) + "\n")
    return ids


def get_cycle_draw(cycle: int) -> tuple[list[str], list[int]]:
    """Return (1000 drawn WBM IDs, 50 random-arm 0-based indices in range(50, 980))."""
    l_all = get_wbm_ids_le40()
    c1_ids = random.Random(7351).sample(l_all, 1000)
    if cycle == 1:
        rand_idx = random.Random(7352).sample(range(50, 980), 50)
        return c1_ids, rand_idx
    if cycle == 2:
        c1_set = set(c1_ids)
        l_rem = [x for x in l_all if x not in c1_set]
        c2_ids = random.Random(7352).sample(l_rem, 1000)
        rand_idx = random.Random(7353).sample(range(50, 980), 50)
        return c2_ids, rand_idx
    raise ValueError("cycle must be 1 or 2")


def _init_worker() -> None:
    import warnings
    warnings.filterwarnings("ignore")
    import torch
    from mace.calculators import MACECalculator
    from pymatgen.entries.compatibility import MaterialsProject2020Compatibility

    torch.set_num_threads(1)
    torch.set_default_dtype(torch.float64)
    global _CALC, _COMPAT, _ELEM_REFS
    _CALC = MACECalculator(model_paths=MACE_MODEL, device="cpu", default_dtype="float64")
    _COMPAT = MaterialsProject2020Compatibility(check_potcar=False)
    with gzip.open(MP_ELEM_REF, "rt", encoding="utf-8") as f:
        er = json.load(f)
    _ELEM_REFS = {
        el: (v["energy"] + v.get("correction", 0.0)) / sum(v["composition"].values())
        for el, v in er.items()
    }


def _relax_one(item: dict) -> dict:
    import warnings
    warnings.filterwarnings("ignore")
    from ase.filters import FrechetCellFilter
    from ase.optimize import FIRE
    from pymatgen.core import Structure
    from pymatgen.entries.computed_entries import ComputedStructureEntry
    from pymatgen.io.ase import AseAtomsAdaptor

    t0 = time.time()
    mid = item["material_id"]
    try:
        struct = Structure.from_dict(item["initial_structure"])
        atoms = AseAtomsAdaptor.get_atoms(struct)
        atoms.calc = _CALC
        ecf = FrechetCellFilter(atoms)
        opt = FIRE(ecf, logfile=None)
        converged = bool(opt.run(fmax=0.05, steps=500))
        nsteps = int(opt.nsteps)
        e_tot = float(atoms.get_potential_energy())
        forces = atoms.get_forces()
        fmax = float(((forces ** 2).sum(axis=1) ** 0.5).max()) if len(atoms) else 0.0
        rel_struct = AseAtomsAdaptor.get_structure(atoms)
        comp = rel_struct.composition
        is_ox_f = any(el.symbol in ("O", "F") for el in comp.elements)
        u_els = {el.symbol: MP_U[el.symbol] for el in comp.elements if el.symbol in MP_U} if is_ox_f else {}
        params = {
            "run_type": "GGA+U" if (is_ox_f and u_els) else "GGA",
            "is_hubbard": bool(is_ox_f and u_els),
            "hubbards": u_els,
        }
        cse = ComputedStructureEntry(rel_struct, e_tot, parameters=params)
        proc = _COMPAT.process_entry(cse)
        e_corr = proc.energy if proc is not None else e_tot
        e_ref = sum(amt * _ELEM_REFS[el] for el, amt in comp.get_el_amt_dict().items())
        e_form = (e_corr - e_ref) / comp.num_atoms
        return {
            "id": mid,
            "formula": comp.reduced_formula,
            "elements": sorted(el.symbol for el in comp.elements),
            "nsites": int(len(atoms)),
            "num_atoms": float(comp.num_atoms),
            "converged": converged,
            "steps": nsteps,
            "energy_uncorr_eV": e_tot,
            "energy_mp2020_eV": float(e_corr),
            "energy_mp2020_per_atom": float(e_corr / comp.num_atoms),
            "e_form_pred": float(e_form),
            "fmax": fmax,
            "elapsed_s": round(time.time() - t0, 3),
            "error": None,
        }
    except Exception as exc:
        return {
            "id": mid,
            "formula": "",
            "elements": [],
            "nsites": 0,
            "num_atoms": 0.0,
            "converged": False,
            "steps": 0,
            "energy_uncorr_eV": None,
            "energy_mp2020_eV": None,
            "energy_mp2020_per_atom": None,
            "e_form_pred": None,
            "fmax": None,
            "elapsed_s": round(time.time() - t0, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def run_chunk(cycle: int, chunk: int, workers: int) -> None:
    c_ids, _ = get_cycle_draw(cycle)
    cache_path = os.path.join(BASE, "data", "cache", f"cycle{cycle}_mace.jsonl")
    done = set()
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done.add(json.loads(line)["id"])
    todo_ids = [x for x in c_ids if x not in done][:chunk]
    print(f"Cycle {cycle}: {len(done)}/1000 cached; running {len(todo_ids)} structures on {workers} workers...", flush=True)
    if not todo_ids:
        return
    todo_set = set(todo_ids)
    items = []
    with gzip.open(WBM_INIT, "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["material_id"] in todo_set:
                items.append(d)
                if len(items) == len(todo_set):
                    break
    items.sort(key=lambda x: x["material_id"])
    t0 = time.time()
    n_conv = 0
    n_err = 0
    with open(cache_path, "a", encoding="utf-8") as out_f:
        with mp.Pool(processes=workers, initializer=_init_worker) as pool:
            for i, res in enumerate(pool.imap_unordered(_relax_one, items), 1):
                out_f.write(json.dumps(res) + "\n")
                out_f.flush()
                if res["converged"]:
                    n_conv += 1
                if res["error"]:
                    n_err += 1
                if i % 25 == 0 or i == len(items):
                    print(f"  [{i}/{len(items)}] conv={n_conv} err={n_err} elapsed={time.time()-t0:.1f}s", flush=True)
    print(f"Cycle {cycle} chunk finished: +{len(items)} (total cached={len(done)+len(items)}/1000) in {time.time()-t0:.1f}s", flush=True)


def compute_cycle2_ehull(rows: list[dict]) -> None:
    """Compute predicted e_above_hull against MP 2023-02-07 (mp.jsonl)."""
    from pymatgen.analysis.phase_diagram import PDEntry, PhaseDiagram
    from pymatgen.core import Composition

    needed_els = {el for r in rows if r["elements"] for el in r["elements"]}
    print(f"Loading mp.jsonl subsets for {len(needed_els)} elements...", flush=True)
    t0 = time.time()
    by_cs: dict[frozenset[str], list[PDEntry]] = defaultdict(list)
    with open(MP_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            els = frozenset(d["species"])
            if not els.issubset(needed_els):
                continue
            comp = Composition(d["formula"])
            by_cs[els].append(PDEntry(comp, d["corrected_energy_per_atom"] * comp.num_atoms, name=d["id"]))
    print(f"Indexed {sum(len(v) for v in by_cs.values())} MP entries across {len(by_cs)} chemsys in {time.time()-t0:.1f}s", flush=True)

    pd_cache: dict[frozenset[str], PhaseDiagram] = {}
    for r in rows:
        if r["energy_mp2020_eV"] is None:
            r["e_hull_pred"] = None
            continue
        els = frozenset(r["elements"])
        if els not in pd_cache:
            ents = []
            el_list = sorted(els)
            for k in range(1, len(el_list) + 1):
                for sub in itertools.combinations(el_list, k):
                    ents.extend(by_cs.get(frozenset(sub), ()))
            pd_cache[els] = PhaseDiagram(ents) if ents else None
        pd = pd_cache[els]
        if pd is None:
            r["e_hull_pred"] = None
            continue
        try:
            comp = Composition(r["formula"])
            e_per_at = float(r["energy_mp2020_per_atom"])
            r["e_hull_pred"] = float(e_per_at - pd.get_hull_energy_per_atom(comp))
        except Exception:
            r["e_hull_pred"] = None


def commit_cycle(cycle: int) -> None:
    """Rank all 1,000 relaxed candidates and write commitment BEFORE reading WBM labels."""
    c_ids, rand_idx = get_cycle_draw(cycle)
    cache_path = os.path.join(BASE, "data", "cache", f"cycle{cycle}_mace.jsonl")
    by_id = {}
    with open(cache_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                by_id[r["id"]] = r
    rows = [by_id[mid] for mid in c_ids if mid in by_id]
    if len(rows) != 1000:
        raise SystemExit(f"Cycle {cycle}: expected 1000 cached rows, found {len(rows)}")

    if cycle == 2:
        compute_cycle2_ehull(rows)
        key_name = "e_hull_pred"
        rank_qty = "predicted energy above hull (MP 2023-02-07 reference, MP2020 corrected)"
    else:
        key_name = "e_form_pred"
        rank_qty = "predicted formation energy per atom (MP2020 corrected)"

    # Non-converged ranked last (Appendix E)
    def sort_key(r: dict):
        val = r.get(key_name)
        ok = bool(r["converged"] and val is not None)
        return (0 if ok else 1, float(val) if val is not None else 9999.0, r["id"])

    rows.sort(key=sort_key)
    for i, r in enumerate(rows):
        r["rank_0based"] = i
        r["rank"] = i + 1

    top_ids = [r["id"] for r in rows[:50]]
    bot_ids = [r["id"] for r in rows[-20:]]
    rand_ids = [rows[idx]["id"] for idx in rand_idx]

    out_dir = os.path.join(BASE, "data", "cycles", f"cycle{cycle}")
    os.makedirs(out_dir, exist_ok=True)

    design_md = f"""# Cycle {cycle} Protocol Record (Pre-Label Commitment)

- **P0 (Space):** 1,000 WBM structures with ≤40 initial sites drawn without labels (`random.Random({7350+cycle})`, Cycle 2 disjoint from Cycle 1). Model: `MACE-MP-0` medium (`2023-12-03-mace-128-L1_epoch-199.model`, SHA-256 `01bfe22100139f424713cf921144e5509cbe353d67aa9fa1be9c6e1e0ed35845`, `float64`), ASE `FIRE` on `FrechetCellFilter` (`fmax = 0.05 eV/A`, max 500 steps), MP2020 compatibility (`GGA+U` for O/F oxides with standard MP U values).
- **P1 (Ranking):** Ranked ascending by {rank_qty}; ties broken by WBM ID; non-converged structures ranked last. Arms: top 50 (ranks 1–50), random 50 drawn from 0-based ranks 50–979 (`random.Random({7351+cycle})`), bottom 20 (ranks 981–1000).
- **P2 (Tiers):**
  - **T1:** Stable fraction (`e_above_hull_mp2020_corrected_ppd_mp <= 0`) among top 50 ≥ 0.40.
  - **T2:** MAE over top 50 ≤ 0.10 eV/atom (Cycle 1: formation energy; Cycle 2: hull distance).
- **P3 (Falsifiers):**
  - **F1:** One-sided Fisher exact test (top 50 stable > random 50 stable) fails to reach `p < 0.05`.
  - **F2:** Within-top-50 Spearman ρ between predicted and DFT hull distance < 0.20.
  - **F3:** Bottom 20 stable fraction ≥ random 50 stable fraction.
- **P4 (Reporting):** All 120 arm outcomes and all 1,000 relaxation convergence counts reported.
- **R (Commitment):** Local commit hash & UTC timestamp recorded in `commitment.json` before WBM labels are opened.
"""
    design_path = os.path.join(out_dir, "DESIGN.md")
    with open(design_path, "w", encoding="utf-8") as f:
        f.write(design_md)

    ranked_path = os.path.join(out_dir, "ranked_list.json")
    ranked_payload = {
        "cycle": cycle,
        "ranking_quantity": key_name,
        "n_total": len(rows),
        "n_converged": sum(1 for r in rows if r["converged"]),
        "n_errors": sum(1 for r in rows if r["error"]),
        "top50_ids": top_ids,
        "random50_ids": rand_ids,
        "random50_0based_indices": rand_idx,
        "bottom20_ids": bot_ids,
        "ranked": [
            {
                "rank": r["rank"],
                "id": r["id"],
                "formula": r["formula"],
                "nsites": r["nsites"],
                "converged": r["converged"],
                "steps": r["steps"],
                "e_form_pred": r["e_form_pred"],
                "e_hull_pred": r.get("e_hull_pred"),
                "fmax": r["fmax"],
            }
            for r in rows
        ],
    }
    with open(ranked_path, "w", encoding="utf-8") as f:
        json.dump(ranked_payload, f, indent=2)

    commit_payload = {
        "cycle": cycle,
        "committed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "hashes": {
            "DESIGN.md": sha256_file(design_path),
            "ranked_list.json": sha256_file(ranked_path),
            "run_wbm_cycle.py": sha256_file(os.path.abspath(__file__)),
        },
        "note": "Committed strictly before reading WBM label columns (e_above_hull_mp2020_corrected_ppd_mp, e_form_per_atom_mp2020_corrected).",
    }
    commit_path = os.path.join(out_dir, "commitment.json")
    with open(commit_path, "w", encoding="utf-8") as f:
        json.dump(commit_payload, f, indent=2)
    print(f"COMMITTED Cycle {cycle}: {commit_payload['hashes']}")


def evaluate_cycle(cycle: int) -> None:
    """Verify commitment hashes, THEN unseal WBM labels ONLY for the 120 arm IDs."""
    out_dir = os.path.join(BASE, "data", "cycles", f"cycle{cycle}")
    with open(os.path.join(out_dir, "commitment.json"), encoding="utf-8") as f:
        cm = json.load(f)
    verified = {}
    for fn, exp_h in cm["hashes"].items():
        fp = os.path.join(BASE, "code", fn) if fn.endswith(".py") else os.path.join(out_dir, fn)
        got = sha256_file(fp)
        verified[fn] = (got == exp_h)
        if got != exp_h:
            raise SystemExit(f"HASH MISMATCH for {fn}: {got} != {exp_h}")
    receipt = {
        "cycle": cycle,
        "verified_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "committed_utc": cm["committed_utc"],
        "hashes_verified": verified,
        "all_ok": all(verified.values()),
    }
    with open(os.path.join(out_dir, "reviewer_receipt.json"), "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=2)

    with open(os.path.join(out_dir, "ranked_list.json"), encoding="utf-8") as f:
        rl = json.load(f)
    arm_ids = set(rl["top50_ids"]) | set(rl["random50_ids"]) | set(rl["bottom20_ids"])
    ranked_by_id = {r["id"]: r for r in rl["ranked"]}

    # Unseal WBM labels ONLY for arm_ids
    labels = {}
    with gzip.open(WBM_SUM, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            mid = row["material_id"]
            if mid in arm_ids:
                labels[mid] = {
                    "e_above_hull": float(row["e_above_hull_mp2020_corrected_ppd_mp"]),
                    "e_form": float(row["e_form_per_atom_mp2020_corrected"]),
                }

    def arm_stats(ids: list[str]) -> dict:
        st = [1 if labels[i]["e_above_hull"] <= 0.0 else 0 for i in ids]
        return {"n": len(ids), "stable": sum(st), "frac": sum(st) / len(ids)}

    top_st = arm_stats(rl["top50_ids"])
    rnd_st = arm_stats(rl["random50_ids"])
    bot_st = arm_stats(rl["bottom20_ids"])

    # T2: MAE on top 50 (C1: e_form; C2: e_hull)
    t2_errs = []
    for mid in rl["top50_ids"]:
        r = ranked_by_id[mid]
        pred = r["e_form_pred"] if cycle == 1 else r["e_hull_pred"]
        true = labels[mid]["e_form"] if cycle == 1 else labels[mid]["e_above_hull"]
        if pred is not None:
            t2_errs.append(abs(pred - true))
    t2_mae = sum(t2_errs) / len(t2_errs)

    # F1: one-sided Fisher exact (top stable > random stable)
    f1_p = stats_lib.fisher_exact_one_sided(
        top_st["stable"], top_st["n"] - top_st["stable"],
        rnd_st["stable"], rnd_st["n"] - rnd_st["stable"],
        alternative="greater",
    )

    # F2: within-top-50 Spearman between predicted ranking score and DFT hull distance
    preds_top = [ranked_by_id[i]["e_form_pred"] if cycle == 1 else ranked_by_id[i]["e_hull_pred"] for i in rl["top50_ids"]]
    hulls_top = [labels[i]["e_above_hull"] for i in rl["top50_ids"]]
    f2_rho = stats_lib.spearman_rho(preds_top, hulls_top)

    # Exploratory all-120 correlations
    arm_list = rl["top50_ids"] + rl["random50_ids"] + rl["bottom20_ids"]
    ef_pred_120 = [ranked_by_id[i]["e_form_pred"] for i in arm_list if ranked_by_id[i]["e_form_pred"] is not None]
    ef_true_120 = [labels[i]["e_form"] for i in arm_list if ranked_by_id[i]["e_form_pred"] is not None]
    eh_true_120 = [labels[i]["e_above_hull"] for i in arm_list if ranked_by_id[i]["e_form_pred"] is not None]
    exploratory = {
        "ef_pred_vs_true_rho_120": stats_lib.spearman_rho(ef_pred_120, ef_true_120),
        "ef_pred_vs_true_mae_120": sum(abs(a - b) for a, b in zip(ef_pred_120, ef_true_120)) / len(ef_pred_120),
        "ef_true_vs_ehull_rho_120": stats_lib.spearman_rho(ef_true_120, eh_true_120),
    }

    outcome = {
        "cycle": cycle,
        "n_converged_of_1000": rl["n_converged"],
        "n_errors": rl["n_errors"],
        "top50": top_st,
        "random50": rnd_st,
        "bottom20": bot_st,
        "T1": {"value": top_st["frac"], "threshold": 0.40, "pass": top_st["frac"] >= 0.40},
        "T2": {"value": t2_mae, "threshold": 0.10, "pass": t2_mae <= 0.10},
        "F1": {"p_one_sided": f1_p, "fired": f1_p >= 0.05},
        "F2": {"spearman_rho_top50": f2_rho, "fired": f2_rho < 0.20},
        "F3": {"bottom_frac": bot_st["frac"], "random_frac": rnd_st["frac"], "fired": bot_st["frac"] >= rnd_st["frac"]},
        "exploratory_120": exploratory,
        "arm_records": [
            {
                "arm": "top" if mid in rl["top50_ids"] else ("random" if mid in rl["random50_ids"] else "bottom"),
                "id": mid,
                "rank": ranked_by_id[mid]["rank"],
                "formula": ranked_by_id[mid]["formula"],
                "converged": ranked_by_id[mid]["converged"],
                "e_form_pred": ranked_by_id[mid]["e_form_pred"],
                "e_hull_pred": ranked_by_id[mid]["e_hull_pred"],
                "e_form_wbm": labels[mid]["e_form"],
                "e_above_hull_wbm": labels[mid]["e_above_hull"],
            }
            for mid in arm_list
        ],
    }
    with open(os.path.join(out_dir, "outcome.json"), "w", encoding="utf-8") as f:
        json.dump(outcome, f, indent=2)
    print(json.dumps({k: v for k, v in outcome.items() if k != "arm_records"}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycle", type=int, required=True, choices=[1, 2])
    ap.add_argument("--chunk", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--evaluate", action="store_true")
    args = ap.parse_args()
    if args.chunk > 0:
        run_chunk(args.cycle, args.chunk, args.workers)
    if args.commit:
        commit_cycle(args.cycle)
    if args.evaluate:
        evaluate_cycle(args.cycle)


if __name__ == "__main__":
    main()
