"""Filesystem locations used by the package."""

from pathlib import Path

#: Project root (the folder that contains README.md and data/).
ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
EXAMPLES_DIR = DATA_DIR / "examples"
ANALYSES_DIR = DATA_DIR / "analyses"
SOURCES_DIR = DATA_DIR / "sources"
MANIFEST_PATH = SOURCES_DIR / "MANIFEST.json"
LEX_REQUESTS_PATH = DATA_DIR / "lex_requests.json"
SCHEMA_PATH = Path(__file__).resolve().parent / "schema" / "analysis.schema.json"
