#!/usr/bin/env python3
"""
Harvest all Galaxy (.ga) workflow descriptors from WorkflowHub via TRS.
- Primary: GA4GH TRS descriptor endpoint (some variants).
- Fallback: Download WorkflowHub RO-Crate zip for that workflow/version and extract the GA file.

Outputs
- Files under harvest/workflowhub/ga/wfhub_<id>__v<version>.ga
- Manifest JSON at harvest/workflowhub/ga_manifest.json

Usage
  python scripts/fetch_workflowhub_ga.py [--limit 0] [--offset 0]

Notes
- Be polite: small delay per descriptor.
- Idempotent: skips if target file already exists unless --force is used.
"""
import argparse
import io
import json
import os
import re
import sys
import time
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import requests
import random
from urllib.parse import quote, urlparse, parse_qs


BASE = "https://workflowhub.eu/ga4gh/trs/v2"
OUT_DIR = os.path.join("harvest", "workflowhub", "ga")
MANIFEST = os.path.join("harvest", "workflowhub", "ga_manifest.json")


def ensure_dirs():
    os.makedirs(OUT_DIR, exist_ok=True)


def load_manifest() -> Dict[str, Any]:
    if os.path.exists(MANIFEST):
        try:
            with open(MANIFEST, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {"items": []}
    return {"items": []}


def save_manifest(m: Dict[str, Any]):
    os.makedirs(os.path.dirname(MANIFEST), exist_ok=True)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)


def get_json(url: str, retries: int = 5, backoff: float = 1.6, initial_delay: float = 0.5) -> Any:
    """GET JSON with simple retry on transient failures (429/5xx).
    Returns parsed JSON or raises after exhausting retries.
    """
    delay = initial_delay
    last_exc: Optional[Exception] = None
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=60)
            # Retry on rate limiting or server errors
            if r.status_code == 429 or 500 <= r.status_code < 600:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as exc:
            last_exc = exc
            if attempt == retries - 1:
                break
            # jittered backoff
            time.sleep(delay + random.random() * 0.25)
            delay *= backoff
    # Final failure: re-raise to preserve original behavior
    if last_exc:
        raise last_exc
    raise RuntimeError("Unexpected get_json failure")


def try_trs_descriptor(tool_id: str, ver_id: str) -> Optional[str]:
    iid = quote(tool_id, safe="")
    vid = quote(ver_id, safe="")
    urls = [
        f"{BASE}/tools/{iid}/versions/{vid}/descriptor?type=GALAXY",
        f"{BASE}/tools/{iid}/versions/{vid}/GALAXY/descriptor",
        f"{BASE}/tools/{iid}/versions/{vid}/descriptor/GALAXY",
    ]
    for u in urls:
        try:
            r = requests.get(u, timeout=60)
            if r.ok and r.text:
                # Sometimes payload is JSON with {"content": "..."}
                try:
                    payload = r.json()
                    if isinstance(payload, dict) and "content" in payload:
                        return payload["content"]
                    if isinstance(payload, str):
                        return payload
                except json.JSONDecodeError:
                    return r.text
        except Exception:
            continue
    return None


def parse_wf_and_version_urls(tool_url: str, version_url: str) -> Tuple[Optional[str], Optional[str]]:
    # tool_url like https://workflowhub.eu/workflows/2
    # version_url like https://workflowhub.eu/workflows/2?version=1
    wf_id = None
    m = re.search(r"/workflows/(\d+)", tool_url or "")
    if m:
        wf_id = m.group(1)
    ver = None
    try:
        q = parse_qs(urlparse(version_url or "").query)
        v = q.get("version")
        if v:
            ver = v[0]
    except Exception:
        pass
    return wf_id, ver


