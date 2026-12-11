import hashlib
import json

import pytest

from reg_intent_reviewer import config
from reg_intent_reviewer.examples import (EVIDENCE_KINDS, FACT_STATUSES, evidence_index, example_ids,
                                          load_example, sources_used, verify_example)
from reg_intent_reviewer.sources import load_manifest


def test_three_plus_core_examples_exist():
    ids = example_ids()
    assert "storage-b6" in ids
    assert len(ids) >= 3


def test_every_quotation_is_verbatim_in_the_cached_sources(example):
    problems = verify_example(example, strict=True)
    assert problems == [], "\n".join(map(str, problems))


def test_manifest_hashes_match_files():
    for entry in load_manifest().values():
        path = config.SOURCES_DIR / entry["file"]
        assert path.exists(), entry["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], entry["file"]
        assert entry["retrieved"] and entry["url"].startswith("http")
        if entry.get("text_file"):
            assert (config.SOURCES_DIR / entry["text_file"]).exists()


def test_no_orphan_source_files():
    listed = set()
    for entry in load_manifest().values():
        listed.add(entry["file"])
        if entry.get("text_file"):
            listed.add(entry["text_file"])
    on_disk = {str(p.relative_to(config.SOURCES_DIR)) for p in config.SOURCES_DIR.rglob("*") if p.is_file()}
    assert on_disk - listed - {"MANIFEST.json"} == set()


def test_examples_have_required_structure(example):
    assert example["rule"]["text"].strip() and example["rule"]["url"].startswith("https://")
    kinds = {ev["kind"] for ev in example["evidence"]}
    assert "purpose" in kinds
    assert kinds <= EVIDENCE_KINDS
    for ev in example["evidence"]:
        if ev["kind"] == "context":
            assert ev["status"] in FACT_STATUSES
        if ev["id"].startswith(("P", "K", "C", "X")):
            assert {"P": "purpose", "K": "comparator", "C": "context", "X": "counterpoint"}[ev["id"][0]] == ev["kind"]
    assert len(evidence_index(example)) == len(example["evidence"])
    assert len(sources_used(example)) >= 2


def test_every_example_has_a_precomputed_analysis(example_id):
    assert (config.ANALYSES_DIR / f"{example_id}.json").exists()


def test_storage_example_is_the_b6_paragraph_1a(storage):
    text = storage["rule"]["text"]
    assert text.startswith("The licensee must not own, develop, manage or operate an electricity storage facility")
    assert "is not used to buy or sell electricity in the electricity markets" in text
    assert "SI 2020/1401" in storage["rule"]["citation"]
    assert storage["rule"]["url"] == "https://www.legislation.gov.uk/uksi/2020/1401/made"


def test_figures_from_the_brief_are_labelled_honestly(storage):
    ev = evidence_index(storage)
    assert ev["C1"]["status"] == "verified_with_correction"   # £1.9bn -> £1.96bn
    assert "1.96bn" in ev["C1"]["claim"]
    assert ev["C2"]["status"] == "verified" and "£3.9bn" in ev["C2"]["quote"]
    # The Ofgem document is flagged as distribution guidance, not B6.
    assert "DISTRIBUTION" in ev["C6"]["claim"]
    assert all(e["applies"] == "analogous" for e in storage["evidence"] if e["id"] in ("P4", "P5", "P6", "P7"))


def test_a_fabricated_quote_is_caught(storage):
    storage["evidence"][0]["quote"] += " and also all batteries must be owned by the Crown"
    problems = verify_example(storage)
    assert any("quote not found" in str(p) for p in problems)


def test_a_tampered_cache_file_is_caught(storage, monkeypatch, tmp_path):
    manifest = json.loads(config.MANIFEST_PATH.read_text(encoding="utf8"))
    for s in manifest["sources"]:
        if s["id"] == "si-2020-1401-em":
            s["sha256"] = "0" * 64
    bad = tmp_path / "MANIFEST.json"
    bad.write_text(json.dumps(manifest), encoding="utf8")
    monkeypatch.setattr(config, "MANIFEST_PATH", bad)
    load_manifest.cache_clear()
    try:
        problems = verify_example(storage)
        assert any("sha256 mismatch" in str(p) for p in problems)
    finally:
        monkeypatch.undo()
        load_manifest.cache_clear()
