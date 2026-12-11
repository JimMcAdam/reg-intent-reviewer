import copy
import json

import pytest

from reg_intent_reviewer import config
from reg_intent_reviewer.analysis import AnalysisInvalid, check_analysis, load_schema, validate_analysis
from reg_intent_reviewer.examples import load_example


def test_schema_is_itself_valid_json_schema():
    import jsonschema
    jsonschema.Draft202012Validator.check_schema(load_schema())


def test_shipped_analyses_are_valid_and_consistent(example_id):
    analysis = json.loads((config.ANALYSES_DIR / f"{example_id}.json").read_text(encoding="utf8"))
    assert check_analysis(analysis, load_example(example_id)) == []


def test_expected_verdicts_for_the_three_kinds_of_result():
    got = {}
    for eid in ("storage-b6", "late-night-refreshment", "psychoactive-substances"):
        a = json.loads((config.ANALYSES_DIR / f"{eid}.json").read_text(encoding="utf8"))
        got[eid] = (a["scope"]["verdict"]["mismatch"], a["amendment"]["recommendation"])
    assert got["storage-b6"] == ("material", "amend")
    assert got["late-night-refreshment"] == ("minor", "evidence_needed")
    assert got["psychoactive-substances"] == ("none", "no_change")   # the tool can say "no mismatch"


def test_storage_analysis_finds_the_grid_booster_over_capture(storage_analysis):
    over = [c for c in storage_analysis["scope"]["cases"] if c["classification"] == "over_captured"]
    assert over and "grid booster" in over[0]["scenario"].lower()
    draft = storage_analysis["amendment"]["draft_text"]
    for needle in ("not used", "buy or sell", "dispatched only by", "allowances approved by the Authority"):
        assert needle in draft
    assert len(storage_analysis["amendment"]["safeguards"]) >= 4


def test_unknown_evidence_id_is_rejected(storage, storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    bad["scope"]["cases"][0]["evidence"].append("P99")
    assert any("unknown evidence id 'P99'" in p for p in check_analysis(bad, storage))


def test_wrong_example_id_is_rejected(storage, storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    bad["example_id"] = "something-else"
    assert any("does not match" in p for p in check_analysis(bad, storage))


def test_missing_field_fails_schema(storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    del bad["amendment"]
    assert any(p.startswith("schema:") for p in check_analysis(bad))


def test_bad_enum_fails_schema(storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    bad["scope"]["verdict"]["mismatch"] = "catastrophic"
    assert check_analysis(bad)


def test_contradictory_verdict_and_recommendation_rejected(storage, storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    bad["scope"]["verdict"]["mismatch"] = "none"
    problems = check_analysis(bad, storage)
    assert any("verdict 'none' but" in p for p in problems)


def test_amend_requires_draft_text(storage, storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    bad["amendment"]["draft_text"] = None
    assert any("needs draft_text" in p for p in check_analysis(bad, storage))


def test_validate_raises_with_problem_list(storage, storage_analysis):
    bad = copy.deepcopy(storage_analysis)
    bad["example_id"] = "x"
    with pytest.raises(AnalysisInvalid) as exc:
        validate_analysis(bad, storage)
    assert exc.value.problems
