#!/usr/bin/env python3
"""Build single-paper full-text extraction packets (<=42 KB each) for blind extractors.

Preserves complete text (minus trailing bibliography) whenever possible, and when a
paper exceeds 42 KB, keeps the head (abstract/intro/methods/early results), conclusion/
discussion/data-code-availability tail, and targeted windows around ranking, threshold,
exclusion, and repository/pre-registration cues so each extractor reads the whole
packet in a single view_file call with zero truncation.
"""
from __future__ import annotations

import json
import os
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FT_DIR = os.path.join(BASE, "data", "cache", "sample_fulltext")
MANIFEST = os.path.join(BASE, "data", "sample", "fulltext_manifest.jsonl")
OUT_DIR = os.path.join(BASE, "data", "cache", "sample_extract_packets")
MAX_BYTES = 41500

REF_RE = re.compile(
    r"(?:^|\n)\s*(?:\d+\.?\s+)?(?:REFERENCES|References|BIBLIOGRAPHY|Bibliography|LITERATURE CITED)\s*(?:\n|$)"
)
AVAIL_RE = re.compile(
    r"(?:data\s+availability|code\s+availability|availability\s+of\s+data|supporting\s+information|"
    r"acknowledg(?:e)?ments?|author\s+contributions|conflict(?:s)?\s+of\s+interest|declarations?|"
    r"github\.com|zenodo\.org|osf\.io|figshare\.com|huggingface\.co|pre-?regist)",
    re.I,
)
CUE_RE = re.compile(
    r"(?:github\.com|zenodo|osf\.io|figshare|preregist|pre-?regist|timestamp|sha-?256|commit|"
    r"data availability|code availability|supplementary|table\s+[1-9]|threshold|target\s+of|"
    r"criteria|criterion|falsif|exclud|unsuccessful|failed|not\s+synthes|could\s+not\s+be|"
    r"rank(?:ed|ing)?|top[\s-]+\d+|selected\s+\d+|chosen|diversit|cluster|feasib|"
    r"selectiv|stabilit|cyclabilit|retention|degrad|durabilit|mechanism|dft|xps|xrd|sem|tem|"
    r"conclusion|limitations?|note\s+added)",
    re.I,
)


def strip_references_keep_availability(text: str) -> str:
    # Find last major References header occurring past 35% of the document
    matches = [m for m in REF_RE.finditer(text) if m.start() > 0.35 * len(text)]
    if not matches:
        return text
    m = matches[-1]
    body = text[: m.start()].rstrip()
    tail = text[m.end() :]
    # Keep any post-reference Data/Code availability / Supporting info snippets
    keep_lines = []
    for line in tail.splitlines():
        if AVAIL_RE.search(line) and len(line) < 600:
            keep_lines.append(line)
    if keep_lines:
        return body + "\n\n[POST-REFERENCES AVAILABILITY / URL LINES]\n" + "\n".join(keep_lines[:40])
    return body


