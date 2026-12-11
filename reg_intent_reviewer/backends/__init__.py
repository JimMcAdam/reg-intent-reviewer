"""Analysis backends and the factory that chooses between them."""

from __future__ import annotations

import os
from typing import Mapping

from .base import AnalysisBackend, BackendError, BackendUnavailable
from .llm import AnthropicBackend, GrokBackend, OpenAIBackend
from .precomputed import PrecomputedBackend

BACKEND_NAMES = ("precomputed", "openai", "anthropic", "grok", "auto")

__all__ = ["AnalysisBackend", "BackendError", "BackendUnavailable", "PrecomputedBackend",
           "OpenAIBackend", "AnthropicBackend", "GrokBackend", "make_backend", "backend_status", "BACKEND_NAMES"]


def backend_status(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Which backends could run right now?  (Looks only at the *presence* of env vars.)"""
    env = os.environ if env is None else env
    return {
        "precomputed": "available (no key needed; default)",
        "openai": "available (OPENAI_API_KEY set)" if env.get("OPENAI_API_KEY", "").strip()
                  else "not available: OPENAI_API_KEY is not set",
        "anthropic": "available (ANTHROPIC_API_KEY set)" if env.get("ANTHROPIC_API_KEY", "").strip()
                     else "not available: ANTHROPIC_API_KEY is not set",
        "grok": "available (XAI_API_KEY set)" if env.get("XAI_API_KEY", "").strip()
                else "not available: XAI_API_KEY is not set",
    }


def make_backend(name: str = "precomputed", model: str | None = None,
                 env: Mapping[str, str] | None = None) -> AnalysisBackend:
    """Create a backend by name.

    'auto' picks the first LLM backend whose key is set, in the order OpenAI, Anthropic,
    Grok (xAI), and otherwise falls back to 'precomputed'. Grok is last so that adding it
    does not change which backend 'auto' chose before.
    """
    env = os.environ if env is None else env
    if name == "auto":
        if env.get("OPENAI_API_KEY", "").strip():
            name = "openai"
        elif env.get("ANTHROPIC_API_KEY", "").strip():
            name = "anthropic"
        elif env.get("XAI_API_KEY", "").strip():
            name = "grok"
        else:
            name = "precomputed"
    if name == "precomputed":
        return PrecomputedBackend()
    if name == "openai":
        return OpenAIBackend(model=model, env=env)
    if name == "anthropic":
        return AnthropicBackend(model=model, env=env)
    if name == "grok":
        return GrokBackend(model=model, env=env)
    raise ValueError(f"unknown backend {name!r}; choose from {', '.join(BACKEND_NAMES)}")
