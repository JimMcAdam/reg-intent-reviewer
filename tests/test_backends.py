import copy
import json

import pytest

from reg_intent_reviewer.analysis import AnalysisInvalid
from reg_intent_reviewer.backends import (BACKEND_NAMES, AnthropicBackend, BackendError, BackendUnavailable, OpenAIBackend,
                                          PrecomputedBackend, backend_status, make_backend)
from reg_intent_reviewer.backends.llm import extract_json
from reg_intent_reviewer.backends.prompt import build_prompts


def test_precomputed_backend_needs_no_key_and_returns_valid_analysis(example, no_keys):
    analysis = PrecomputedBackend().analyze(example)
    assert analysis["example_id"] == example["id"]
    assert analysis["meta"]["backend"] == "precomputed"
    assert analysis["meta"]["review_status"] == "precomputed_source_checked_not_legally_reviewed"


def test_precomputed_backend_missing_file(storage, monkeypatch, tmp_path):
    from reg_intent_reviewer import config
    monkeypatch.setattr(config, "ANALYSES_DIR", tmp_path)
    with pytest.raises(BackendUnavailable, match="No precomputed analysis"):
        PrecomputedBackend().analyze(storage)


def test_backend_status_and_auto_selection(no_keys):
    env = {}
    assert "not available" in backend_status(env)["openai"]
    assert make_backend("auto", env=env).name == "precomputed"
    assert make_backend("auto", env={"OPENAI_API_KEY": "k"}).name == "openai"
    assert make_backend("auto", env={"ANTHROPIC_API_KEY": "k"}).name == "anthropic"
    assert make_backend("auto", env={"OPENAI_API_KEY": "k", "ANTHROPIC_API_KEY": "k"}).name == "openai"
    with pytest.raises(ValueError):
        make_backend("nonsense")


def test_llm_backends_refuse_to_run_without_a_key(no_keys):
    with pytest.raises(BackendUnavailable, match="OPENAI_API_KEY"):
        make_backend("openai", env={})
    with pytest.raises(BackendUnavailable, match="ANTHROPIC_API_KEY"):
        make_backend("anthropic", env={"OPENAI_API_KEY": "x"})
    with pytest.raises(BackendUnavailable):
        OpenAIBackend(env={"OPENAI_API_KEY": "   "})


def test_extract_json_handles_fences_and_chatter():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('Here:\n```json\n{"a": {"b": 2}}\n```\nbye') == {"a": {"b": 2}}
    assert extract_json('blah {"a": 3} blah') == {"a": 3}
    with pytest.raises(BackendError):
        extract_json("no json here")
    with pytest.raises(BackendError):
        extract_json("[1, 2, 3]")


def test_prompt_contains_rule_and_evidence_but_no_answer(storage):
    system, user = build_prompts(storage)
    assert storage["rule"]["text"] in user
    assert '"id": "P1"' in user and "market-based and competitive" in user
    assert "JSON SCHEMA" in user
    assert "Never quote or paraphrase a source you were not given" in system
    # the shipped (precomputed) conclusions must not leak into the prompt
    assert "OVER-CAPTURED" not in user and "over_captured" in user  # only as a schema enum value


def test_openai_backend_with_mocked_http(storage, llm_reply, fake_session, fake_response):
    session = fake_session(fake_response({"choices": [{"message": {"content": llm_reply}}]}))
    env = {"OPENAI_API_KEY": "sk-test", "REG_REVIEW_MODEL": "my-model", "OPENAI_BASE_URL": "http://localhost:9/v1/"}
    backend = OpenAIBackend(env=env, session=session)
    analysis = backend.analyze(storage)

    call = session.calls[0]
    assert call["url"] == "http://localhost:9/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer sk-test"
    assert call["json"]["model"] == "my-model" and call["json"]["temperature"] == 0
    assert call["json"]["response_format"] == {"type": "json_object"}
    assert call["json"]["messages"][1]["role"] == "user" and storage["rule"]["text"] in call["json"]["messages"][1]["content"]
    assert analysis["meta"]["backend"] == "openai"
    assert analysis["meta"]["model"] == "my-model"
    assert analysis["meta"]["review_status"] == "UNREVIEWED_AI_OUTPUT"   # always stamped, whatever the model says
    assert analysis["scope"]["verdict"]["mismatch"] == "material"


def test_openai_json_mode_can_be_disabled(storage, llm_reply, fake_session, fake_response):
    session = fake_session(fake_response({"choices": [{"message": {"content": llm_reply}}]}))
    OpenAIBackend(env={"OPENAI_API_KEY": "k", "OPENAI_JSON_MODE": "0"}, session=session).analyze(storage)
    assert "response_format" not in session.calls[0]["json"]


