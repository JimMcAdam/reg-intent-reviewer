import copy
import html

import pytest

from reg_intent_reviewer.backends import PrecomputedBackend
from reg_intent_reviewer.render import FORMATS, render
from reg_intent_reviewer.report import build_report


@pytest.fixture
def analysis(example):
    return PrecomputedBackend().analyze(example)


@pytest.mark.parametrize("fmt", FORMATS)
def test_every_format_renders_every_example(example, analysis, fmt):
    out = render(example, analysis, fmt)
    if fmt == "html":
        assert html.escape(example["title"]) in out
    elif fmt != "json":
        assert example["title"].split("(")[0].strip().split()[0] in out
    assert len(out) > 1500


def test_markdown_report_has_all_required_sections(storage, storage_analysis):
    md = render(storage, storage_analysis, "md")
    for heading in ("## 1. The rule (verbatim)", "## 2. Stated purpose", "## 3. Does the wording match the purpose?",
                    "## 4. Proposed minimal amendment", "## 5. How comparable regimes", "## 6. Context and figures",
                    "## 7. Counter-arguments", "## Sources"):
        assert heading in md
    # verbatim rule text + citation + retrieval date + the key over-capture
    assert "> The licensee must not own, develop, manage or operate an electricity storage facility" in md
    assert "SI 2020/1401" in md and "retrieved 2026-12-10" in md
    assert "OVER-CAPTURED" in md and "MATERIAL MISMATCH" in md
    assert "VERIFIED, WITH A CORRECTION" in md and "£1.96bn" in md.replace("£1,958", "£1.96bn") or "1.96bn" in md
    assert "ANALOGOUS" in md   # the distribution guidance is labelled as analogous
    assert "[unofficial translation]" in md   # German quotes carry a labelled translation


def test_text_report_is_readable_and_width_limited(storage, storage_analysis):
    txt = render(storage, storage_analysis, "text", width=80)
    assert "1. THE RULE (VERBATIM)" in txt and "VERDICT: MATERIAL MISMATCH" in txt
    assert "\x1b[" not in txt
    # every line fits, except unbreakable tokens such as long URLs
    assert all(len(line) <= 80 or " " not in line.strip() for line in txt.splitlines())
    colored = render(storage, storage_analysis, "text", color=True, width=80)
    assert "\x1b[" in colored


def test_html_is_self_contained_and_escaped(storage, storage_analysis):
    ex = copy.deepcopy(storage)
    ex["title"] = "Title <script>alert(1)</script>"
    html_out = render(ex, storage_analysis, "html")
    assert "<script>" not in html_out and "&lt;script&gt;" in html_out
    assert html_out.startswith("<!DOCTYPE html>") and "<style>" in html_out and "http-equiv" not in html_out
    assert "<link" not in html_out and "src=" not in html_out   # no external resources


def test_llm_output_is_visibly_labelled_unreviewed(storage, storage_analysis):
    a = copy.deepcopy(storage_analysis)
    a["meta"].update(backend="openai", model="m1", review_status="UNREVIEWED_AI_OUTPUT",
                     review_note="Not reviewed.")
    md = render(storage, a, "md")
    assert "UNREVIEWED AI OUTPUT" in md.splitlines()[2] or "UNREVIEWED AI OUTPUT" in md[:600]


def test_no_mismatch_result_renders_without_amendment_text():
    from reg_intent_reviewer.examples import load_example
    ex = load_example("psychoactive-substances")
    a = PrecomputedBackend().analyze(ex)
    md = render(ex, a, "md")
    assert "NO MATERIAL MISMATCH" in md and "No change needed" in md
    assert "Illustrative drafting" not in md


def test_unknown_format(storage, storage_analysis):
    with pytest.raises(ValueError):
        render(storage, storage_analysis, "pdf")


def test_blocks_are_plain_tuples(storage, storage_analysis):
    blocks = build_report(storage, storage_analysis)
    assert blocks[0][0] == "title" and all(isinstance(b, tuple) for b in blocks)
