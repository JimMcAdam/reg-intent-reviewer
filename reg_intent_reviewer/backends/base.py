"""Backend interface.

A backend turns an *example* (rule text + verified evidence) into an *analysis*
(JSON matching schema/analysis.schema.json).  Everything else - rendering, the
CLI, the tests - is backend-agnostic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..examples import Example


class BackendError(RuntimeError):
    """The backend ran but failed (HTTP error, unparsable output, ...)."""


class BackendUnavailable(BackendError):
    """The backend cannot run here (for example, its API key is not set)."""


class AnalysisBackend(ABC):
    """Produces an analysis dict for an example."""

    #: Short name used on the CLI and recorded in the analysis metadata.
    name: str = "base"

    @abstractmethod
    def analyze(self, example: Example) -> dict[str, Any]:
        """Return a validated analysis for the example."""
