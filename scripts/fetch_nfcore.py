#!/usr/bin/env python3
"""
Harvest nf-core Nextflow pipelines from GitHub.

Downloads repo archives from the nf-core org via the GitHub API and extracts
them into harvest/nfcore/<repo>@<sha>/, recording where main.nf is located.

Auth: set GITHUB_TOKEN to increase rate limits.

Usage examples:
  python scripts/fetch_nfcore.py --max-items 5
  python scripts/fetch_nfcore.py --include rnaseq,methylseq --max-items 2
"""
import argparse
import io
import json
import os
import re
import sys
import tarfile
import time
from typing import Any, Dict, List, Optional

import requests


ORG = "nf-core"
OUT_ROOT = os.path.join("harvest", "nfcore")
MANIFEST = os.path.join(OUT_ROOT, "manifest.json")


def ensure_dirs():
    os.makedirs(OUT_ROOT, exist_ok=True)


def gh_get(url: str, params: Optional[Dict[str, Any]] = None) -> requests.Response:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = requests.get(url, headers=headers, params=params, timeout=60)
    r.raise_for_status()
    return r


def list_repos() -> List[Dict[str, Any]]:
    repos: List[Dict[str, Any]] = []
    page = 1
    per_page = 100
    while True:
        r = gh_get(f"https://api.github.com/orgs/{ORG}/repos", params={"per_page": per_page, "page": page})
        chunk = r.json()
        if not chunk:
            break
        repos.extend(chunk)
        if len(chunk) < per_page:
            break
        page += 1
    return repos


def download_repo_archive(repo: Dict[str, Any]) -> Dict[str, Any]:
    name = repo["name"]
    default_branch = repo.get("default_branch") or "main"
    # Prefer tarball for easy extraction
    url = f"https://api.github.com/repos/{ORG}/{name}/tarball/{default_branch}"
    r = gh_get(url)
    # Extract commit SHA from content-disposition if present
    sha = repo.get("pushed_at", "")
    cd = r.headers.get("content-disposition", "")
    m = re.search(r"/([0-9a-f]{7,40})\.tar\.gz", cd)
    if m:
        sha = m.group(1)
    buf = io.BytesIO(r.content)
    # Extract to OUT_ROOT/name@sha
    out_dir = os.path.join(OUT_ROOT, f"{name}@{sha}")
    os.makedirs(out_dir, exist_ok=True)
    with tarfile.open(fileobj=buf, mode="r:gz") as tar:
        # Tarballs typically contain a single top-level folder, strip it
        top_prefix = None
        for member in tar.getmembers():
            if member.isdir() and top_prefix is None:
                top_prefix = member.name
                break
        tar.extractall(out_dir)
        # If top-level folder created, flatten
        # Move contents of out_dir/top_prefix/* into out_dir
        if top_prefix and os.path.isdir(os.path.join(out_dir, top_prefix)):
            tp = os.path.join(out_dir, top_prefix)
            for root, dirs, files in os.walk(tp):
                rel = os.path.relpath(root, tp)
                target = os.path.join(out_dir, rel)
                os.makedirs(target, exist_ok=True)
                for d in dirs:
                    os.makedirs(os.path.join(target, d), exist_ok=True)
                for f in files:
                    src = os.path.join(root, f)
                    dst = os.path.join(target, f)
                    if not os.path.exists(dst):
                        os.replace(src, dst)
            # Remove the now-empty folder tree
            try:
                import shutil
                shutil.rmtree(tp)
            except Exception:
                pass

    # Guess main.nf
    main_rel = None
    for root, _, files in os.walk(out_dir):
        for f in files:
            if f == "main.nf":
                main_rel = os.path.relpath(os.path.join(root, f), out_dir)
                break
        if main_rel:
            break
    return {"repo": name, "sha": sha, "out_dir": out_dir, "main_rel": main_rel}


def load_manifest() -> Dict[str, Any]:
    if os.path.exists(MANIFEST):
        try:
            return json.load(open(MANIFEST, "r", encoding="utf-8"))
        except Exception:
            return {"items": []}
    return {"items": []}


def save_manifest(m: Dict[str, Any]):
    os.makedirs(OUT_ROOT, exist_ok=True)
    json.dump(m, open(MANIFEST, "w", encoding="utf-8"), indent=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-items", type=int, default=0, help="Max repos to download (0=all)")
    ap.add_argument("--include", type=str, default=None, help="Comma-separated substrings to filter repo names (e.g., rnaseq,methylseq)")
    ap.add_argument("--delay", type=float, default=0.1, help="Delay between downloads")
    args = ap.parse_args()

    ensure_dirs()
    manifest = load_manifest()
    items: List[Dict[str, Any]] = manifest.setdefault("items", [])

    allow: Optional[List[str]] = None
    if args.include:
        allow = [s.strip().lower() for s in args.include.split(",") if s.strip()]

    repos = list_repos()
    saved = 0
    for repo in repos:
        name = repo["name"].lower()
        if allow and not any(a in name for a in allow):
            continue
        try:
            info = download_repo_archive(repo)
            status = "saved" if info.get("main_rel") else "no-main"
            info["status"] = status
            items.append(info)
            if status == "saved":
                saved += 1
        except Exception as e:
            items.append({"repo": repo["name"], "error": str(e), "status": "error"})
        save_manifest({"items": items, "summary": {"saved": saved, "total": len(items)}})
        time.sleep(args.delay)
        if args.max_items and saved >= args.max_items:
            break

    print(json.dumps({"saved": saved, "total": len(items)}, indent=2))


if __name__ == "__main__":
    main()