def try_rocrate(tool_url: str, version_url: str) -> Optional[str]:
    wf_id, ver = parse_wf_and_version_urls(tool_url, version_url)
    if not wf_id or not ver:
        return None
    crate_url = f"https://workflowhub.eu/workflows/{wf_id}/ro_crate?version={ver}&download=true"
    r = requests.get(crate_url, timeout=120)
    if not r.ok:
        return None
    data = io.BytesIO(r.content)
    try:
        with zipfile.ZipFile(data) as z:
            # First try ro-crate-metadata.json to find mainEntity path
            candidate: Optional[str] = None
            try:
                with z.open("ro-crate-metadata.json") as meta_f:
                    meta = json.load(meta_f)
                    main = meta.get("mainEntity") or meta.get("@graph", [{}])[0].get("mainEntity")
                    if isinstance(main, dict) and "@id" in main:
                        candidate = main["@id"].lstrip("./")
            except KeyError:
                candidate = None
            paths: List[str] = z.namelist()
            if candidate and candidate in paths:
                with z.open(candidate) as f:
                    return f.read().decode("utf-8")
            for p in paths:
                if p.lower().endswith(".ga"):
                    with z.open(p) as f:
                        return f.read().decode("utf-8")
    except zipfile.BadZipFile:
        return None
    return None


def filename_for(tool_id: str, ver_id: str) -> str:
    safe = str(tool_id).replace("/", "_")
    return os.path.join(OUT_DIR, f"wfhub_{safe}__v{ver_id}.ga")


def harvest(limit: int = 0, offset: int = 0, force: bool = False, delay: float = 0.1, max_items: int = 0,
            only_tool: Optional[str] = None, only_version: Optional[str] = None) -> Dict[str, Any]:
    ensure_dirs()
    manifest = load_manifest()
    items = manifest.setdefault("items", [])
    total_saved = 0
    page = offset
    page_size = 100
    def process_one(tid: str, tool_url: Optional[str]) -> int:
        nonlocal total_saved
        count_before = total_saved
        versions = get_json(f"{BASE}/tools/{quote(tid, safe='')}/versions")
        for v in versions:
            vid = str(v.get("id") or v.get("name"))
            if only_version and vid != only_version:
                continue
            vurl = v.get("url")
            types = v.get("descriptor_type") or v.get("descriptor_types") or []
            dtypes = [s.upper() for s in (types if isinstance(types, list) else [types])]
            if "GALAXY" not in dtypes:
                continue

            out_path = filename_for(tid, vid)
            if os.path.exists(out_path) and not force:
                items.append({
                    "tool_id": tid, "version_id": vid, "source": "cache", "path": out_path,
                    "tool_url": tool_url, "version_url": vurl, "status": "exists"
                })
                continue

            content = try_trs_descriptor(tid, vid)
            source = "trs"
            if content is None:
                content = try_rocrate(tool_url or "", vurl or "")
                source = "ro-crate" if content else ""

            status = "saved" if content else "failed"
            if content:
                with open(out_path, "w", encoding="utf-8") as f:
                    f.write(content)
                total_saved += 1

            items.append({
                "tool_id": tid,
                "version_id": vid,
                "tool_url": tool_url,
                "version_url": vurl,
                "path": out_path if content else None,
                "source": source,
                "status": status,
            })
            time.sleep(delay)
            if max_items and total_saved >= max_items:
                break
        return total_saved - count_before

    if only_tool:
        process_one(str(only_tool), None)
    else:
        while True:
            tools = get_json(f"{BASE}/tools?limit={page_size}&offset={page}")
            if not tools:
                break
            for t in tools:
                tid = str(t.get("id") or t.get("tool_id"))
                tool_url = t.get("url")
                process_one(tid, tool_url)
                if max_items and total_saved >= max_items:
                    break
            if max_items and total_saved >= max_items:
                break
            page += page_size
            if limit and page - offset >= limit:
                break

    manifest["summary"] = {"saved": total_saved, "total_items": len(items)}
    save_manifest(manifest)
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="Max records to page through (0=all)")
    ap.add_argument("--offset", type=int, default=0, help="Starting offset for /tools")
    ap.add_argument("--force", action="store_true", help="Overwrite existing files")
    ap.add_argument("--delay", type=float, default=0.1, help="Delay between requests (seconds)")
    ap.add_argument("--max-items", type=int, default=0, help="Stop after saving N items (0=unlimited)")
    ap.add_argument("--tool-id", type=str, default=None, help="Fetch only this tool id (e.g., 2)")
    ap.add_argument("--version-id", type=str, default=None, help="With --tool-id, restrict to this version id")
    args = ap.parse_args()
    m = harvest(limit=args.limit, offset=args.offset, force=args.force, delay=args.delay,
                max_items=args.max_items, only_tool=args.tool_id, only_version=args.version_id)
    print(json.dumps(m.get("summary", {}), indent=2))


if __name__ == "__main__":
    main()
