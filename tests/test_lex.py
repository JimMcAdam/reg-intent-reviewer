import json
import os

import pytest

from reg_intent_reviewer import config, fetch
from reg_intent_reviewer.lex import LexClient, LexError
from reg_intent_reviewer.sources import normalise
from reg_intent_reviewer.examples import load_example


def test_lex_client_posts_json_and_returns_payload(fake_session, fake_response):
    session = fake_session(fake_response([{"id": "x"}]))
    client = LexClient(base_url="http://lex.test/", session=session)
    assert client.section_search("storage", legislation_id="uksi/2020/1401") == [{"id": "x"}]
    call = session.calls[0]
    assert call["url"] == "http://lex.test/legislation/section/search"
    assert call["json"]["legislation_id"] == "uksi/2020/1401"


def test_lex_errors_are_wrapped(fake_session, fake_response):
    client = LexClient(session=fake_session(fake_response(None, status_code=404, text="nope")))
    with pytest.raises(LexError, match="HTTP 404"):
        client.explanatory_notes_lookup("uksi/2020/1401")
    client = LexClient(session=fake_session(fake_response(None, status_code=200, text="<html>")))
    with pytest.raises(LexError, match="non-JSON"):
        client.legislation_lookup("uksi", 2020, 1401)


def test_cached_lex_semantic_search_found_b6_1a():
    """Offline record of what Lex returned for a plain-English description of the rule."""
    cached = json.loads((config.SOURCES_DIR / "lex/lex_b6_semantic_search.json").read_text(encoding="utf8"))
    target = normalise(load_example("storage-b6")["rule"]["text"])
    hits = [normalise(h["text"]) for h in cached["response"]]
    assert any(target in h for h in hits)
    assert cached["retrieved"] == "2026-12-10"
    assert cached["lex_request"]["endpoint"] == "/legislation/section/search"


def test_refresh_lex_writes_wrapped_responses(tmp_path, monkeypatch, fake_session, fake_response):
    spec = [{"id": "t", "purpose": "p", "endpoint": "/legislation/lookup",
             "body": {"legislation_type": "uksi", "year": 2020, "number": 1401}, "file": "lex/t.json"}]
    req = tmp_path / "req.json"
    req.write_text(json.dumps(spec), encoding="utf8")
    monkeypatch.setattr(config, "LEX_REQUESTS_PATH", req)
    monkeypatch.setattr(config, "SOURCES_DIR", tmp_path)
    client = LexClient(session=fake_session(fake_response({"title": "T"})))
    assert fetch.refresh_lex(log=lambda m: None, client=client) == 0
    saved = json.loads((tmp_path / "lex/t.json").read_text(encoding="utf8"))
    assert saved["response"] == {"title": "T"} and saved["lex_request"]["endpoint"] == "/legislation/lookup"


def test_refresh_lex_counts_failures(tmp_path, monkeypatch, fake_session, fake_response):
    spec = [{"id": "t", "purpose": "p", "endpoint": "/x", "body": {}, "file": "lex/t.json"}]
    req = tmp_path / "req.json"
    req.write_text(json.dumps(spec), encoding="utf8")
    monkeypatch.setattr(config, "LEX_REQUESTS_PATH", req)
    monkeypatch.setattr(config, "SOURCES_DIR", tmp_path)
    client = LexClient(session=fake_session(fake_response(None, status_code=500, text="boom")))
    assert fetch.refresh_lex(log=lambda m: None, client=client) == 1


@pytest.mark.network
def test_live_lex_finds_b6_1a():
    client = LexClient()
    hits = client.section_search("licensee must not own, develop, manage or operate an electricity storage facility")
    target = normalise(load_example("storage-b6")["rule"]["text"])
    assert any(target in normalise(h["text"]) for h in hits)
