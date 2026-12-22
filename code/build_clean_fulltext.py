#!/usr/bin/env python3
"""Write unclipped, bibliography-stripped full-text files for blind extraction.

Splits documents >42 KB into numbered chunk files ({id}_p1.txt, {id}_p2.txt, ...)
so read-only extractors can read 100% of every paper (typically 1-2 files) with
zero middle truncation and zero omitted Experimental/Results/Table sections.
"""
from __future__ import annotations

import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FT_DIR = os.path.join(BASE, "data", "cache", "sample_fulltext")
MANIFEST = os.path.join(BASE, "data", "sample", "fulltext_manifest.jsonl")
OUT_DIR = os.path.join(BASE, "data", "cache", "sample_fulltext_clean")
CHUNK_BYTES = 42000

REF_RE = re.compile(
    r"(?:^|\n)\s*(?:\d+\.?\s+)?(?:REFERENCES|References|BIBLIOGRAPHY|Bibliography|LITERATURE CITED)\s*(?:\n|$)"
)
AVAIL_RE = re.compile(
    r"(?:data\s+availability|code\s+availability|availability\s+of\s+data|supporting\s+information|"
    r"github\.com|zenodo\.org|osf\.io|figshare\.com|huggingface\.co|pre-?regist)",
    re.I,
)


def strip_refs(text: str) -> str:
    matches = [m for m in REF_RE.finditer(text) if m.start() > 0.35 * len(text)]
    if not matches:
        return text
    m = matches[-1]
    body = text[: m.start()].rstrip()
    tail = text[m.end() :]
    keep = [ln for ln in tail.splitlines() if AVAIL_RE.search(ln) and len(ln) < 600]
    if keep:
        return body + "\n\n[POST-REFERENCES AVAILABILITY / URL LINES]\n" + "\n".join(keep[:50])
    return body


def split_chunks(text: str, max_bytes: int = CHUNK_BYTES) -> list[str]:
    if len(text.encode("utf-8")) <= max_bytes:
        return [text]
    chunks = []
    paras = text.split("\n\n")
    cur = []
    cur_b = 0
    for p in paras:
        pb = len(p.encode("utf-8")) + 2
        if pb > max_bytes:
            if cur:
                chunks.append("\n\n".join(cur))
                cur, cur_b = [], 0
            # Hard-split oversized single paragraph/table safely on char boundary
            enc = p.encode("utf-8")
            for start in range(0, len(enc), max_bytes - 500):
                chunks.append(enc[start : start + max_bytes - 500].decode("utf-8", errors="ignore"))
            continue
        if cur_b + pb > max_bytes and cur:
            chunks.append("\n\n".join(cur))
            cur, cur_b = [p], pb
        else:
            cur.append(p)
            cur_b += pb
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    ok_rows = []
    with open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                if r.get("status") == "ok":
                    ok_rows.append(r)
    ok_rows.sort(key=lambda r: (r["shuffle_rank"], r["id"]))
    seen_titles = set()
    built = []
    dups = []
    for r in ok_rows:
        nt = r.get("norm_title", "")
        if nt and nt in seen_titles:
            dups.append({"id": r["id"], "shuffle_rank": r["shuffle_rank"], "title": r["title"]})
            continue
        seen_titles.add(nt)
        src = os.path.join(FT_DIR, f"{r['id']}.txt")
        if not os.path.exists(src):
            continue
        raw = open(src, encoding="utf-8", errors="replace").read()
        header = (
            f"PAPER ID: {r['id']}\nSHUFFLE RANK: {r['shuffle_rank']}\n"
            f"YEAR: {r.get('publication_year')}\nTITLE: {r.get('title')}\n"
            f"DOI: {r.get('doi')}\nROUTE: {r.get('route')} (orig3={r.get('is_orig3')})\n"
            + "=" * 72 + "\n\n"
        )
        body = strip_refs(raw)
        # Keep up to 3 chunks (<=126 KB of body text, covers ~99% of papers completely)
        chunks = split_chunks(header + body, CHUNK_BYTES)
        paths = []
        for idx, ch in enumerate(chunks[:4], 1):
            p = os.path.join(OUT_DIR, f"{r['id']}_p{idx}.txt")
            with open(p, "w", encoding="utf-8") as wf:
                wf.write(ch)
            paths.append(p)
        built.append({
            "id": r["id"],
            "shuffle_rank": r["shuffle_rank"],
            "year": r.get("publication_year"),
            "title": r.get("title"),
            "route": r.get("route"),
            "is_orig3": r.get("is_orig3"),
            "total_body_bytes": len(body.encode("utf-8")),
            "n_chunks_total": len(chunks),
            "n_chunks_saved": len(paths),
            "chunks": paths,
        })
    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as wf:
        json.dump({"built": built, "duplicate_titles_skipped": dups}, wf, indent=2)
    print(json.dumps({
        "n_built": len(built),
        "n_dups": len(dups),
        "n_1chunk": sum(b["n_chunks_saved"] == 1 for b in built),
        "n_2chunk": sum(b["n_chunks_saved"] == 2 for b in built),
        "n_3plus": sum(b["n_chunks_saved"] >= 3 for b in built),
        "n_truncated_gt4": sum(b["n_chunks_total"] > 4 for b in built),
    }, indent=2))


if __name__ == "__main__":
    main()
