"""Validation of analysis objects, whatever backend produced them.

Two layers:

1. JSON-Schema validation (structure and vocabularies);
2. consistency checks that need the example: every evidence id an analysis cites
   must exist in the example, and the verdict, recommendation and draft text must
   agree with each other.

An LLM that invents a source id, or recommends an amendment while saying there
is no mismatch, is rejected here rather than shown to a reader.
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

import jsonschema

from . import config
from .examples import Example, evidence_index


class AnalysisInvalid(ValueError):
    """Raised when an analysis does not meet the schema or consistency rules."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@lru_cache(maxsize=1)
def load_schema() -> dict[str, Any]:
    return json.loads(config.SCHEMA_PATH.read_text(encoding="utf8"))


def _iter_refs(analysis: dict[str, Any]):
    """Yield (where, evidence-id) for every evidence reference in an analysis."""
    for obj in analysis["purpose"]["objectives"]:
        for ref in obj["evidence"]:
            yield f"purpose.objectives[{obj['id']}]", ref
    for case in analysis["scope"]["cases"]:
        for ref in case["evidence"]:
            yield f"scope.cases[{case['id']}]", ref
    for i, sg in enumerate(analysis["amendment"]["safeguards"]):
        for ref in sg["evidence"]:
            yield f"amendment.safeguards[{i}]", ref
    for i, ca in enumerate(analysis["counterarguments"]):
        for ref in ca["evidence"]:
            yield f"counterarguments[{i}]", ref


def check_analysis(analysis: Any, example: Example | None = None) -> list[str]:
    """Return a list of problems (empty list = valid)."""
    validator = jsonschema.Draft202012Validator(load_schema())
    problems = [f"schema: {'/'.join(map(str, e.path)) or '<root>'}: {e.message}"
                for e in sorted(validator.iter_errors(analysis), key=lambda e: list(map(str, e.path)))]
    if problems:
        return problems  # semantic checks assume a well-formed object

    if example is not None:
        if analysis["example_id"] != example["id"]:
            problems.append(f"example_id {analysis['example_id']!r} does not match {example['id']!r}")
        known = evidence_index(example)
        for where, ref in _iter_refs(analysis):
            if ref not in known:
                problems.append(f"{where}: cites unknown evidence id {ref!r}")

    verdict = analysis["scope"]["verdict"]["mismatch"]
    amendment = analysis["amendment"]
    rec = amendment["recommendation"]
    if verdict == "none" and rec != "no_change":
        problems.append("verdict 'none' but an amendment is proposed")
    if verdict == "material" and rec == "no_change":
        problems.append("verdict 'material' but recommendation is 'no_change'")
    if rec == "amend" and not (amendment["draft_text"] or "").strip():
        problems.append("recommendation 'amend' needs draft_text")
    if rec == "no_change" and amendment["draft_text"]:
        problems.append("recommendation 'no_change' must not carry draft_text")
    over = [c for c in analysis["scope"]["cases"] if c["classification"] == "over_captured"]
    if verdict == "none" and over:
        problems.append("verdict 'none' but a case is classified over_captured")
    if verdict in ("minor", "material") and not over and not any(
            c["classification"] in ("under_captured", "ambiguous") for c in analysis["scope"]["cases"]):
        problems.append(f"verdict {verdict!r} but no case is over_captured, under_captured or ambiguous")
    return problems


def validate_analysis(analysis: Any, example: Example | None = None) -> dict[str, Any]:
    """Return the analysis if valid, else raise AnalysisInvalid."""
    problems = check_analysis(analysis, example)
    if problems:
        raise AnalysisInvalid(problems)
    return analysis
