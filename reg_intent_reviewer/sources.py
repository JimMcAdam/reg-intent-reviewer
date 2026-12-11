"""Reading cached source documents and checking quotations against them.

The central promise of this prototype is: *every quotation shown in a report
is verbatim from a cached source file*.  This module implements that check.

Matching is deliberately forgiving about typography only (curly vs straight
quotes, dashes, whitespace, page-break form feeds and the "(a)" style list
labels that legislation.gov.uk stores separately from the text).  If a quote
differs in any *word*, verification fails.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from functools import lru_cache
from typing import Any

from . import config

# Elements whose text is not part of the legal text (numbers, commentary, metadata).
_SKIP_TAGS = {"Pnumber", "CommentaryRef", "Commentary", "Footnotes", "Footnote", "Metadata",
              "FootnoteRef"}
# Inline elements: no whitespace is inserted at their boundaries.
_INLINE_TAGS = {"Term", "Emphasis", "Strong", "Citation", "CitationSubRef", "Addition", "Repeal",
                "Substitution", "InlineAmendment", "Abbreviation", "Acronym", "Span", "Superior",
                "Inferior", "Underline", "Definition", "Proviso", "Expanded", "SmallCaps", "Uppercase",
                "Strike", "Character", "Underline"}

_LIST_LABEL = re.compile(r"^\(?[A-Za-z0-9]{1,4}\)\s+")
_TRANSLATE = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201c": '"', "\u201d": '"', "\u201e": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u00a0": " ", "\u00ad": "", "\u200b": "",
    "\u000c": " ",
})


def normalise(text: str) -> str:
    """Collapse typography and whitespace so quotes can be compared fairly."""
    text = text.translate(_TRANSLATE)
    return re.sub(r"\s+", " ", text).strip()


def _loose(text: str) -> str:
    """Alphanumerics only, lower-cased: a last-resort comparison (reported as 'loose')."""
    return re.sub(r"[^0-9a-z]", "", normalise(text).lower())


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _collect(el: ET.Element, out: list[str]) -> None:
    tag = _local(el.tag)
    if tag in _SKIP_TAGS:
        return
    block = tag not in _INLINE_TAGS
    if block:
        out.append(" ")
    if el.text:
        out.append(el.text)
    for child in el:
        _collect(child, out)
        if child.tail:
            out.append(child.tail)
    if block:
        out.append(" ")


def xml_text(path) -> str:
    """Plain text of a legislation.gov.uk CLML file, without clause numbers."""
    root = ET.parse(path).getroot()
    parts: list[str] = []
    _collect(root, parts)
    return normalise("".join(parts))


def _json_text(path) -> str:
    """All 'text' fields inside a cached Lex response."""
    data = json.loads(path.read_text(encoding="utf8"))
    chunks: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "text" and isinstance(value, str):
                    chunks.append(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    walk(data)
    return normalise("\n".join(chunks))


@lru_cache(maxsize=None)
def load_manifest() -> dict[str, dict[str, Any]]:
    """Manifest entries keyed by source id."""
    raw = json.loads(config.MANIFEST_PATH.read_text(encoding="utf8"))
    return {entry["id"]: entry for entry in raw["sources"]}


@lru_cache(maxsize=None)
def source_text(source_id: str) -> str:
    """Normalised plain text of a cached source (PDFs use their pdftotext companion)."""
    entry = load_manifest().get(source_id)
    if entry is None:
        raise KeyError(f"unknown source id: {source_id}")
    path = config.SOURCES_DIR / (entry.get("text_file") or entry["file"])
    suffix = path.suffix.lower()
    if suffix == ".xml":
        return xml_text(path)
    if suffix == ".json":
        return _json_text(path)
    return normalise(path.read_text(encoding="utf8"))


def _strip_label(line: str) -> str:
    return _LIST_LABEL.sub("", line.strip())


def locate(quote: str, source_id: str) -> str | None:
    """Return 'exact', 'loose' or None according to how `quote` matches the source.

    Multi-line quotes (e.g. a clause with (a)/(b) limbs) are checked line by line
    with the list labels removed; every line must be found.
    """
    haystack = source_text(source_id)
    # PDF line-wraps can split a hyphenated word ("Energiever- sorgungssystems"):
    # try the text as-is first, then with such breaks re-joined.
    haystacks = [haystack, re.sub(r"(?<=\w)- (?=[a-zà-ÿ])", "", haystack)]
    lines = [ln for ln in quote.splitlines() if ln.strip()] or [quote]
    modes = []
    loose_hay = None
    for line in lines:
        needle = normalise(_strip_label(line) if len(lines) > 1 else line)
        if any(needle in hay for hay in haystacks):
            modes.append("exact")
            continue
        loose_hay = loose_hay or [_loose(hay) for hay in haystacks]
        if _loose(needle) and any(_loose(needle) in hay for hay in loose_hay):
            modes.append("loose")
        else:
            return None
    return "loose" if "loose" in modes else "exact"
