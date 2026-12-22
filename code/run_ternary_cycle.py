#!/usr/bin/env python3
"""Cycle 3 and Cycle 4 held-out ternary discovery pipeline (Appendix E & G).

Subcommands:
  --cycle 3|4 --prepare     Enumerate novel eligible formulas, <=6 prototype substitutions,
                            and all unique MP reference phases (<=16 sites, <=0.02 eV/atom polymorph fallback).
  --cycle 3|4 --mace        Relax all candidate substitutions + reference phases with MACE-MP-0 (resumable).
  --cycle 3|4 --commit      Rank by predicted hull distance (MP hull reference from MACE-relaxed phases),
                            draw arms, write DESIGN.md, ranked_list.json, commitment.json BEFORE DFT.
  --cycle 3|4 --dft         Run GPAW DFT (parallel 1-rank processes, OMP_NUM_THREADS=1) on arm members
                            and the arm pool's reference phases (resumable).
  --cycle 3|4 --evaluate    Verify commitment hashes, compute hull distances, T1/T2/F1/F2/F3,
                            permutation & Mann-Whitney U tests, and write outcome.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import itertools
import json
import multiprocessing as mp
import os
import random
import subprocess
import sys
import time
from collections import defaultdict

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stats_lib

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MP_PATH = os.path.join(BASE, "data", "cache", "mp.jsonl")
WBM_SUM_PATH = os.path.join(BASE, "data", "cache", "wbm-summary.csv.gz")
MACE_MODEL = os.path.join(BASE, "data", "cache", "2023-12-03-mace-128-L1_epoch-199.model")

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

CYCLE_CFG = {
    3: {"groups": C3_GROUPS, "els": C3_ELS, "require_any": None, "top_n": 30, "rand_n": 30, "bot_n": 10, "rand_seed": 7355, "max_subs": 6},
    4: {"groups": C4_GROUPS, "els": C4_ELS, "require_any": C4_NEW_ELS, "top_n": 80, "rand_n": 80, "bot_n": 30, "rand_seed": 7455, "max_subs": 6},
}

_CALC = None


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _cycle_dir(cycle: int) -> str:
    d = os.path.join(BASE, "data", "cycles", f"cycle{cycle}")
    os.makedirs(d, exist_ok=True)
    return d


def _struct_from_mp(d: dict) -> dict:
    return {
        "cell": d["cell"],
        "species": d["species"],
        "coords": d["coords"],  # fractional in mp.jsonl? verify dynamically below
        "coords_are_cartesian": False,
    }


def prepare_cycle(cycle: int) -> None:
    import csv
    import gzip
    from pymatgen.core import Composition, Structure

    cfg = CYCLE_CFG[cycle]
    groups = cfg["groups"]
    el_set = cfg["els"]
    require_any = cfg["require_any"]
    max_subs = cfg["max_subs"]

    el_to_group = {e: g for g in groups for e in g}

    print(f"Preparing Cycle {cycle}: loading mp.jsonl...", flush=True)
    mp_rows = []
    by_cs: dict[frozenset[str], list[dict]] = defaultdict(list)
    known = set()
    with open(MP_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            comp = Composition(d["formula"])
            rf = comp.reduced_formula
            els = frozenset(el.symbol for el in comp.elements)
            d["_comp"] = comp
            d["_rf"] = rf
            d["_els"] = els
            d["_nsites"] = len(d["species"])
            mp_rows.append(d)
            by_cs[els].append(d)
            known.add(rf)

    with gzip.open(WBM_SUM_PATH, "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            known.add(Composition(row["formula"]).reduced_formula)

    # Check coordinates key in mp.jsonl
    sample0 = mp_rows[0]
    coord_key = "coords" if "coords" in sample0 else ("frac_coords" if "frac_coords" in sample0 else None)
    has_struct = "structure" in sample0
    print(f"mp.jsonl keys: {sorted(k for k in sample0 if not k.startswith('_'))}", flush=True)

    def extract_atoms_dict(d: dict) -> dict:
        if has_struct:
            st = Structure.from_dict(d["structure"])
        elif "lattice" in d and "frac_coords" in d:
            st = Structure(d["lattice"], d["species"], d["frac_coords"], coords_are_cartesian=False)
        elif coord_key is not None and "cell" in d:
            st = Structure(d["cell"], d["species"], d[coord_key], coords_are_cartesian=False)
        else:
            raise KeyError(f"Cannot build Structure from keys: {list(d.keys())}")
        return {
            "symbols": [sp.symbol for sp in st.species],
            "positions": st.cart_coords.tolist(),
            "cell": st.lattice.matrix.tolist(),
            "pbc": [True, True, True],
        }

    # Pre-index eligible reference phase selection per chemsys subset
    def get_hull_refs_for_subset(sub_fs: frozenset[str]) -> list[dict] | None:
        entries = by_cs.get(sub_fs, ())
        hull = [e for e in entries if e.get("e_above_hull") is not None and e["e_above_hull"] <= 1e-9]
        if not hull:
            return []
        by_rf: dict[str, list[dict]] = defaultdict(list)
        for h in hull:
            by_rf[h["_rf"]].append(h)
        chosen = []
        for rf, hlist in sorted(by_rf.items()):
            small = [h for h in hlist if h["_nsites"] <= 16]
            if small:
                # Choose lowest energy_per_atom (or smallest id for determinism)
                small.sort(key=lambda e: (e["corrected_energy_per_atom"], e["id"]))
                chosen.append(small[0])
            else:
                polys = [
                    e for e in entries
                    if e["_rf"] == rf and e["_nsites"] <= 16
                    and e.get("e_above_hull") is not None and e["e_above_hull"] <= 0.02
                ]
                if not polys:
                    return None
                polys.sort(key=lambda e: (e["e_above_hull"], e["corrected_energy_per_atom"], e["id"]))
                chosen.append(polys[0])
        return chosen

    subset_refs_cache: dict[frozenset[str], list[dict] | None] = {}

    def chemsys_refs(els3: frozenset[str]) -> list[dict] | None:
        out = []
        els_list = sorted(els3)
        for r in range(1, len(els_list) + 1):
            for sub in itertools.combinations(els_list, r):
                sub_fs = frozenset(sub)
                if sub_fs not in subset_refs_cache:
                    subset_refs_cache[sub_fs] = get_hull_refs_for_subset(sub_fs)
                sr = subset_refs_cache[sub_fs]
                if sr is None:
                    return None
                out.extend(sr)
        return out

    prototypes = [
        d for d in mp_rows
        if d.get("e_above_hull") is not None and d["e_above_hull"] <= 1e-9
        and len(d["_els"]) == 3
        and d.get("run_type") == "GGA"
        and d["_nsites"] <= 8
        and d["_els"].issubset(el_set)
    ]
    prototypes.sort(key=lambda d: d["id"])

    # Build formula -> list of (proto_id, mapping_dict)
    formula_subs: dict[str, list[tuple[str, dict[str, str]]]] = defaultdict(list)
    formula_els: dict[str, frozenset[str]] = {}
    proto_by_id = {p["id"]: p for p in prototypes}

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
            if rf in known:
                continue
            mapping = dict(zip(orig_els, new_els))
            if rf not in formula_els:
                formula_els[rf] = frozenset(new_els)
            formula_subs[rf].append((p["id"], mapping))

    # Filter eligible formulas & collect reference phases
    eligible_formulas = {}
    ref_phases_by_id: dict[str, dict] = {}
    for rf in sorted(formula_els.keys()):
        els3 = formula_els[rf]
        refs = chemsys_refs(els3)
        if refs is None:
            continue
        eligible_formulas[rf] = sorted(els3)
        for ref in refs:
            if ref["id"] not in ref_phases_by_id:
                ad = extract_atoms_dict(ref)
                ref_phases_by_id[ref["id"]] = {
                    "id": ref["id"],
                    "kind": "ref",
                    "formula": ref["_rf"],
                    "elements": sorted(ref["_els"]),
                    "nsites": len(ad["symbols"]),
                    "mp_e_above_hull": ref.get("e_above_hull"),
                    "mp_uncorr_e_per_atom": ref.get("uncorrected_energy_per_atom", ref.get("energy_per_atom")),
                    "mp_corr_e_per_atom": ref.get("corrected_energy_per_atom"),
                    "atoms": ad,
                }

    # Build candidate substitution structures (up to max_subs per formula, deterministic)
    cand_items = []
    for rf in sorted(eligible_formulas.keys()):
        subs = formula_subs[rf]
        # Prefer prototypes with fewest sites then smallest mp_id, deterministic
        subs_sorted = sorted(subs, key=lambda x: (proto_by_id[x[0]]["_nsites"], x[0], tuple(sorted(x[1].items()))))
        chosen_subs = subs_sorted[:max_subs]
        for idx, (pid, mapping) in enumerate(chosen_subs):
            p = proto_by_id[pid]
            ad = extract_atoms_dict(p)
            new_syms = [mapping[s] for s in ad["symbols"]]
            # Verify formula matches rf
            if Composition("".join(new_syms)).reduced_formula != rf:
                raise RuntimeError(f"Substitution mismatch for {rf}: {new_syms}")
            cand_items.append({
                "id": f"c{cycle}_{rf}_s{idx}_{pid}",
                "kind": "cand",
                "formula": rf,
                "sub_idx": idx,
                "proto_id": pid,
                "mapping": mapping,
                "elements": eligible_formulas[rf],
                "nsites": len(new_syms),
                "atoms": {
                    "symbols": new_syms,
                    "positions": ad["positions"],
                    "cell": ad["cell"],
                    "pbc": ad["pbc"],
                },
            })

    # Write prepared inputs to data/cache/
    prep_dir = os.path.join(BASE, "data", "cache", f"cycle{cycle}_prep")
    os.makedirs(prep_dir, exist_ok=True)
    with open(os.path.join(prep_dir, "candidates.jsonl"), "w", encoding="utf-8") as f:
        for x in cand_items:
            f.write(json.dumps(x) + "\n")
    with open(os.path.join(prep_dir, "refs.jsonl"), "w", encoding="utf-8") as f:
        for rid in sorted(ref_phases_by_id):
            f.write(json.dumps(ref_phases_by_id[rid]) + "\n")
    meta = {
        "cycle": cycle,
        "prototypes": len(prototypes),
        "eligible_formulas": len(eligible_formulas),
        "eligible_chem_systems": len({tuple(v) for v in eligible_formulas.values()}),
        "n_cand_subs": len(cand_items),
        "n_ref_phases": len(ref_phases_by_id),
        "max_subs_per_formula": max_subs,
    }
    with open(os.path.join(prep_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print(json.dumps(meta, indent=2), flush=True)


def _init_mace() -> None:
    import warnings
    warnings.filterwarnings("ignore")
    import torch
    from mace.calculators import MACECalculator
    torch.set_num_threads(1)
    torch.set_default_dtype(torch.float64)
    global _CALC
    _CALC = MACECalculator(model_paths=MACE_MODEL, device="cpu", default_dtype="float64")


def _mace_relax_one(item: dict) -> dict:
    import warnings
    warnings.filterwarnings("ignore")
    from ase import Atoms
    from ase.filters import FrechetCellFilter
    from ase.optimize import FIRE

    t0 = time.time()
    try:
        ad = item["atoms"]
        atoms = Atoms(symbols=ad["symbols"], positions=ad["positions"], cell=ad["cell"], pbc=ad["pbc"])
        atoms.calc = _CALC
        ecf = FrechetCellFilter(atoms)
        opt = FIRE(ecf, logfile=None)
        conv = bool(opt.run(fmax=0.05, steps=500))
        e_tot = float(atoms.get_potential_energy())
        forces = atoms.get_forces()
        fmax = float(((forces ** 2).sum(axis=1) ** 0.5).max()) if len(atoms) else 0.0
        return {
            "id": item["id"],
            "kind": item["kind"],
            "formula": item["formula"],
            "elements": item["elements"],
            "nsites": len(atoms),
            "converged": conv,
            "steps": int(opt.nsteps),
            "energy_eV": e_tot,
            "energy_per_atom": e_tot / len(atoms),
            "fmax": fmax,
            "elapsed_s": round(time.time() - t0, 3),
            "relaxed_atoms": {
                "symbols": atoms.get_chemical_symbols(),
                "positions": atoms.get_positions().tolist(),
                "cell": atoms.get_cell().array.tolist(),
                "pbc": [bool(x) for x in atoms.get_pbc()],
            },
            "error": None,
        }
    except Exception as exc:
        return {
            "id": item["id"],
            "kind": item["kind"],
            "formula": item["formula"],
            "elements": item["elements"],
            "nsites": item["nsites"],
            "converged": False,
            "steps": 0,
            "energy_eV": None,
            "energy_per_atom": None,
            "fmax": None,
            "elapsed_s": round(time.time() - t0, 3),
            "relaxed_atoms": None,
            "error": f"{type(exc).__name__}: {exc}",
        }


def run_mace(cycle: int, workers: int, chunk: int) -> None:
    prep_dir = os.path.join(BASE, "data", "cache", f"cycle{cycle}_prep")
    out_path = os.path.join(BASE, "data", "cache", f"cycle{cycle}_mace.jsonl")
    done = set()
    if os.path.exists(out_path):
        with open(out_path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    done.add(json.loads(line)["id"])
    all_items = []
    for fn in ("refs.jsonl", "candidates.jsonl"):
        with open(os.path.join(prep_dir, fn), encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    d = json.loads(line)
                    if d["id"] not in done:
                        all_items.append(d)
    if chunk > 0:
        all_items = all_items[:chunk]
    print(f"Cycle {cycle} MACE: {len(done)} already done; running {len(all_items)} on {workers} workers...", flush=True)
    if not all_items:
        return
    t0 = time.time()
    n_conv = 0
    n_err = 0
    with open(out_path, "a", encoding="utf-8") as wf:
        with mp.Pool(processes=workers, initializer=_init_mace) as pool:
            for i, res in enumerate(pool.imap_unordered(_mace_relax_one, all_items), 1):
                wf.write(json.dumps(res) + "\n")
                wf.flush()
                n_conv += int(res["converged"])
                n_err += int(res["error"] is not None)
                if i % 100 == 0 or i == len(all_items):
                    print(f"  [{i}/{len(all_items)}] conv={n_conv} err={n_err} elapsed={time.time()-t0:.1f}s", flush=True)
    print(f"Cycle {cycle} MACE chunk finished in {time.time()-t0:.1f}s (total cached={len(done)+len(all_items)})", flush=True)


def commit_cycle(cycle: int) -> None:
    from pymatgen.analysis.phase_diagram import PDEntry, PhaseDiagram
    from pymatgen.core import Composition

    cfg = CYCLE_CFG[cycle]
    prep_dir = os.path.join(BASE, "data", "cache", f"cycle{cycle}_prep")
    mace_path = os.path.join(BASE, "data", "cache", f"cycle{cycle}_mace.jsonl")
    meta = json.load(open(os.path.join(prep_dir, "meta.json"), encoding="utf-8"))

    by_id = {}
    with open(mace_path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                by_id[r["id"]] = r

    refs = [r for r in by_id.values() if r["kind"] == "ref"]
    cands = [r for r in by_id.values() if r["kind"] == "cand"]
    assert len(refs) == meta["n_ref_phases"], f"refs {len(refs)} != {meta['n_ref_phases']}"
    assert len(cands) == meta["n_cand_subs"], f"cands {len(cands)} != {meta['n_cand_subs']}"

    refs_by_cs: dict[frozenset[str], list[dict]] = defaultdict(list)
    for r in refs:
        refs_by_cs[frozenset(r["elements"])].append(r)

    # For each formula, keep the lowest MACE energy_per_atom converged substitution
    cands_by_formula: dict[str, list[dict]] = defaultdict(list)
    for c in cands:
        cands_by_formula[c["formula"]].append(c)

    ranked = []
    for rf, clist in sorted(cands_by_formula.items()):
        clist.sort(key=lambda c: (0 if (c["converged"] and c["energy_per_atom"] is not None) else 1,
                                  c["energy_per_atom"] if c["energy_per_atom"] is not None else 9999.0,
                                  c["id"]))
        win = clist[0]
        els = frozenset(win["elements"])
        el_list = sorted(els)
        pd_entries = []
        used_ref_ids = []
        for k in range(1, len(el_list) + 1):
            for sub in itertools.combinations(el_list, k):
                for rr in refs_by_cs.get(frozenset(sub), ()):
                    if rr["energy_eV"] is not None:
                        comp = Composition(rr["formula"])
                        pd_entries.append(PDEntry(comp, rr["energy_per_atom"] * comp.num_atoms, name=rr["id"]))
                        used_ref_ids.append(rr["id"])
        pd = PhaseDiagram(pd_entries)
        wcomp = Composition(rf)
        e_hull_pred = float(win["energy_per_atom"] - pd.get_hull_energy_per_atom(wcomp)) if win["converged"] else None
        ranked.append({
            "formula": rf,
            "winning_sub_id": win["id"],
            "n_subs": len(clist),
            "elements": win["elements"],
            "nsites": win["nsites"],
            "converged": win["converged"],
            "mace_energy_per_atom": win["energy_per_atom"],
            "e_hull_pred": e_hull_pred,
            "ref_ids": sorted(set(used_ref_ids)),
        })

    ranked.sort(key=lambda r: (0 if (r["converged"] and r["e_hull_pred"] is not None) else 1,
                               r["e_hull_pred"] if r["e_hull_pred"] is not None else 9999.0,
                               r["formula"]))
    for i, r in enumerate(ranked):
        r["rank"] = i + 1

    n = len(ranked)
    top_n, rand_n, bot_n = cfg["top_n"], cfg["rand_n"], cfg["bot_n"]
    top = ranked[:top_n]
    bot = ranked[-bot_n:]
    rand_idx = random.Random(cfg["rand_seed"]).sample(range(top_n, n - bot_n), rand_n)
    rnd = [ranked[i] for i in rand_idx]

    needed_refs = sorted({rid for r in (top + rnd + bot) for rid in r["ref_ids"]})

    out_dir = _cycle_dir(cycle)
    f3_text = (
        "F3: bottom-arm stable fraction ≥ random-arm stable fraction (evaluated across unresolved corners)."
        if cycle == 3
        else "F3: bottom-arm DFT hull distances fail to exceed random-arm at one-sided Mann–Whitney U `p < 0.05` (evaluated across unresolved bounds)."
    )
    design_md = f"""# Cycle {cycle} Ternary Discovery Protocol Record (Pre-DFT Commitment)