def test_anthropic_backend_with_mocked_http(storage, llm_reply, fake_session, fake_response):
    session = fake_session(fake_response({"content": [{"type": "text", "text": llm_reply}]}))
    backend = AnthropicBackend(model="claude-test", env={"ANTHROPIC_API_KEY": "ak-test"}, session=session)
    analysis = backend.analyze(storage)
    call = session.calls[0]
    assert call["url"] == "https://api.anthropic.com/v1/messages"
    assert call["headers"]["x-api-key"] == "ak-test" and call["headers"]["anthropic-version"]
    assert call["json"]["model"] == "claude-test" and "system" in call["json"]
    assert analysis["meta"]["backend"] == "anthropic" and analysis["meta"]["model"] == "claude-test"


def test_model_precedence_cli_arg_then_env(fake_session):
    env = {"OPENAI_API_KEY": "k", "REG_REVIEW_MODEL": "from-env", "OPENAI_MODEL": "legacy"}
    assert OpenAIBackend(env=env, session=fake_session()).model == "from-env"
    assert OpenAIBackend(model="from-arg", env=env, session=fake_session()).model == "from-arg"
    assert OpenAIBackend(env={"OPENAI_API_KEY": "k", "OPENAI_MODEL": "legacy"}, session=fake_session()).model == "legacy"


def test_hallucinated_evidence_id_is_rejected(storage, storage_analysis, fake_session, fake_response):
    bad = copy.deepcopy(storage_analysis)
    bad["purpose"]["objectives"][0]["evidence"] = ["P1", "Z42"]
    session = fake_session(fake_response({"choices": [{"message": {"content": json.dumps(bad)}}]}))
    with pytest.raises(AnalysisInvalid, match="Z42"):
        OpenAIBackend(env={"OPENAI_API_KEY": "k"}, session=session).analyze(storage)


def test_schema_violation_from_model_is_rejected(storage, storage_analysis, fake_session, fake_response):
    bad = copy.deepcopy(storage_analysis)
    bad["scope"]["verdict"]["confidence"] = "absolutely certain"
    session = fake_session(fake_response({"choices": [{"message": {"content": json.dumps(bad)}}]}))
    with pytest.raises(AnalysisInvalid):
        OpenAIBackend(env={"OPENAI_API_KEY": "k"}, session=session).analyze(storage)


def test_non_json_reply_and_http_errors_are_reported(storage, fake_session, fake_response):
    session = fake_session(fake_response({"choices": [{"message": {"content": "I cannot help with that"}}]}))
    with pytest.raises(BackendError, match="not valid JSON"):
        OpenAIBackend(env={"OPENAI_API_KEY": "k"}, session=session).analyze(storage)
    session = fake_session(fake_response(None, status_code=401, text="invalid api key"))
    with pytest.raises(BackendError, match="HTTP 401"):
        OpenAIBackend(env={"OPENAI_API_KEY": "k"}, session=session).analyze(storage)
    session = fake_session(fake_response({"unexpected": True}))
    with pytest.raises(BackendError, match="unexpected response shape"):
        AnthropicBackend(env={"ANTHROPIC_API_KEY": "k"}, session=session).analyze(storage)


# --- Grok (xAI) ---------------------------------------------------------------

def test_grok_is_a_named_backend_needing_its_own_key(no_keys):
    from reg_intent_reviewer.backends import GrokBackend
    assert "grok" in BACKEND_NAMES
    assert make_backend("grok", env={"XAI_API_KEY": "k"}).name == "grok"
    assert "not available" in backend_status({})["grok"]
    assert "XAI_API_KEY set" in backend_status({"XAI_API_KEY": "k"})["grok"]
    with pytest.raises(BackendUnavailable, match="XAI_API_KEY"):
        make_backend("grok", env={"OPENAI_API_KEY": "x", "ANTHROPIC_API_KEY": "y"})
    with pytest.raises(BackendUnavailable):
        GrokBackend(env={"XAI_API_KEY": "  "})


def test_auto_selection_includes_grok_last(no_keys):
    assert make_backend("auto", env={"XAI_API_KEY": "k"}).name == "grok"
    assert make_backend("auto", env={"XAI_API_KEY": "k", "ANTHROPIC_API_KEY": "k"}).name == "anthropic"
    assert make_backend("auto", env={"XAI_API_KEY": "k", "OPENAI_API_KEY": "k"}).name == "openai"
    assert make_backend("auto", env={}).name == "precomputed"


