"""Loading worked examples and verifying that every quotation is genuine.

An *example* (data/examples/<id>.json) holds:

* the rule: verbatim text, citation and URL;
* evidence: quotations (with source id and location) that establish the rule's
  stated purpose, comparators and context figures;
* nothing that is an opinion - opinions live in the *analysis*
  (data/analyses/<id>.json, or produced by an LLM backend).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from . import config
from .fetch import sha256_of
from .sources import load_manifest, locate

Example = dict[str, Any]

EVIDENCE_KINDS = {"purpose", "comparator", "context", "counterpoint"}
FACT_STATUSES = {"verified", "verified_with_correction", "unverified_from_brief", "context_only"}


class ExampleNotFound(KeyError):
    """Raised when an example id does not exist."""


def example_ids() -> list[str]:
    return sorted(p.stem for p in config.EXAMPLES_DIR.glob("*.json"))


def load_example(example_id: str) -> Example:
    path = config.EXAMPLES_DIR / f"{example_id}.json"
    if not path.exists():
        raise ExampleNotFound(example_id)
    return json.loads(path.read_text(encoding="utf8"))


def load_all_examples() -> list[Example]:
    return [load_example(i) for i in example_ids()]


def evidence_index(example: Example) -> dict[str, dict[str, Any]]:
    """Evidence entries keyed by id (P1, C1, K1, ...)."""
    return {ev["id"]: ev for ev in example.get("evidence", [])}


def sources_used(example: Example) -> list[dict[str, Any]]:
    """Manifest entries for every source the example cites, in first-use order."""
    manifest = load_manifest()
    seen: list[str] = []

    def add(source_id: str | None) -> None:
        if source_id and source_id not in seen:
            seen.append(source_id)

    add(example["rule"]["source_id"])
    for variant in example["rule"].get("variants", []):
        add(variant.get("source_id"))
    for ev in example.get("evidence", []):
        add(ev.get("source_id"))
    for check in example.get("cross_checks", []):
        add(check.get("source_id"))
    return [manifest[s] for s in seen]


@dataclass
class Problem:
    """A verification failure."""
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.where}: {self.message}"


def verify_example(example: Example, strict: bool = True) -> list[Problem]:
    """Check an example against the cached sources.

    * every quote / rule text must be found in its source (exact match unless
      `strict` is False, in which case 'loose' typography-insensitive matches pass);
    * every cited source exists in the manifest and its file hash is unchanged;
    * evidence kinds and fact statuses are from the allowed vocabularies.
    """
    problems: list[Problem] = []
    manifest = load_manifest()
    eid = example.get("id", "?")

    def check_quote(where: str, text: str, source_id: str) -> None:
        if source_id not in manifest:
            problems.append(Problem(where, f"unknown source id {source_id!r}"))
            return
        mode = locate(text, source_id)
        if mode is None:
            problems.append(Problem(where, f"quote not found in {source_id}: {text[:80]!r}..."))
        elif mode == "loose" and strict:
            problems.append(Problem(where, f"quote only matches loosely in {source_id}: {text[:80]!r}..."))

    rule = example["rule"]
    check_quote(f"{eid}:rule", rule["text"], rule["source_id"])
    if rule.get("definitions"):
        check_quote(f"{eid}:rule.definitions", rule["definitions"], rule["source_id"])
    for i, variant in enumerate(rule.get("variants", [])):
        check_quote(f"{eid}:rule.variants[{i}]", variant["text"], variant["source_id"])

    ids: set[str] = set()
    for ev in example.get("evidence", []):
        where = f"{eid}:evidence {ev.get('id')}"
        if ev["id"] in ids:
            problems.append(Problem(where, "duplicate evidence id"))
        ids.add(ev["id"])
        if ev.get("kind") not in EVIDENCE_KINDS:
            problems.append(Problem(where, f"kind must be one of {sorted(EVIDENCE_KINDS)}"))
        if ev.get("kind") == "context" and ev.get("status") not in FACT_STATUSES:
            problems.append(Problem(where, f"status must be one of {sorted(FACT_STATUSES)}"))
        if ev.get("status") == "unverified_from_brief" and not ev.get("quote"):
            continue  # honestly labelled as unverified: nothing to check
        if not ev.get("quote"):
            problems.append(Problem(where, "missing quote"))
            continue
        check_quote(where, ev["quote"], ev["source_id"])

    for i, check in enumerate(example.get("cross_checks", [])):
        check_quote(f"{eid}:cross_checks[{i}]", check["text"], check["source_id"])

    for sid in {ev.get("source_id") for ev in example.get("evidence", []) if ev.get("source_id")} | {
            rule["source_id"]}:
        entry = manifest.get(sid)
        if entry is None:
            problems.append(Problem(f"{eid}:manifest", f"source {sid!r} missing from MANIFEST.json"))
            continue
        path = config.SOURCES_DIR / entry["file"]
        if not path.exists():
            problems.append(Problem(f"{eid}:manifest", f"cached file missing: {entry['file']}"))
        elif sha256_of(path) != entry.get("sha256"):
            problems.append(Problem(f"{eid}:manifest", f"sha256 mismatch for {entry['file']} (cache edited?)"))
    return problems


def count_quotations(example: Example) -> int:
    """Number of verbatim passages that verify_example checks for this example."""
    rule = example["rule"]
    n = 1 + bool(rule.get("definitions")) + len(rule.get("variants", []))
    n += len(example.get("cross_checks", []))
    n += sum(1 for ev in example.get("evidence", []) if ev.get("quote"))
    return n
