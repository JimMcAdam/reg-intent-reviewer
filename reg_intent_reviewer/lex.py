"""Minimal client for i.AI's *Lex* legislation API (https://lex.lab.i.ai.gov.uk).

Lex is i.AI's open-source "UK legal API for AI agents and researchers" (code:
https://github.com/i-dot-ai/lex).  The public instance at lex.lab.i.ai.gov.uk
needs no API key as of the date this prototype was written (10 Dec 2026).  Its
OpenAPI description lives at /openapi.json.

Only the handful of read-only POST endpoints this prototype uses are wrapped.
Every call is a *search or lookup* - nothing is written to Lex.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

import requests

LEX_BASE_URL = "https://lex.lab.i.ai.gov.uk"
DEFAULT_TIMEOUT = 60


class LexError(RuntimeError):
    """Raised when the Lex API cannot be reached or returns an error."""


class LexClient:
    """Tiny wrapper around the Lex HTTP API."""

    def __init__(self, base_url: str = LEX_BASE_URL, timeout: int = DEFAULT_TIMEOUT,
                 session: requests.Session | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._session = session or requests.Session()

    def post(self, endpoint: str, body: dict[str, Any]) -> Any:
        """POST `body` to `endpoint` and return the decoded JSON."""
        url = self.base_url + endpoint
        try:
            resp = self._session.post(url, json=body, timeout=self.timeout)
        except requests.RequestException as exc:  # network problems
            raise LexError(f"Could not reach Lex at {url}: {exc}") from exc
        if resp.status_code != 200:
            raise LexError(f"Lex {endpoint} returned HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()
        except ValueError as exc:
            raise LexError(f"Lex {endpoint} returned non-JSON content") from exc

    # -- convenience wrappers -------------------------------------------------
    def legislation_lookup(self, legislation_type: str, year: int, number: int) -> Any:
        return self.post("/legislation/lookup", {
            "legislation_type": legislation_type, "year": year, "number": number})

    def section_lookup(self, legislation_id: str, limit: int = 50) -> Any:
        return self.post("/legislation/section/lookup", {
            "legislation_id": legislation_id, "limit": limit})

    def section_search(self, query: str, legislation_id: str | None = None, limit: int = 5) -> Any:
        body: dict[str, Any] = {"query": query, "limit": limit}
        if legislation_id:
            body["legislation_id"] = legislation_id
        return self.post("/legislation/section/search", body)

    def explanatory_note_search(self, query: str, legislation_id: str | None = None,
                                limit: int = 5) -> Any:
        body: dict[str, Any] = {"query": query, "limit": limit}
        if legislation_id:
            body["legislation_id"] = legislation_id
        return self.post("/explanatory_note/section/search", body)

    def explanatory_notes_lookup(self, legislation_id: str, limit: int = 1000) -> Any:
        return self.post("/explanatory_note/legislation/lookup", {
            "legislation_id": legislation_id, "limit": limit})


def utc_today() -> str:
    """ISO date (UTC) used to stamp cached responses."""
    return _dt.datetime.now(_dt.timezone.utc).date().isoformat()