def test_grok_backend_with_mocked_http(storage, llm_reply, fake_session, fake_response):
    from reg_intent_reviewer.backends import GrokBackend
    from reg_intent_reviewer.backends.llm import DEFAULT_GROK_MODEL
    session = fake_session(fake_response({"choices": [{"message": {"content": llm_reply}}]}))
    analysis = GrokBackend(env={"XAI_API_KEY": "xai-test"}, session=session).analyze(storage)

    call = session.calls[0]
    assert call["url"] == "https://api.x.ai/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer xai-test"
    assert call["json"]["model"] == DEFAULT_GROK_MODEL == "grok-4.7"
    assert call["json"]["temperature"] == 0
    assert call["json"]["response_format"] == {"type": "json_object"}
    assert [m["role"] for m in call["json"]["messages"]] == ["system", "user"]
    assert storage["rule"]["text"] in call["json"]["messages"][1]["content"]
    assert analysis["meta"]["backend"] == "grok"
    assert analysis["meta"]["model"] == "grok-4.7"
    assert analysis["meta"]["review_status"] == "UNREVIEWED_AI_OUTPUT"
    assert analysis["scope"]["verdict"]["mismatch"] == "material"


def test_grok_base_url_and_json_mode_are_configurable(storage, llm_reply, fake_session, fake_response):
    from reg_intent_reviewer.backends import GrokBackend
    ok = {"choices": [{"message": {"content": llm_reply}}]}

    session = fake_session(fake_response(ok))
    GrokBackend(env={"XAI_API_KEY": "k", "XAI_BASE_URL": "https://us.api.x.ai/v1/"}, session=session).analyze(storage)
    assert session.calls[0]["url"] == "https://us.api.x.ai/v1/chat/completions"

    # generic OPENAI_BASE_URL override is honoured when XAI_BASE_URL is not set ...
    session = fake_session(fake_response(ok))
    GrokBackend(env={"XAI_API_KEY": "k", "OPENAI_BASE_URL": "http://gateway.local/v1"}, session=session).analyze(storage)
    assert session.calls[0]["url"] == "http://gateway.local/v1/chat/completions"

    # ... but XAI_BASE_URL wins over it
    session = fake_session(fake_response(ok))
    GrokBackend(env={"XAI_API_KEY": "k", "XAI_BASE_URL": "https://a.test/v1",
                     "OPENAI_BASE_URL": "https://b.test/v1"}, session=session).analyze(storage)
    assert session.calls[0]["url"] == "https://a.test/v1/chat/completions"

    session = fake_session(fake_response(ok))
    GrokBackend(env={"XAI_API_KEY": "k", "XAI_JSON_MODE": "0"}, session=session).analyze(storage)
    assert "response_format" not in session.calls[0]["json"]


def test_grok_model_precedence(fake_session):
    from reg_intent_reviewer.backends import GrokBackend
    env = {"XAI_API_KEY": "k", "XAI_MODEL": "grok-x", "OPENAI_MODEL": "not-for-grok"}
    assert GrokBackend(env=env, session=fake_session()).model == "grok-x"
    assert GrokBackend(env={**env, "REG_REVIEW_MODEL": "from-env"}, session=fake_session()).model == "from-env"
    assert GrokBackend(model="from-arg", env=env, session=fake_session()).model == "from-arg"
    # an OpenAI model setting must not leak into the Grok backend
    assert GrokBackend(env={"XAI_API_KEY": "k", "OPENAI_MODEL": "gpt-x"}, session=fake_session()).model == "grok-4.7"


def test_grok_errors_are_reported_with_its_own_name(storage, storage_analysis, fake_session, fake_response):
    from reg_intent_reviewer.backends import GrokBackend
    session = fake_session(fake_response(None, status_code=401, text="bad key"))
    with pytest.raises(BackendError, match="grok: HTTP 401"):
        GrokBackend(env={"XAI_API_KEY": "k"}, session=session).analyze(storage)
    session = fake_session(fake_response({"choices": [{"message": {"content": "sorry"}}]}))
    with pytest.raises(BackendError, match="not valid JSON"):
        GrokBackend(env={"XAI_API_KEY": "k"}, session=session).analyze(storage)
    session = fake_session(fake_response({"unexpected": True}))
    with pytest.raises(BackendError, match="grok: unexpected response shape"):
        GrokBackend(env={"XAI_API_KEY": "k"}, session=session).analyze(storage)
    bad = copy.deepcopy(storage_analysis)
    bad["purpose"]["objectives"][0]["evidence"] = ["Z42"]
    session = fake_session(fake_response({"choices": [{"message": {"content": json.dumps(bad)}}]}))
    with pytest.raises(AnalysisInvalid, match="Z42"):
        GrokBackend(env={"XAI_API_KEY": "k"}, session=session).analyze(storage)