- **P0 (Space):** {n} novel eligible ternary formulas absent from Materials Project (`mp.jsonl`, 142,666 entries) and WBM (256,963 entries), generated by same-group element substitutions into GGA ternary hull prototypes (≤8 sites, nonmagnetic, no +U, no gaseous elemental references). Up to {cfg['max_subs']} substitutions per formula relaxed with `MACE-MP-0` medium (`float64`, `FIRE` `FrechetCellFilter`, `fmax=0.05 eV/A`, 500 steps); lowest-energy substitution retained per formula (and passed directly to DFT). Total MACE relaxations: {len(cands)} candidates + {len(refs)} reference phases.
- **P1 (Ranking & Arms):** Ranked ascending by MACE predicted energy above hull (against MACE-relaxed reference phases; ties by formula). Arms: top {top_n} (ranks 1–{top_n}), random {rand_n} from 0-based ranks {top_n}–{n - bot_n - 1} (`random.Random({cfg['rand_seed']})`), bottom {bot_n} (ranks {n - bot_n + 1}–{n}). Unique reference phases required for the {top_n + rand_n + bot_n} arm members: {len(needed_refs)}.
- **P2 (Tiers):** T1: top-arm DFT stable fraction (`e_above_hull <= 0`) ≥ 0.30. T2: top-arm MAE (predicted vs DFT hull distance) ≤ 0.10 eV/atom (unresolved excluded).
- **P3 (Falsifiers):** F1: one-sided Fisher exact (top > random stable) fails `p < 0.05`. F2: Spearman ρ < 0.30 over all resolved unsealed arm candidates (top + random + bottom). {f3_text}
- **P4 (Reporting):** All {top_n + rand_n + bot_n} arm outcomes and all unresolved candidates/reference failures reported; unresolved candidates counted all-stable and all-unstable (verdict `"undetermined"` if both differ).
- **DFT labeling settings:** Recorded in `dft_config.json` and `outcome.json` (GPAW 24.1.0 PBE, PAW, Fermi–Dirac 0.05 eV, spin-paired, Niggli-reduced cell, grid-safe symmetry `blowup<=1.5 -> {{}}` else `{{"point_group": False}}`, OpenBLAS serial BLAS, reference phases from MP structures, candidates from winning MACE-relaxed structures).
"""
    design_path = os.path.join(out_dir, "DESIGN.md")
    with open(design_path, "w", encoding="utf-8") as f:
        f.write(design_md)

    ranked_path = os.path.join(out_dir, "ranked_list.json")
    payload = {
        "cycle": cycle,
        "n_formulas": n,
        "n_mace_candidates": len(cands),
        "n_mace_candidates_converged": sum(1 for c in cands if c["converged"]),
        "n_mace_refs": len(refs),
        "n_mace_refs_converged": sum(1 for r in refs if r["converged"]),
        "top_formulas": [r["formula"] for r in top],
        "random_formulas": [r["formula"] for r in rnd],
        "random_0based_indices": rand_idx,
        "bottom_formulas": [r["formula"] for r in bot],
        "arm_ref_ids": needed_refs,
        "ranked": ranked,
    }
    with open(ranked_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    commit_payload = {
        "cycle": cycle,
        "committed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "hashes": {
            "DESIGN.md": sha256_file(design_path),
            "ranked_list.json": sha256_file(ranked_path),
            "run_ternary_cycle.py": sha256_file(os.path.abspath(__file__)),
        },
        "note": "Committed strictly before starting any GPAW DFT calculation for this cycle.",
    }
    commit_path = os.path.join(out_dir, "commitment.json")
    with open(commit_path, "w", encoding="utf-8") as f:
        json.dump(commit_payload, f, indent=2)
    print(f"COMMITTED Cycle {cycle}: {n} formulas, arms={top_n}/{rand_n}/{bot_n}, refs_needed={len(needed_refs)}", flush=True)
    print(json.dumps(commit_payload["hashes"], indent=2), flush=True)


def run_dft(
    cycle: int,
    ecut: int,
    kdens: float,
    relax_steps: int,
    workers: int,
    fmax_relax: float = 0.03,
    max_retry_sec: int = 300,
    ref_cache: str | None = None,
    convergence: dict | None = None,
    chunk: int = 0,
) -> None:
    """Invoke system /usr/bin/python3 GPAW worker pool (1 rank per process, OMP=1)."""
    out_dir = _cycle_dir(cycle)
    rl = json.load(open(os.path.join(out_dir, "ranked_list.json"), encoding="utf-8"))
    arm_fset = set(rl["top_formulas"]) | set(rl["random_formulas"]) | set(rl["bottom_formulas"])
    ref_set = set(rl["arm_ref_ids"])

    # Candidates start from winning MACE-relaxed structures (avoids paper's input-selection bug)
    win_ids = {r["winning_sub_id"] for r in rl["ranked"] if r["formula"] in arm_fset}
    mace_path = os.path.join(BASE, "data", "cache", f"cycle{cycle}_mace.jsonl")
    jobs = []
    with open(mace_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["id"] in win_ids:
                jobs.append({
                    "id": r["id"],
                    "kind": "cand",
                    "formula": r["formula"],
                    "nsites": r["nsites"],
                    "atoms": r["relaxed_atoms"],
                })

    # Reference phases start from their Materials Project structures (Appendix E line 1018)
    refs_prep_path = os.path.join(BASE, "data", "cache", f"cycle{cycle}_prep", "refs.jsonl")
    with open(refs_prep_path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r["id"] in ref_set:
                jobs.append({
                    "id": r["id"],
                    "kind": "ref",
                    "formula": r["formula"],
                    "nsites": r["nsites"],
                    "atoms": r["atoms"],
                })
    # Sort smallest cells first so throughput is visible early
    jobs.sort(key=lambda j: (j["nsites"], j["kind"], j["id"]))

    dft_in = os.path.join(BASE, "data", "cache", f"cycle{cycle}_dft_jobs.json")
    dft_out = os.path.join(BASE, "data", "cache", f"cycle{cycle}_dft_results.jsonl")
    spec_payload = {"ecut": ecut, "kdens": kdens, "relax_steps": relax_steps, "fmax_relax": fmax_relax, "jobs": jobs}
    if convergence:
        spec_payload["convergence"] = convergence
    with open(dft_in, "w", encoding="utf-8") as f:
        json.dump(spec_payload, f)

    # Seed dft_out from shared ref_cache if provided
    if ref_cache and os.path.exists(ref_cache):
        existing_ids = set()
        if os.path.exists(dft_out):
            with open(dft_out, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        existing_ids.add(json.loads(line)["id"])
        seeded = 0
        with open(ref_cache, encoding="utf-8") as rf, open(dft_out, "a", encoding="utf-8") as wf:
            for line in rf:
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec["id"] in ref_set and rec["id"] not in existing_ids and rec.get("resolved"):
                    wf.write(json.dumps(rec) + "\n")
                    existing_ids.add(rec["id"])
                    seeded += 1
        if seeded:
            print(f"Seeded {seeded} resolved reference phases from {ref_cache}", flush=True)

    cfg_path = os.path.join(out_dir, "dft_config.json")
    if not os.path.exists(cfg_path):
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({
                "ecut": ecut,
                "kdens": kdens,
                "relax_steps": relax_steps,
                "fmax_relax": fmax_relax,
                "convergence": convergence,
                "niggli_reduce": True,
                "symmetry": "auto (blowup<=1.5 -> {}, else {'point_group': False})",
                "n_jobs": len(jobs),
                "n_arm_refs": len(ref_set),
                "n_arm_cands": len(win_ids),
                "ref_start": "Materials Project structure (refs.jsonl)",
                "cand_start": "Winning MACE-relaxed structure",
                "ref_cache": ref_cache,
            }, f, indent=2)

    worker_script = os.path.join(BASE, "code", "gpaw_worker.py")
    cmd = ["/usr/bin/python3", worker_script, "--jobs", dft_in, "--out", dft_out, "--workers", str(workers), "--timeout", str(max_retry_sec)]
    if chunk and chunk > 0:
        cmd += ["--chunk", str(chunk)]
    print("Running:", " ".join(cmd), flush=True)
    subprocess.check_call(cmd)

    # Sync newly computed resolved ref entries back to shared ref_cache
    if ref_cache:
        cached_ids = set()
        if os.path.exists(ref_cache):
            with open(ref_cache, encoding="utf-8") as rf:
                for line in rf:
                    if line.strip():
                        cached_ids.add(json.loads(line)["id"])
        added = 0
        with open(dft_out, encoding="utf-8") as df, open(ref_cache, "a", encoding="utf-8") as rf:
            for line in df:
                if not line.strip():
                    continue
                rec = json.loads(line)
                if rec.get("kind") == "ref" and rec.get("resolved") and rec["id"] not in cached_ids:
                    rf.write(json.dumps(rec) + "\n")
                    cached_ids.add(rec["id"])
                    added += 1
        print(f"Synced +{added} resolved reference phases to {ref_cache}", flush=True)


def evaluate_cycle(cycle: int) -> None:
    from pymatgen.analysis.phase_diagram import PDEntry, PhaseDiagram
    from pymatgen.core import Composition

    out_dir = _cycle_dir(cycle)
    cm = json.load(open(os.path.join(out_dir, "commitment.json"), encoding="utf-8"))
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

    rl = json.load(open(os.path.join(out_dir, "ranked_list.json"), encoding="utf-8"))
    dft_out = os.path.join(BASE, "data", "cache", f"cycle{cycle}_dft_results.jsonl")
    dft = {}
    with open(dft_out, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                dft[r["id"]] = r

    ranked_by_f = {r["formula"]: r for r in rl["ranked"]}
    arm_records = []
    for arm, flist in [("top", rl["top_formulas"]), ("random", rl["random_formulas"]), ("bottom", rl["bottom_formulas"])]:
        for rf in flist:
            info = ranked_by_f[rf]
            cres = dft.get(info["winning_sub_id"])
            ref_res = [dft.get(rid) for rid in info["ref_ids"]]
            cand_ok = bool(cres and cres.get("resolved"))
            refs_ok = all(rr and rr.get("resolved") for rr in ref_res)
            if cand_ok and refs_ok:
                ents = []
                for rr in ref_res:
                    c = Composition(rr["formula"])
                    ents.append(PDEntry(c, rr["energy_per_atom"] * c.num_atoms, name=rr["id"]))
                pd = PhaseDiagram(ents)
                wc = Composition(rf)
                eh = float(cres["energy_per_atom"] - pd.get_hull_energy_per_atom(wc))
                status = "resolved"
            else:
                eh = None
                status = "unresolved_cand" if not cand_ok else "unresolved_ref"
            arm_records.append({
                "arm": arm,
                "rank": info["rank"],
                "formula": rf,
                "winning_sub_id": info["winning_sub_id"],
                "nsites": info["nsites"],
                "e_hull_pred": info["e_hull_pred"],
                "e_hull_dft": eh,
                "status": status,
                "stable": (eh <= 0.0) if eh is not None else None,
            })

    def arm_bounds(arm_name: str) -> dict:
        recs = [x for x in arm_records if x["arm"] == arm_name]
        st = sum(1 for x in recs if x["stable"] is True)
        unres = sum(1 for x in recs if x["stable"] is None)
        return {"n": len(recs), "stable_resolved": st, "unresolved": unres, "stable_min": st, "stable_max": st + unres}

    top_b = arm_bounds("top")
    rnd_b = arm_bounds("random")
    bot_b = arm_bounds("bottom")

    # T1: threshold 0.30 for Cycles 3 & 4; unresolved all-unstable (min) vs all-stable (max)
    t1_lo = top_b["stable_min"] / top_b["n"] >= 0.30
    t1_hi = top_b["stable_max"] / top_b["n"] >= 0.30
    t1_verdict = "pass" if (t1_lo and t1_hi) else ("fail" if (not t1_lo and not t1_hi) else "undetermined")

    # T2 on resolved top members; F2 on ALL resolved unsealed arm candidates (top + random + bottom)
    top_res = [x for x in arm_records if x["arm"] == "top" and x["e_hull_dft"] is not None]
    all_res = [x for x in arm_records if x["e_hull_dft"] is not None]
    t2_mae = sum(abs(x["e_hull_pred"] - x["e_hull_dft"]) for x in top_res) / len(top_res)
    f2_rho_all = stats_lib.spearman_rho([x["e_hull_pred"] for x in all_res], [x["e_hull_dft"] for x in all_res])
    f2_rho_top = stats_lib.spearman_rho([x["e_hull_pred"] for x in top_res], [x["e_hull_dft"] for x in top_res])

    # F1: Fisher exact across 2x2 extremes (all-unstable / all-stable for top & random -> 4 corners)
    f1_ps = []
    for ts in (top_b["stable_min"], top_b["stable_max"]):
        for rs in (rnd_b["stable_min"], rnd_b["stable_max"]):
            p = stats_lib.fisher_exact_one_sided(ts, top_b["n"] - ts, rs, rnd_b["n"] - rs, alternative="greater")
            f1_ps.append(p)
    f1_fired_all = all(p >= 0.05 for p in f1_ps)
    f1_fired_none = all(p < 0.05 for p in f1_ps)
    f1_verdict = "fired" if f1_fired_all else ("not_fired" if f1_fired_none else "undetermined")

    # F3: Cycle 3 checks bottom_stable_frac >= random_stable_frac across 4 unresolved corners;
    #     Cycle 4 checks one-sided Mann-Whitney U (bottom DFT hull distances > random DFT hull distances, p < 0.05).
    if cycle == 3:
        f3_corners = []
        for bs in (bot_b["stable_min"], bot_b["stable_max"]):
            for rs in (rnd_b["stable_min"], rnd_b["stable_max"]):
                f3_corners.append((bs / bot_b["n"]) >= (rs / rnd_b["n"]))
        f3_verdict = "fired" if all(f3_corners) else ("not_fired" if not any(f3_corners) else "undetermined")
        f3_payload = {
            "rule": "bottom_stable_frac >= random_stable_frac",
            "bottom_min_frac": bot_b["stable_min"] / bot_b["n"],
            "bottom_max_frac": bot_b["stable_max"] / bot_b["n"],
            "random_min_frac": rnd_b["stable_min"] / rnd_b["n"],
            "random_max_frac": rnd_b["stable_max"] / rnd_b["n"],
            "verdict": f3_verdict,
        }
    else:
        bot_vals = [x["e_hull_dft"] for x in arm_records if x["arm"] == "bottom" and x["e_hull_dft"] is not None]
        rnd_vals = [x["e_hull_dft"] for x in arm_records if x["arm"] == "random" and x["e_hull_dft"] is not None]
        f3_u, f3_p = stats_lib.mann_whitney_u_one_sided(bot_vals, rnd_vals, alternative="greater")
        f3_verdict = "fired" if f3_p >= 0.05 else "not_fired"
        if bot_b["unresolved"] > 0 or rnd_b["unresolved"] > 0:
            hi_bot = bot_vals + [-10.0] * bot_b["unresolved"]
            hi_rnd = rnd_vals + [10.0] * rnd_b["unresolved"]
            _, p_worst = stats_lib.mann_whitney_u_one_sided(hi_bot, hi_rnd, alternative="greater")
            lo_bot = bot_vals + [10.0] * bot_b["unresolved"]
            lo_rnd = rnd_vals + [-10.0] * rnd_b["unresolved"]
            _, p_best = stats_lib.mann_whitney_u_one_sided(lo_bot, lo_rnd, alternative="greater")
            f3_verdict = "not_fired" if (p_worst < 0.05 and p_best < 0.05) else ("fired" if (p_worst >= 0.05 and p_best >= 0.05) else "undetermined")
        else:
            p_worst = p_best = f3_p
        f3_payload = {"rule": "mann_whitney_u_bottom_gt_random", "u_stat": f3_u, "p_resolved": f3_p, "p_best": p_best, "p_worst": p_worst, "verdict": f3_verdict}

    # Exploratory: top within 0.05 eV/atom, random within 0.05, bottom within 0.05
    w05 = {}
    for arm_name in ("top", "random", "bottom"):
        rr = [x for x in arm_records if x["arm"] == arm_name and x["e_hull_dft"] is not None]
        w05[arm_name] = f"{sum(1 for x in rr if x['e_hull_dft'] <= 0.05)}/{len(rr)}"

    outcome = {
        "cycle": cycle,
        "dft_config": json.load(open(os.path.join(out_dir, "dft_config.json"), encoding="utf-8")) if os.path.exists(os.path.join(out_dir, "dft_config.json")) else {},
        "top": top_b,
        "random": rnd_b,
        "bottom": bot_b,
        "within_0p05_eV": w05,
        "T1": {"threshold": 0.30, "resolved_frac": top_b["stable_resolved"] / top_b["n"], "verdict": t1_verdict},
        "T2": {"threshold": 0.10, "mae_eV": t2_mae, "n_resolved": len(top_res), "pass": t2_mae <= 0.10},
        "F1": {"p_resolved_only": stats_lib.fisher_exact_one_sided(top_b["stable_resolved"], top_b["n"] - top_b["unresolved"] - top_b["stable_resolved"], rnd_b["stable_resolved"], rnd_b["n"] - rnd_b["unresolved"] - rnd_b["stable_resolved"], "greater"), "p_min": min(f1_ps), "p_max": max(f1_ps), "verdict": f1_verdict},
        "F2": {"threshold": 0.30, "spearman_rho_all": f2_rho_all, "n_resolved_all": len(all_res), "spearman_rho_top_exploratory": f2_rho_top, "n_resolved_top": len(top_res), "fired": f2_rho_all < 0.30},
        "F3": f3_payload,
        "arm_records": arm_records,
    }
    with open(os.path.join(out_dir, "outcome.json"), "w", encoding="utf-8") as f:
        json.dump(outcome, f, indent=2)
    print(json.dumps({k: v for k, v in outcome.items() if k != "arm_records"}, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cycle", type=int, required=True, choices=[3, 4])
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--mace", action="store_true")
    ap.add_argument("--commit", action="store_true")
    ap.add_argument("--dft", action="store_true")
    ap.add_argument("--evaluate", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--chunk", type=int, default=0)
    ap.add_argument("--ecut", type=int, default=400)
    ap.add_argument("--kdens", type=float, default=2.5)
    ap.add_argument("--relax-steps", type=int, default=40)
    ap.add_argument("--fmax-relax", type=float, default=0.05)
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--convergence", default=None, help="JSON dict for GPAW convergence")
    ap.add_argument("--ref-cache", default=None)
    args = ap.parse_args()
    if args.prepare:
        prepare_cycle(args.cycle)
    if args.mace:
        run_mace(args.cycle, args.workers, args.chunk)
    if args.commit:
        commit_cycle(args.cycle)
    if args.dft:
        conv_dict = json.loads(args.convergence) if args.convergence else None
        run_dft(args.cycle, args.ecut, args.kdens, args.relax_steps, args.workers, args.fmax_relax, max_retry_sec=args.timeout, ref_cache=args.ref_cache, convergence=conv_dict, chunk=args.chunk)
    if args.evaluate:
        evaluate_cycle(args.cycle)


if __name__ == "__main__":
    main()