def clip_to_budget(header: str, body: str) -> str:
    budget = MAX_BYTES - len(header.encode("utf-8")) - 200
    raw = body.encode("utf-8")
    if len(raw) <= budget:
        return header + body

    # Reserve head (55%), tail (23%), and keyword-matched middle windows (22%)
    head_chars = int(budget * 0.54)
    tail_chars = int(budget * 0.24)
    # Use character positions safely (guard multibyte UTF-8)
    head = body[:head_chars]
    while len(head.encode("utf-8")) > int(budget * 0.55):
        head = head[: int(len(head) * 0.95)]

    tail_start = max(len(head), len(body) - tail_chars)
    tail = body[tail_start:]
    while len(tail.encode("utf-8")) > int(budget * 0.25):
        tail = tail[int(len(tail) * 0.05) :]

    mid = body[len(head) : len(body) - len(tail)]
    mid_budget = budget - len(head.encode("utf-8")) - len(tail.encode("utf-8")) - 300

    # Collect non-overlapping windows around cues in mid
    spans: list[tuple[int, int]] = []
    for m in CUE_RE.finditer(mid):
        s = max(0, m.start() - 180)
        e = min(len(mid), m.end() + 260)
        if spans and s <= spans[-1][1] + 60:
            spans[-1] = (spans[-1][0], max(spans[-1][1], e))
        else:
            spans.append((s, e))

    # Prioritize URL/availability/exclusion/ranking/threshold spans
    pri_re = re.compile(
        r"(?:github|zenodo|osf|figshare|preregist|data\s+avail|code\s+avail|sha-?256|commit|"
        r"exclud|failed|threshold|top[\s-]+\d+|table\s+[1-9]|rank|conclusion|stabilit|selectiv)",
        re.I,
    )
    scored = []
    for s, e in spans:
        chunk = mid[s:e]
        score = len(pri_re.findall(chunk))
        scored.append((score, s, e, chunk))
    scored.sort(key=lambda x: (-x[0], x[1]))

    picked = []
    used = 0
    for _, s, e, chunk in scored:
        b = len(chunk.encode("utf-8")) + 10
        if used + b <= mid_budget:
            picked.append((s, chunk))
            used += b
    picked.sort(key=lambda x: x[0])

    parts = [header, head, "\n\n[... MIDDLE OMITTED; KEY EXCERPTS BELOW ...]\n\n"]
    if picked:
        parts.append("\n---\n".join(c.strip() for _, c in picked))
    parts.append("\n\n[... TAIL / CONCLUSIONS / AVAILABILITY ...]\n\n")
    parts.append(tail)
    out = "".join(parts)
    # Final safety trim
    if len(out.encode("utf-8")) > MAX_BYTES:
        out = out.encode("utf-8")[:MAX_BYTES].decode("utf-8", errors="ignore")
    return out


def build_all() -> dict:
    os.makedirs(OUT_DIR, exist_ok=True)
    ok_rows = []
    seen_titles = set()
    with open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("status") != "ok":
                continue
            ok_rows.append(r)

    ok_rows.sort(key=lambda r: (r["shuffle_rank"], r["id"]))
    built = []
    dups = []
    for r in ok_rows:
        nt = r.get("norm_title", "")
        if nt and nt in seen_titles:
            dups.append({"id": r["id"], "shuffle_rank": r["shuffle_rank"], "title": r["title"]})
            continue
        seen_titles.add(nt)
        src_path = os.path.join(FT_DIR, f"{r['id']}.txt")
        if not os.path.exists(src_path):
            continue
        text = open(src_path, encoding="utf-8", errors="replace").read()
        header = (
            f"PAPER ID: {r['id']}\n"
            f"SHUFFLE RANK: {r['shuffle_rank']}\n"
            f"YEAR: {r.get('publication_year')}\n"
            f"TITLE: {r.get('title')}\n"
            f"DOI: {r.get('doi')}\n"
            f"FULLTEXT ROUTE: {r.get('route')} (orig3={r.get('is_orig3')}, raw_chars={len(text)})\n"
            + "=" * 72
            + "\n\n"
        )
        body = strip_references_keep_availability(text)
        pkt = clip_to_budget(header, body)
        out_path = os.path.join(OUT_DIR, f"{r['id']}.txt")
        with open(out_path, "w", encoding="utf-8") as wf:
            wf.write(pkt)
        built.append(
            {
                "id": r["id"],
                "shuffle_rank": r["shuffle_rank"],
                "year": r.get("publication_year"),
                "title": r.get("title"),
                "route": r.get("route"),
                "is_orig3": r.get("is_orig3"),
                "raw_chars": len(text),
                "packet_bytes": len(pkt.encode("utf-8")),
                "clipped": len(body.encode("utf-8")) > (MAX_BYTES - len(header.encode("utf-8")) - 200),
                "packet_path": out_path,
            }
        )
    idx_path = os.path.join(OUT_DIR, "index.json")
    with open(idx_path, "w", encoding="utf-8") as wf:
        json.dump({"built": built, "duplicate_titles_skipped": dups}, wf, indent=2)
    return {"n_ok": len(ok_rows), "n_built": len(built), "n_dups": len(dups), "n_clipped": sum(b["clipped"] for b in built)}


if __name__ == "__main__":
    print(json.dumps(build_all(), indent=2))
