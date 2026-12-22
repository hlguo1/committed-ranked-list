#!/usr/bin/env python3
"""Fetch the live OpenAlex 2019-2026 open-access literature frame (Appendix D/G).

Reads OPENALEX_API_KEY strictly from the environment; never writes keys to disk.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(BASE, "data", "sample")
os.makedirs(OUT_DIR, exist_ok=True)

FILTER_QUERY = (
    'title_and_abstract.search:("machine learning" OR "deep learning" OR '
    '"active learning" OR "neural network" OR "Bayesian optimization") AND '
    '(discovery OR screening) AND '
    '(synthesized OR "experimental validation" OR experimentally),'
    'publication_year:2019-2026,'
    'type:article|preprint,'
    'open_access.is_oa:true,'
    'primary_topic.field.id:25|16'
)

SELECT_FIELDS = ",".join([
    "id",
    "doi",
    "title",
    "display_name",
    "publication_year",
    "publication_date",
    "type",
    "open_access",
    "primary_location",
    "best_oa_location",
    "locations",
    "ids",
    "abstract_inverted_index",
    "primary_topic",
    "authorships",
])

TABLE9_SAMPLE_CHECK = [
    "W7118171574", "W4415607832", "W4406688989", "W3048884198", "W4253874593",
    "W7160068437", "W7214542267", "W7225155427", "W7137995981", "W4411345027",
]


def reconstruct_abstract(inv: dict | None) -> str:
    if not inv:
        return ""
    pos_map: dict[int, str] = {}
    for word, positions in inv.items():
        for p in positions:
            pos_map[p] = word
    if not pos_map:
        return ""
    return " ".join(pos_map[i] for i in sorted(pos_map))


def _get_json(url: str, retries: int = 5) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "mailto:research@example.org"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
        except Exception:
            if attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
                continue
            raise
    raise RuntimeError("Unreachable")


def main() -> None:
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ERROR: Set OPENALEX_API_KEY in the environment.")

    seen: dict[str, dict] = {}
    raw_rows = 0
    cursor = "*"
    pages = 0

    while True:
        params = {
            "filter": FILTER_QUERY,
            "per-page": 200,
            "select": SELECT_FIELDS,
            "cursor": cursor,
            "api_key": api_key,
        }
        url = "https://api.openalex.org/works?" + urllib.parse.urlencode(params)
        data = _get_json(url)
        batch = data.get("results") or []
        if not batch:
            break
        pages += 1
        raw_rows += len(batch)
        for w in batch:
            oid_url = w.get("id") or ""
            if not oid_url:
                continue
            if oid_url in seen:
                continue  # keep first occurrence
            seen[oid_url] = w
        next_cursor = (data.get("meta") or {}).get("next_cursor")
        print(f"Page {pages}: +{len(batch)} (raw={raw_rows}, unique={len(seen)})")
        if not next_cursor:
            break
        cursor = next_cursor
        time.sleep(0.15)

    sorted_ids = sorted(seen.keys())
    ids_path = os.path.join(OUT_DIR, "frame_ids_sorted.txt")
    ids_bytes = ("\n".join(sorted_ids) + "\n").encode("utf-8")
    with open(ids_path, "wb") as f:
        f.write(ids_bytes)
    sha = hashlib.sha256(ids_bytes).hexdigest()

    # Deterministic shuffle (Appendix G: seed 20261114)
    shuffled = list(sorted_ids)
    random.Random(20261114).shuffle(shuffled)
    rank_map = {oid: i for i, oid in enumerate(shuffled)}

    works_path = os.path.join(OUT_DIR, "frame_works.jsonl")
    by_era = {"2019-2023": 0, "2024-2026": 0, "other": 0}
    with open(works_path, "w", encoding="utf-8") as f:
        for oid_url in shuffled:
            w = seen[oid_url]
            yr = w.get("publication_year") or 0
            if 2019 <= yr <= 2023:
                by_era["2019-2023"] += 1
            elif 2024 <= yr <= 2026:
                by_era["2024-2026"] += 1
            else:
                by_era["other"] += 1
            ids_obj = w.get("ids") or {}
            pdf_urls = []
            for loc in ([w.get("best_oa_location"), w.get("primary_location")] + (w.get("locations") or [])):
                if not loc:
                    continue
                pu = loc.get("pdf_url")
                lu = loc.get("landing_page_url")
                if pu and pu not in pdf_urls:
                    pdf_urls.append(pu)
                if lu and ("arxiv.org" in lu or "pmc.ncbi" in lu or "chemrxiv" in lu or "researchsquare" in lu) and lu not in pdf_urls:
                    pdf_urls.append(lu)
            doi_raw = w.get("doi") or ids_obj.get("doi") or ""
            doi = doi_raw.replace("https://doi.org/", "").strip() if doi_raw else None
            rec = {
                "id": oid_url.rsplit("/", 1)[-1],
                "oa_url": oid_url,
                "shuffle_rank": rank_map[oid_url],
                "doi": doi,
                "pmid": ids_obj.get("pmid"),
                "pmcid": ids_obj.get("pmcid"),
                "arxiv_url": next((u for u in pdf_urls if "arxiv.org" in u), None),
                "title": w.get("title") or w.get("display_name") or "",
                "publication_year": yr,
                "publication_date": w.get("publication_date"),
                "type": w.get("type"),
                "abstract": reconstruct_abstract(w.get("abstract_inverted_index")),
                "oa_status": (w.get("open_access") or {}).get("oa_status"),
                "oa_url_best": (w.get("open_access") or {}).get("oa_url"),
                "pdf_urls": pdf_urls[:10],
                "primary_topic_field": (((w.get("primary_topic") or {}).get("field") or {}).get("display_name")),
                "first_author": (
                    (((w.get("authorships") or [{}])[0]).get("author") or {}).get("display_name")
                    if w.get("authorships") else None
                ),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    short_ids = {u.rsplit("/", 1)[-1] for u in sorted_ids}
    overlap = sum(1 for x in TABLE9_SAMPLE_CHECK if x in short_ids)
    meta = {
        "filter": FILTER_QUERY,
        "accessed_date": time.strftime("%Y-%m-%d"),
        "raw_rows": raw_rows,
        "unique_works": len(sorted_ids),
        "frame_ids_sha256": sha,
        "shuffle_seed": 20261114,
        "by_era": by_era,
        "table9_first10_overlap": f"{overlap}/{len(TABLE9_SAMPLE_CHECK)}",
    }
    meta_path = os.path.join(OUT_DIR, "frame_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print("DONE:", json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
