"""Refresh the cached source files (optional - the demo works offline).

Two kinds of cache entry are refreshed:

* **Direct downloads** listed in `data/sources/MANIFEST.json` with a `fetch.url` (legislation.gov.uk
  data.xml, Ofgem / NESO / BNetzA PDFs).  PDFs are converted to text with
  `pdftotext -layout` (poppler-utils).
* **Lex API responses** described in `data/lex_requests.json`.

Entries whose `fetch` is `null` were captured by hand through a web reader (JS-rendered pages
or sites that block scripted downloads) and must be refreshed manually.

After a refresh run `python -m reg_intent_reviewer verify` - if a source changed, a
quotation may no longer match, and that is exactly what you want to find out.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import requests

from . import config
from .lex import LexClient, LexError, utc_today

USER_AGENT = "reg-intent-reviewer/0.1 (prototype; contact: see README)"


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest() -> dict[str, Any]:
    return json.loads(config.MANIFEST_PATH.read_text(encoding="utf8"))


def save_manifest(manifest: dict[str, Any]) -> None:
    config.MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                                    encoding="utf8")


def rehash_manifest() -> dict[str, Any]:
    """Recompute sha256 for every file listed in the manifest (no network)."""
    manifest = load_manifest()
    for src in manifest["sources"]:
        path = config.SOURCES_DIR / src["file"]
        src["sha256"] = sha256_of(path)
    save_manifest(manifest)
    return manifest


def _pdf_to_text(pdf: Path, txt: Path) -> None:
    if shutil.which("pdftotext") is None:
        raise RuntimeError("pdftotext (poppler-utils) is required to refresh PDF sources")
    subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], check=True)


def refresh_direct(log: Callable[[str], None] = print, only: str | None = None) -> int:
    """Re-download every source that has a fetch URL.  Returns the number of failures."""
    manifest = load_manifest()
    failures = 0
    for src in manifest["sources"]:
        fetch = src.get("fetch")
        if not fetch or (only and only != src["id"]):
            continue
        dest = config.SOURCES_DIR / src["file"]
        try:
            resp = requests.get(fetch["url"], timeout=90, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
        except requests.RequestException as exc:
            log(f"FAIL  {src['id']}: {exc}")
            failures += 1
            continue
        dest.write_bytes(resp.content)
        if src.get("text_file"):
            _pdf_to_text(dest, config.SOURCES_DIR / src["text_file"])
        src["retrieved"] = utc_today()
        src["sha256"] = sha256_of(dest)
        log(f"ok    {src['id']} ({len(resp.content):,} bytes)")
    save_manifest(manifest)
    return failures


def refresh_lex(log: Callable[[str], None] = print, client: LexClient | None = None) -> int:
    """Re-run every request in data/lex_requests.json and cache the responses."""
    client = client or LexClient()
    requests_spec = json.loads(config.LEX_REQUESTS_PATH.read_text(encoding="utf8"))
    failures = 0
    for spec in requests_spec:
        dest = config.SOURCES_DIR / spec["file"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            response = client.post(spec["endpoint"], spec["body"])
        except LexError as exc:
            log(f"FAIL  {spec['id']}: {exc}")
            failures += 1
            continue
        wrapped = {
            "lex_request": {"endpoint": spec["endpoint"], "body": spec["body"],
                            "base_url": client.base_url},
            "retrieved": utc_today(),
            "response": response,
        }
        dest.write_text(json.dumps(wrapped, indent=1, ensure_ascii=False) + "\n", encoding="utf8")
        n = len(response) if isinstance(response, list) else 1
        log(f"ok    {spec['id']} ({n} result(s))")
    return failures
