#!/usr/bin/env python3
"""Validate and append blind extraction wave JSONs (A and B) to extractions_{a,b}.jsonl.

Usage:
  python3 code/record_wave.py --wave-json /tmp/wave_k.json
where /tmp/wave_k.json has {"a": [...], "b": [...]}.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checker

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE_DIR = os.path.join(BASE, "data", "sample")
OUT_A = os.path.join(SAMPLE_DIR, "extractions_a.jsonl")
OUT_B = os.path.join(SAMPLE_DIR, "extractions_b.jsonl")
ADJ_ELIG = os.path.join(SAMPLE_DIR, "eligibility_adjudications.json")
CLEAN_IDX = os.path.join(BASE, "data", "cache", "sample_fulltext_clean", "index.json")

REQ_KEYS = {
    "id", "eligible", "domain", "record_type", "record_completeness",
    "has_public_presynthesis_record", "committed_before_public_after",
    "space_size_stated", "selection", "tiers", "falsifier_named", "reporting", "quotes",
}


def load_jsonl_map(path: str) -> dict[str, dict]:
    if not os.path.exists(path):
        return {}
    m = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                m[d["id"]] = d
    return m


def save_jsonl_map(path: str, m: dict[str, dict]) -> None:
    idx = json.load(open(CLEAN_IDX, encoding="utf-8"))
    order = {b["id"]: b["shuffle_rank"] for b in idx["built"]}
    rows = sorted(m.values(), key=lambda d: (order.get(d["id"], 999999), d["id"]))
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def validate_one(d: dict, label: str) -> None:
    missing = REQ_KEYS - set(d.keys())
    if missing:
        raise ValueError(f"[{label}] {d.get('id')} missing keys: {missing}")
    if d["selection"] not in {"committed", "uncommitted_ranking", "non_ranking", "not_described"}:
        raise ValueError(f"[{label}] {d['id']} bad selection: {d['selection']}")
    if d["reporting"] not in {"all", "declared_exclusions_with_results", "declared_exclusions", "missing", "open"}:
        raise ValueError(f"[{label}] {d['id']} bad reporting: {d['reporting']}")
    for t in ("T1", "T2", "T3", "T4"):
        if t not in d["tiers"]:
            raise ValueError(f"[{label}] {d['id']} missing tier {t}")


def summarize() -> None:
    idx = json.load(open(CLEAN_IDX, encoding="utf-8"))
    ma = load_jsonl_map(OUT_A)
    mb = load_jsonl_map(OUT_B)
    adj = json.load(open(ADJ_ELIG, encoding="utf-8")) if os.path.exists(ADJ_ELIG) else {}

    n_pairs = 0
    n_elig = 0
    n_inelig = 0
    splits = []
    agree_marks = 0
    total_marks = 0
    rank_of_100 = None

    for b in idx["built"]:
        wid = b["id"]
        if wid not in ma or wid not in mb:
            continue
        n_pairs += 1
        a, bb = ma[wid], mb[wid]
        ea, eb = bool(a["eligible"]), bool(bb["eligible"])
        if wid in adj:
            el = bool(adj[wid]["eligible"])
        elif ea == eb:
            el = ea
        else:
            el = None
            splits.append((b["shuffle_rank"], wid, ea, eb, b["title"][:65]))
        if el is True:
            n_elig += 1
            if n_elig == 100 and rank_of_100 is None:
                rank_of_100 = (wid, b["shuffle_rank"])
            fa = checker.map_sample_extraction_to_facts(a, record_completeness="full")
            fb = checker.map_sample_extraction_to_facts(bb, record_completeness="full")
            ga = checker.grade_record(fa, record_completeness="full")
            gb = checker.grade_record(fb, record_completeness="full")
            for elem in checker.ELEMENTS:
                total_marks += 1
                if ga[elem] == gb[elem]:
                    agree_marks += 1
        elif el is False:
            n_inelig += 1

    print(f"STATUS: pairs={n_pairs}/{len(idx['built'])}, eligible={n_elig}, ineligible={n_inelig}, unresolved_splits={len(splits)}")
    if total_marks:
        print(f"  raw A-B grade agreement (on eligible so far): {agree_marks}/{total_marks} ({100.0*agree_marks/total_marks:.1f}%)")
    if rank_of_100:
        print(f"  100th ELIGIBLE REACHED AT: {rank_of_100[0]} (shuffle_rank={rank_of_100[1]})")
    for sp in splits:
        print(f"  SPLIT rank={sp[0]} {sp[1]} A={sp[2]} B={sp[3]} | {sp[4]}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wave-json")
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args()
    os.makedirs(SAMPLE_DIR, exist_ok=True)
    if args.wave_json:
        w = json.load(open(args.wave_json, encoding="utf-8"))
        ma = load_jsonl_map(OUT_A)
        mb = load_jsonl_map(OUT_B)
        for d in w["a"]:
            validate_one(d, "A")
            ma[d["id"]] = d
        for d in w["b"]:
            validate_one(d, "B")
            mb[d["id"]] = d
        save_jsonl_map(OUT_A, ma)
        save_jsonl_map(OUT_B, mb)
        print(f"Saved +{len(w['a'])} A and +{len(w['b'])} B records.")
    summarize()


if __name__ == "__main__":
    main()
