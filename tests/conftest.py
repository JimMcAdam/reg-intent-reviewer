import copy
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from reg_intent_reviewer import config  # noqa: E402
from reg_intent_reviewer.examples import example_ids, load_example  # noqa: E402


def pytest_collection_modifyitems(config, items):  # noqa: D103
    if os.environ.get("RUN_NETWORK") == "1":
        return
    skip = pytest.mark.skip(reason="network test; set RUN_NETWORK=1 to run")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(params=example_ids())
def example_id(request):
    return request.param


@pytest.fixture
def example(example_id):
    return load_example(example_id)


@pytest.fixture
def storage():
    return load_example("storage-b6")


@pytest.fixture
def storage_analysis():
    return json.loads((config.ANALYSES_DIR / "storage-b6.json").read_text(encoding="utf8"))


@pytest.fixture
def no_keys(monkeypatch):
    for name in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "REG_REVIEW_MODEL", "OPENAI_MODEL",
                 "ANTHROPIC_MODEL", "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "OPENAI_JSON_MODE",
                 "XAI_API_KEY", "XAI_MODEL", "XAI_BASE_URL", "XAI_JSON_MODE"):
        monkeypatch.delenv(name, raising=False)


class FakeResponse:
    def __init__(self, payload=None, status_code=200, text=None):
        self._payload = payload
        self.status_code = status_code
        self.text = text if text is not None else json.dumps(payload)

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class FakeSession:
    """Records POSTs and returns canned responses (no network)."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, headers=None, json=None, timeout=None):  # noqa: A002
        self.calls.append({"url": url, "headers": headers or {}, "json": json, "timeout": timeout})
        return self.responses.pop(0)


@pytest.fixture
def fake_session():
    return FakeSession


@pytest.fixture
def fake_response():
    return FakeResponse


@pytest.fixture
def llm_reply(storage_analysis):
    """A model reply: the shipped analysis as JSON inside a markdown fence, as chatty models do."""
    payload = copy.deepcopy(storage_analysis)
    payload["meta"] = {"backend": "llm", "generated_at": "2026-01-01", "review_status": "UNREVIEWED_AI_OUTPUT"}
    return "Sure! Here is the analysis:\n```json\n" + json.dumps(payload) + "\n```\n"
