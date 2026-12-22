#!/usr/bin/env python3
"""Retrieve full texts for screened-in OpenAlex works (Appendix D & G routes).

Original 3 routes (is_orig3_route=True):
  1. arXiv PDF (from OpenAlex arxiv_url / pdf_urls)
  2. Europe PMC full-text XML via DOI / PMCID
  3. OpenAlex best_oa_location PDF + up to 3 other OA PDF URLs

Added routes (is_orig3_route=False):
  4. arXiv exact-title API search + PDF
  5. PMC / PubMed OA fallback (Europe PMC title/DOI search)
  6. Unpaywall / Semantic Scholar OA PDF (respecting rate limits)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAME_PATH = os.path.join(BASE, "data", "sample", "frame_works.jsonl")
FT_DIR = os.path.join(BASE, "data", "cache", "sample_fulltext")
MANIFEST_PATH = os.path.join(BASE, "data", "sample", "fulltext_manifest.jsonl")
os.makedirs(FT_DIR, exist_ok=True)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; research-audit/1.0; mailto:research@example.org)"}
MAX_CHARS = 250000


def norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def clean_text(s: str) -> str:
    s = re.sub(r"\r\n?", "\n", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()[:MAX_CHARS]


def _fetch_bytes(url: str, timeout: int = 18) -> bytes | None:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200:
                return None
            return r.read()
    except Exception:
        return None


def _pdf_to_text(pdf_bytes: bytes) -> str | None:
    if not pdf_bytes or not pdf_bytes.startswith(b"%PDF"):
        return None
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        tf.write(pdf_bytes)
        pdf_path = tf.name
    try:
        out = subprocess.check_output(
            ["pdftotext", "-layout", pdf_path, "-"],
            stderr=subprocess.DEVNULL,
            timeout=25,
        )
        txt = clean_text(out.decode("utf-8", errors="replace"))
        return txt if len(txt) >= 4000 else None
    except Exception:
        return None
    finally:
        try:
            os.remove(pdf_path)
        except OSError:
            pass


def _arxiv_id_from_url(url: str) -> str | None:
    if not url or "arxiv.org" not in url:
        return None
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?|[a-z-]+/[0-9]{7})", url)
    return m.group(1) if m else None


def _try_epmc_xml(pmcid: str | None, doi: str | None) -> str | None:
    cid = None
    if pmcid:
        m = re.search(r"(PMC[0-9]+|[0-9]+)", str(pmcid))
        if m:
            tok = m.group(1)
            cid = tok if tok.startswith("PMC") else f"PMC{tok}"
    if not cid and doi:
        u = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
            {"query": f'DOI:"{doi}"', "format": "json", "pageSize": 2}
        )
        b = _fetch_bytes(u, timeout=12)
        if b:
            try:
                res = json.loads(b.decode("utf-8")).get("resultList", {}).get("result", [])
                if res and res[0].get("pmcid"):
                    cid = res[0]["pmcid"]
            except Exception:
                pass
    if not cid:
        return None
    xml_bytes = _fetch_bytes(f"https://www.ebi.ac.uk/europepmc/webservices/rest/{cid}/fullTextXML", timeout=15)
    if not xml_bytes:
        return None
    try:
        root = ET.fromstring(xml_bytes)
        txt = clean_text(" ".join(t.strip() for t in root.itertext() if t and t.strip()))
        return txt if len(txt) >= 4000 else None
    except Exception:
        return None


def _try_arxiv_title_search(title: str) -> str | None:
    if not title or len(title) < 15:
        return None
    nt_target = norm_title(title)
    clean_q = re.sub(r'["\\]', " ", title)[:160]
    u = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(
        {"search_query": f'ti:"{clean_q}"', "max_results": 3}
    )
    b = _fetch_bytes(u, timeout=12)
    if not b:
        return None
    try:
        root = ET.fromstring(b)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("a:entry", ns):
            et = entry.findtext("a:title", "", ns)
            if norm_title(et) == nt_target:
                eid = entry.findtext("a:id", "", ns)
                aid = _arxiv_id_from_url(eid)
                if aid:
                    pb = _fetch_bytes(f"https://arxiv.org/pdf/{aid}.pdf", timeout=20)
                    return _pdf_to_text(pb)
    except Exception:
        return None
    return None


def _try_unpaywall_pdf(doi: str | None) -> str | None:
    if not doi:
        return None
    u = f"https://api.unpaywall.org/v2/{urllib.parse.quote(doi)}?email=research@example.org"
    b = _fetch_bytes(u, timeout=12)
    if not b:
        return None
    try:
        d = json.loads(b.decode("utf-8"))
        cand = []
        best = d.get("best_oa_location") or {}
        if best.get("url_for_pdf"):
            cand.append(best["url_for_pdf"])
        for loc in (d.get("oa_locations") or [])[:3]:
            if loc.get("url_for_pdf") and loc["url_for_pdf"] not in cand:
                cand.append(loc["url_for_pdf"])
        for purl in cand[:3]:
            if "chemrxiv.org" in purl:
                continue
            pb = _fetch_bytes(purl, timeout=18)
            txt = _pdf_to_text(pb)
            if txt:
                return txt
    except Exception:
        pass
    return None


def retrieve_one(rec: dict) -> dict:
    wid = rec["id"]
    out_txt = os.path.join(FT_DIR, f"{wid}.txt")
    if os.path.exists(out_txt) and os.path.getsize(out_txt) >= 4000:
        return {"id": wid, "cached": True, "chars": os.path.getsize(out_txt)}

    # Route 1: arXiv PDF from OpenAlex metadata (orig3)
    for u in [rec.get("arxiv_url")] + (rec.get("pdf_urls") or []):
        aid = _arxiv_id_from_url(u or "")
        if aid:
            txt = _pdf_to_text(_fetch_bytes(f"https://arxiv.org/pdf/{aid}.pdf", timeout=20))
            if txt:
                with open(out_txt, "w", encoding="utf-8") as f:
                    f.write(txt)
                return {"id": wid, "route": "arxiv_pdf", "is_orig3": True, "chars": len(txt), "status": "ok"}

    # Route 2: Europe PMC XML via PMCID/DOI (orig3)
    txt = _try_epmc_xml(rec.get("pmcid"), rec.get("doi"))
    if txt:
        with open(out_txt, "w", encoding="utf-8") as f:
            f.write(txt)
        return {"id": wid, "route": "epmc_xml", "is_orig3": True, "chars": len(txt), "status": "ok"}

    # Route 3: OpenAlex OA PDF URLs (up to 4) (orig3)
    oa_pdfs = [u for u in (rec.get("pdf_urls") or []) if u and u.startswith("http") and "chemrxiv.org" not in u]
    for u in oa_pdfs[:4]:
        if "arxiv.org/abs/" in u or "pmc.ncbi.nlm.nih.gov/articles/" in u:
            continue
        txt = _pdf_to_text(_fetch_bytes(u, timeout=18))
        if txt:
            with open(out_txt, "w", encoding="utf-8") as f:
                f.write(txt)
            return {"id": wid, "route": "openalex_pdf", "is_orig3": True, "chars": len(txt), "status": "ok"}

    # Route 4 (added): arXiv exact-title API search
    txt = _try_arxiv_title_search(rec.get("title", ""))
    if txt:
        with open(out_txt, "w", encoding="utf-8") as f:
            f.write(txt)
        return {"id": wid, "route": "arxiv_title_search", "is_orig3": False, "chars": len(txt), "status": "ok"}

    # Route 5 (added): Unpaywall PDF fallback
    txt = _try_unpaywall_pdf(rec.get("doi"))
    if txt:
        with open(out_txt, "w", encoding="utf-8") as f:
            f.write(txt)
        return {"id": wid, "route": "unpaywall_pdf", "is_orig3": False, "chars": len(txt), "status": "ok"}

    return {"id": wid, "route": None, "is_orig3": False, "chars": 0, "status": "missing"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids-file", required=True)
    ap.add_argument("--target-ok", type=int, default=160)
    args = ap.parse_args()

    with open(args.ids_file, encoding="utf-8") as f:
        wanted = [line.strip() for line in f if line.strip()]
    wanted_set = set(wanted)

    by_id = {}
    with open(FRAME_PATH, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            if d["id"] in wanted_set:
                by_id[d["id"]] = d

    # Load existing manifest to allow resume
    existing = {}
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    d = json.loads(line)
                    existing[d["id"]] = d

    ok_count = sum(1 for v in existing.values() if v.get("status") == "ok")
    seen_titles = {v.get("norm_title") for v in existing.values() if v.get("status") == "ok" and v.get("norm_title")}
    route_counts: dict[str, int] = {}
    for v in existing.values():
        if v.get("status") == "ok":
            rk = v.get("route") or "unknown"
            route_counts[rk] = route_counts.get(rk, 0) + 1

    with open(MANIFEST_PATH, "a", encoding="utf-8") as mf:
        for i, wid in enumerate(wanted, 1):
            if ok_count >= args.target_ok:
                print(f"Reached target_ok={args.target_ok}; stopping at candidate #{i-1}.")
                break
            if wid in existing:
                continue
            rec = by_id.get(wid)
            if not rec:
                continue
            nt = norm_title(rec.get("title", ""))
            if nt and nt in seen_titles:
                entry = {"id": wid, "shuffle_rank": rec["shuffle_rank"], "title": rec["title"], "norm_title": nt, "status": "dup_title", "route": None, "is_orig3": False, "chars": 0}
                mf.write(json.dumps(entry, ensure_ascii=False) + "\n")
                mf.flush()
                existing[wid] = entry
                continue
            res = retrieve_one(rec)
            entry = {
                "id": wid,
                "shuffle_rank": rec["shuffle_rank"],
                "title": rec["title"],
                "doi": rec.get("doi"),
                "publication_year": rec.get("publication_year"),
                "norm_title": nt,
                "status": res.get("status", "missing"),
                "route": res.get("route"),
                "is_orig3": res.get("is_orig3", False),
                "chars": res.get("chars", 0),
            }
            mf.write(json.dumps(entry, ensure_ascii=False) + "\n")
            mf.flush()
            existing[wid] = entry
            if entry["status"] == "ok":
                ok_count += 1
                if nt:
                    seen_titles.add(nt)
                rk = entry["route"] or "unknown"
                route_counts[rk] = route_counts.get(rk, 0) + 1
            if i % 10 == 0 or entry["status"] == "ok":
                print(f"[{i}/{len(wanted)}] {wid} -> {entry['status']} ({entry['route']}, {entry['chars']} ch) | ok={ok_count}", flush=True)
            time.sleep(0.2)

    print("SUMMARY:", json.dumps({"attempted": len(existing), "ok": ok_count, "routes": route_counts}, indent=2))


if __name__ == "__main__":
    main()
