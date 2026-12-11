"""Default backend: loads the pre-generated analysis shipped in data/analyses/.

Needs no network and no API key.  The shipped analyses were drafted from the
cached sources and are checked by the test-suite (schema, consistency, and
every evidence id exists), but their reasoning has *not* been reviewed by a
lawyer - see README, "Limitations".
"""

from __future__ import annotations

import json
from typing import Any

from .. import config
from ..analysis import validate_analysis
from ..examples import Example
from .base import AnalysisBackend, BackendUnavailable


class PrecomputedBackend(AnalysisBackend):
    name = "precomputed"

    def analyze(self, example: Example) -> dict[str, Any]:
        path = config.ANALYSES_DIR / f"{example['id']}.json"
        if not path.exists():
            raise BackendUnavailable(
                f"No precomputed analysis for {example['id']!r} (expected {path}). "
                "Use an LLM backend (--backend openai|anthropic|grok) or add the file.")
        analysis = json.loads(path.read_text(encoding="utf8"))
        return validate_analysis(analysis, example)
