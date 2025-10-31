#!/usr/bin/env python3
"""
Harvest Nextflow (NFL/NEXTFLOW) workflows from WorkflowHub.

Strategy
- Prefer RO-Crate: extracts the full project into a per-version folder and detects the main .nf.
- TRS descriptor fallback: writes primary descriptor to main.nf if RO-Crate is unavailable.

Outputs
- Project per workflow version under: harvest/workflowhub/nf/wfhub_<id>__v<ver>/
  (contains extracted crate files and/or main.nf)
- Manifest: harvest/workflowhub/nf_manifest.json

Usage
  python scripts/fetch_workflowhub_nf.py [--limit 0] [--delay 0.1]
  python scripts/fetch_workflowhub_nf.py --tool-id 123 --version-id 1
"""
import argparse
import io
import json
import os
import re
import time
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import requests
import random
from urllib.parse import quote, urlparse, parse_qs


BASE = "https://workflowhub.eu/ga4gh/trs/v2"
OUT_ROOT = os.path.join("harvest", "workflowhub", "nf")
MANIFEST = os.path.join("harvest", "workflowhub", "nf_manifest.json")


def ensure_dirs():
    os.makedirs(OUT_ROOT, exist_ok=True)


def has_any_content(path: str) -> bool:
    """Return True if the directory contains at least one entry."""
    try:
        for _ in os.scandir(path):
            return True
    except FileNotFoundError:
        return False
    return False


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
    """GET JSON with retries on transient errors (429/5xx)."""
    delay = initial_delay
    last_exc: Optional[Exception] = None
    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 429 or 500 <= r.status_code < 600:
                raise requests.HTTPError(f"HTTP {r.status_code}", response=r)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as exc:
            last_exc = exc
            if attempt == retries - 1:
                break
            time.sleep(delay + random.random() * 0.25)
            delay *= backoff
    if last_exc:
        raise last_exc
    raise RuntimeError("Unexpected get_json failure")


def proj_dir_for(tid: str, vid: str) -> str:
    safe = str(tid).replace("/", "_")
    return os.path.join(OUT_ROOT, f"wfhub_{safe}__v{vid}")


def parse_wf_and_version_urls(tool_url: str, version_url: str) -> Tuple[Optional[str], Optional[str]]:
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


def extract_rocrate_to(dirpath: str, tool_url: str, version_url: str, *, skip_unchanged: bool = True) -> Optional[str]:
    wf_id, ver = parse_wf_and_version_urls(tool_url, version_url)
    if not wf_id or not ver:
        return None
    crate_url = f"https://workflowhub.eu/workflows/{wf_id}/ro_crate?version={ver}&download=true"
    r = requests.get(crate_url, timeout=120)
    if not r.ok:
        return None
    data = io.BytesIO(r.content)
    main_candidate: Optional[str] = None
    with zipfile.ZipFile(data) as z:
        # Try to find mainEntity for Nextflow
        try:
            with z.open("ro-crate-metadata.json") as meta_f:
                meta = json.load(meta_f)
                main = meta.get("mainEntity") or meta.get("@graph", [{}])[0].get("mainEntity")
                if isinstance(main, dict) and "@id" in main and str(main["@id"]).endswith(".nf"):
                    main_candidate = str(main["@id"]).lstrip("./")
        except KeyError:
            pass
        # Extract all files
        for info in z.infolist():
            p = info.filename
            # Avoid absolute paths
            if p.endswith("/"):
                # directory
                outp = os.path.join(dirpath, p)
                os.makedirs(outp, exist_ok=True)
                continue
            outp = os.path.join(dirpath, p)
            os.makedirs(os.path.dirname(outp), exist_ok=True)
            # Skip unchanged (size-only) to avoid re-writing identical files
            if skip_unchanged and os.path.exists(outp):
                try:
                    if os.path.getsize(outp) == info.file_size:
                        continue
                except OSError:
                    pass
            with z.open(p) as src, open(outp, "wb") as dst:
                dst.write(src.read())
    return main_candidate


