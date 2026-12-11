import json
import subprocess
import sys
from pathlib import Path

import pytest

from reg_intent_reviewer.cli import main
from reg_intent_reviewer.examples import example_ids

ROOT = Path(__file__).resolve().parent.parent


def test_list(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    for eid in example_ids():
        assert eid in out


@pytest.mark.parametrize("fmt", ["text", "md", "html", "json"])
def test_review_every_example_in_every_format(example_id, fmt, capsys, no_keys):
    assert main(["review", example_id, "--format", fmt]) == 0
    out = capsys.readouterr().out
    assert len(out) > 1500
    if fmt == "json":
        data = json.loads(out)
        assert data["example"]["id"] == example_id and data["analysis"]["example_id"] == example_id


def test_review_storage_core_output(capsys, no_keys):
    assert main(["review", "storage-b6", "--format", "md"]) == 0
    out = capsys.readouterr().out
    assert "grid booster" in out.lower()
    assert "must not own, develop, manage or operate an electricity storage facility" in out
    assert "market-based and competitive" in out
    assert "1B." in out and "dispatched only by" in out


def test_review_unknown_example(capsys):
    assert main(["review", "nope"]) == 2
    assert "unknown example" in capsys.readouterr().err


def test_review_requires_an_id(capsys):
    assert main(["review"]) == 2


def test_llm_backend_without_key_fails_cleanly(capsys, no_keys):
    assert main(["review", "storage-b6", "--backend", "openai"]) == 2
    assert "OPENAI_API_KEY" in capsys.readouterr().err


def test_review_all_to_directory(tmp_path, capsys, no_keys):
    assert main(["review", "--all", "--format", "md", "--out", str(tmp_path)]) == 0
    assert sorted(p.stem for p in tmp_path.glob("*.md")) == example_ids()


def test_review_single_to_file(tmp_path, capsys, no_keys):
    target = tmp_path / "nested" / "report.html"
    assert main(["review", "storage-b6", "--format", "html", "--out", str(target)]) == 0
    assert target.is_file() and target.read_text(encoding="utf8").startswith("<!DOCTYPE html>")


def test_review_single_to_new_directory_with_trailing_slash(tmp_path, capsys, no_keys):
    out = tmp_path / "reports"
    assert main(["review", "storage-b6", "--format", "md", "--out", str(out) + "/"]) == 0
    assert out.is_dir() and [p.name for p in out.iterdir()] == ["storage-b6.md"]


def test_review_single_to_existing_directory(tmp_path, capsys, no_keys):
    assert main(["review", "storage-b6", "--format", "json", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "storage-b6.json").is_file()


def test_verify_passes_on_shipped_data(capsys):
    assert main(["verify"]) == 0
    out = capsys.readouterr().out
    assert out.count("OK") == len(example_ids()) and "FAIL" not in out


def test_backends_command(capsys, no_keys):
    assert main(["backends"]) == 0
    out = capsys.readouterr().out
    assert "precomputed" in out and "OPENAI_API_KEY is not set" in out


def test_schema_command(capsys):
    assert main(["schema"]) == 0
    assert json.loads(capsys.readouterr().out)["title"].startswith("Intent-matching")


def test_module_entry_point_runs_as_documented():
    proc = subprocess.run([sys.executable, "-m", "reg_intent_reviewer", "review", "storage-b6", "--format", "md"],
                          cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "## 4. Proposed minimal amendment" in proc.stdout


def test_cli_grok_backend_without_key_fails_cleanly(capsys, no_keys):
    assert main(["review", "storage-b6", "--backend", "grok"]) == 2
    assert "XAI_API_KEY" in capsys.readouterr().err


def test_cli_backends_lists_grok(capsys, no_keys):
    assert main(["backends"]) == 0
    out = capsys.readouterr().out
    assert "grok" in out and "XAI_API_KEY is not set" in out
