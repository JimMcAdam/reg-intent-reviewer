"""Prompt construction for LLM backends.

Design rule: the model is given the rule text and a numbered list of *verified*
evidence items and must refer to them by id (P1, K2, ...).  It is never asked to
quote sources itself, so it cannot fabricate a quotation; any id it makes up is
caught by analysis.check_analysis.
"""

from __future__ import annotations

import json
from typing import Any

from ..analysis import load_schema
from ..examples import Example
from ..sources import load_manifest

SYSTEM_PROMPT = """You are a careful regulatory analyst helping a policy team review whether the WORDING of a UK rule still matches its STATED PURPOSE.

Method:
1. Summarise the stated purpose using ONLY the supplied evidence items (kind 'purpose'). Distinguish direct statements of purpose from analogous ones (field 'applies').
2. List what the wording covers (read the rule text literally, including definitions and exceptions) and what the purpose actually needs.
3. Test the wording against concrete scenarios: include cases that are correctly captured, correctly excluded, over-captured (caught but not needed for the purpose), under-captured and ambiguous. Be fair to the rule: also state the best arguments FOR the current wording.
4. If, and only if, the wording is materially wider than the purpose, propose the MINIMAL amendment that removes the over-capture while keeping the purpose protected, with safeguards. If the wording matches, say so and propose no amendment. If the evidence is too thin, recommend 'evidence_needed' and say what evidence.

Hard rules:
- Use only the evidence supplied. Refer to evidence by id (for example "P1", "K3"). Never quote or paraphrase a source you were not given, and never invent figures, dates or citations.
- Context items with status 'unverified_from_brief' must not be relied on as facts.
- Be honest about uncertainty: set confidence low or medium when the evidence is analogous, indirect or missing.
- Draft amendment text is illustrative drafting for discussion, not legal advice.
- Output ONLY one JSON object that conforms to the JSON Schema provided. No markdown, no commentary.
- Use schema_version "1.0" and the example_id given. Put "meta" as {"backend":"llm","generated_at":"<today>","review_status":"UNREVIEWED_AI_OUTPUT"} - it will be overwritten.
"""


def _evidence_for_prompt(example: Example) -> list[dict[str, Any]]:
    manifest = load_manifest()
    items = []
    for ev in example.get("evidence", []):
        item = {
            "id": ev["id"],
            "kind": ev["kind"],
            "applies": ev.get("applies"),
            "source": manifest.get(ev.get("source_id", ""), {}).get("title"),
            "location": ev.get("location"),
            "quote": ev.get("quote"),
            "translation_of_german_quote": ev.get("translation"),
            "claim": ev.get("claim"),
            "status": ev.get("status"),
            "note": ev.get("note"),
        }
        items.append({k: v for k, v in item.items() if v is not None})
    return items


def build_prompts(example: Example) -> tuple[str, str]:
    """Return (system_prompt, user_prompt) for an example."""
    payload = {
        "example_id": example["id"],
        "title": example["title"],
        "domain": example.get("domain"),
        "rule": {
            "citation": example["rule"]["citation"],
            "text": example["rule"]["text"],
            "definitions_and_related_provisions": example["rule"].get("definitions"),
            "other_versions": [{"label": v["label"], "text": v["text"], "note": v.get("note")}
                               for v in example["rule"].get("variants", [])],
        },
        "evidence": _evidence_for_prompt(example),
    }
    user = (
        "Analyse this rule.\n\nINPUT:\n" + json.dumps(payload, ensure_ascii=False, indent=1)
        + "\n\nJSON SCHEMA FOR YOUR OUTPUT:\n" + json.dumps(load_schema(), indent=1)
    )
    return SYSTEM_PROMPT, user