def try_trs_descriptor(tool_id: str, ver_id: str) -> Optional[str]:
    iid = quote(tool_id, safe="")
    vid = quote(ver_id, safe="")
    for dtype in ("NFL", "NEXTFLOW"):
        urls = [
            f"{BASE}/tools/{iid}/versions/{vid}/descriptor?type={dtype}",
            f"{BASE}/tools/{iid}/versions/{vid}/{dtype}/descriptor",
            f"{BASE}/tools/{iid}/versions/{vid}/descriptor/{dtype}",
        ]
        for u in urls:
            try:
                r = requests.get(u, timeout=60)
                if r.ok and r.text:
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


def harvest(limit: int = 0, offset: int = 0, delay: float = 0.1, force: bool = False,
            tool_id: Optional[str] = None, version_id: Optional[str] = None,
            max_items: int = 0, aggressive: bool = False, progress_interval: int = 50,
            skip_unchanged: bool = True, assume_immutable: bool = True) -> Dict[str, Any]:
    ensure_dirs()
    manifest = load_manifest()
    items = manifest.setdefault("items", [])
    saved_with_main = 0
    saved_total = 0
    processed = 0
    page = offset
    page_size = 100

    def process_tool(tid: str, tool_url: Optional[str]) -> None:
        nonlocal saved_with_main, saved_total, processed
        versions = get_json(f"{BASE}/tools/{quote(tid, safe='')}/versions")
        for v in versions:
            vid = str(v.get("id") or v.get("name"))
            if version_id and vid != version_id:
                continue
            vurl = v.get("url")
            types = v.get("descriptor_type") or v.get("descriptor_types") or []
            dtypes = [s.upper() for s in (types if isinstance(types, list) else [types])]
            if not aggressive and not any(x in dtypes for x in ("NFL", "NEXTFLOW")):
                continue

            proj = proj_dir_for(tid, vid)
            os.makedirs(proj, exist_ok=True)
            status = ""
            main_rel = None
            source = ""
            had_content_before = has_any_content(proj)

            # Fast path: if folder already has content and versions are immutable, skip network entirely
            if assume_immutable and not force and had_content_before:
                # try to detect existing main.nf to report
                for root, _, files in os.walk(proj):
                    for f in files:
                        if f.endswith('.nf'):
                            main_rel = os.path.relpath(os.path.join(root, f), proj)
                            break
                    if main_rel:
                        break
                status = "skipped-existing"
                items.append({
                    "tool_id": tid,
                    "version_id": vid,
                    "tool_url": tool_url,
                    "version_url": vurl,
                    "project_dir": proj,
                    "main_rel": main_rel,
                    "source": "skip",
                    "status": status,
                })
                processed += 1
                if progress_interval and processed % progress_interval == 0:
                    print(
                        f"processed={processed} saved_total={saved_total} saved_with_main={saved_with_main} "
                        f"tool={tid} version={vid} status={status}",
                        flush=True,
                    )
                time.sleep(delay)
                if max_items and saved_total >= max_items:
                    return
                continue

            # Prefer RO-Crate for completeness
            try:
                main_rel = extract_rocrate_to(proj, tool_url or "", vurl or "", skip_unchanged=skip_unchanged)
                # If no explicit main .nf from metadata, scan for any .nf in extracted files
                if not main_rel:
                    for root, _, files in os.walk(proj):
                        for f in files:
                            if f.endswith('.nf'):
                                main_rel = os.path.relpath(os.path.join(root, f), proj)
                                break
                        if main_rel:
                            break
                if main_rel:
                    source = "ro-crate"
            except Exception:
                pass

            # If still no main .nf, try TRS descriptor
            if not main_rel or not os.path.exists(os.path.join(proj, main_rel)):
                content = try_trs_descriptor(tid, vid)
                if content:
                    # default to main.nf at root
                    main_path = os.path.join(proj, "main.nf")
                    write_needed = True
                    if skip_unchanged and os.path.exists(main_path):
                        try:
                            with open(main_path, "r", encoding="utf-8") as ef:
                                if ef.read() == content:
                                    write_needed = False
                        except OSError:
                            write_needed = True
                    if write_needed:
                        with open(main_path, "w", encoding="utf-8") as f:
                            f.write(content)
                    main_rel = main_rel or "main.nf"
                    source = source or "trs"

            main_exists = bool(main_rel) and os.path.exists(os.path.join(proj, main_rel))
            has_content = has_any_content(proj) or had_content_before

            if main_exists:
                status = "saved"
                saved_with_main += 1
                saved_total += 1
            elif has_content:
                status = "saved-no-main"
                saved_total += 1
            else:
                status = "failed"

            items.append({
                "tool_id": tid,
                "version_id": vid,
                "tool_url": tool_url,
                "version_url": vurl,
                "project_dir": proj,
                "main_rel": main_rel,
                "source": source,
                "status": status,
            })

            processed += 1
            if progress_interval and processed % progress_interval == 0:
                print(
                    f"processed={processed} saved_total={saved_total} saved_with_main={saved_with_main} "
                    f"tool={tid} version={vid} status={status}",
                    flush=True,
                )
            time.sleep(delay)
            if max_items and saved_total >= max_items:
                return

    if tool_id:
        t = get_json(f"{BASE}/tools/{quote(str(tool_id), safe='')}")
        process_tool(str(tool_id), t.get("url"))
    else:
        while True:
            tools = get_json(f"{BASE}/tools?limit={page_size}&offset={page}")
            if not tools:
                break
            for t in tools:
                tid = str(t.get("id") or t.get("tool_id"))
                if tool_id and tid != str(tool_id):
                    continue
                process_tool(tid, t.get("url"))
                if max_items and saved_total >= max_items:
                    break
            if max_items and saved_total >= max_items:
                break
            page += page_size
            if limit and page - offset >= limit:
                break

    manifest["summary"] = {
        "saved_projects": saved_total,
        "projects_with_main": saved_with_main,
        "processed_versions": processed,
    }
    save_manifest(manifest)
    return manifest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--delay", type=float, default=0.1)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--tool-id", type=str, default=None)
    ap.add_argument("--version-id", type=str, default=None)
    ap.add_argument("--max-items", type=int, default=0)
    ap.add_argument("--aggressive", action="store_true", help="Attempt RO-Crate for all tools; detect .nf even if TRS types don't list Nextflow")
    ap.add_argument("--progress-interval", type=int, default=50, help="Emit a progress line every N processed versions (0=disable)")
    try:
        # Python 3.9+
        from argparse import BooleanOptionalAction  # type: ignore
        ap.add_argument("--skip-unchanged", action=BooleanOptionalAction, default=True,
                        help="Skip writing unchanged files (size-only check)")
        ap.add_argument("--assume-immutable", action=BooleanOptionalAction, default=True,
                        help="If a project dir already exists with content and --force is not set, skip network entirely for that version")
    except Exception:
        ap.add_argument("--skip-unchanged", action="store_true", default=True,
                        help="Skip writing unchanged files (size-only check)")
        ap.add_argument("--assume-immutable", action="store_true", default=True,
                        help="If a project dir already exists with content and --force is not set, skip network entirely for that version")
    args = ap.parse_args()
    m = harvest(limit=args.limit, offset=args.offset, delay=args.delay, force=args.force,
                tool_id=args.tool_id, version_id=args.version_id, max_items=args.max_items,
                aggressive=args.aggressive, progress_interval=max(0, args.progress_interval),
                skip_unchanged=args.skip_unchanged, assume_immutable=args.assume_immutable)
    print(json.dumps(m.get("summary", {}), indent=2))


if __name__ == "__main__":
    main()
