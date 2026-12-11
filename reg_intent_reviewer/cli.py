"""Command-line interface:  python -m reg_intent_reviewer <command>

Commands
  list                 show the worked examples
  review <id>|--all    review a rule (default backend: precomputed, no API key)
  verify               check quotes against cached sources, hashes, analyses
  backends             show which analysis backends could run here
  fetch-sources        (network) refresh cached sources and Lex responses
  lex-probe            (network) try i.AI's Lex API on the core example
  schema               print the JSON Schema for analyses
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__, config
from .analysis import AnalysisInvalid, check_analysis, load_schema
from .backends import BACKEND_NAMES, BackendError, backend_status, make_backend
from .examples import ExampleNotFound, count_quotations, example_ids, load_example, verify_example
from .render import FORMATS, render

EXT = {"md": "md", "text": "txt", "html": "html", "json": "json"}


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="reg_intent_reviewer", description=(
        "Check whether a rule's wording still matches its stated purpose, and propose a minimal "
        "amendment where the wording is wider than the purpose."))
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list the worked examples")

    r = sub.add_parser("review", help="review one example (or --all)")
    r.add_argument("example", nargs="?", help="example id (see 'list')")
    r.add_argument("--all", action="store_true", help="review every example")
    r.add_argument("--backend", choices=BACKEND_NAMES, default="precomputed",
                   help="analysis backend (default: precomputed - needs no API key)")
    r.add_argument("--model", help="model name for LLM backends (or set REG_REVIEW_MODEL)")
    r.add_argument("--format", choices=FORMATS, default="text", help="output format (default: text)")
    r.add_argument("--out", help="write to this file instead of stdout; a directory (existing, ending in /, or with --all) gets <example-id>.<ext>")
    r.add_argument("--color", choices=("auto", "always", "never"), default="auto")

    v = sub.add_parser("verify", help="verify quotes, source hashes and analyses (offline)")
    v.add_argument("--loose", action="store_true",
                   help="accept typography-insensitive matches (default: exact only)")

    sub.add_parser("backends", help="show which analysis backends are available")

    f = sub.add_parser("fetch-sources", help="(network) refresh cached sources")
    f.add_argument("--lex", action="store_true", help="also refresh Lex API responses")
    f.add_argument("--only", help="refresh just this source id")

    sub.add_parser("lex-probe", help="(network) try the Lex API on the core example")
    sub.add_parser("schema", help="print the analysis JSON Schema")
    return p


def _cmd_list(_: argparse.Namespace) -> int:
    for eid in example_ids():
        ex = load_example(eid)
        print(f"{eid:26s} {ex['title']}")
        print(f"{'':26s} {ex.get('domain', '')}")
    return 0


def _cmd_review(args: argparse.Namespace) -> int:
    if not args.all and not args.example:
        print("error: give an example id or --all (see 'list')", file=sys.stderr)
        return 2
    try:
        backend = make_backend(args.backend, model=args.model)
    except (BackendError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    ids = example_ids() if args.all else [args.example]
    color = args.color == "always" or (args.color == "auto" and sys.stdout.isatty() and not args.out)
    # --out is a directory when reviewing --all, when it names an existing
    # directory, or when it ends with a path separator ("out/"). Otherwise it is
    # a file path. Reports in a directory are named <example-id>.<ext>.
    out_dir = None
    if args.out and (args.all or args.out.endswith(("/", "\\")) or Path(args.out).is_dir()):
        out_dir = Path(args.out)
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
    for eid in ids:
        try:
            example = load_example(eid)
        except ExampleNotFound:
            print(f"error: unknown example {eid!r}. Available: {', '.join(example_ids())}", file=sys.stderr)
            return 2
        problems = verify_example(example)
        if problems:
            print(f"error: source verification failed for {eid}:", file=sys.stderr)
            for pr in problems:
                print(f"  - {pr}", file=sys.stderr)
            return 1
        try:
            analysis = backend.analyze(example)
        except AnalysisInvalid as exc:
            print(f"error: the {backend.name} backend returned an analysis that failed validation:", file=sys.stderr)
            for pr in exc.problems:
                print(f"  - {pr}", file=sys.stderr)
            return 1
        except BackendError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        text = render(example, analysis, args.format, color=color)
        if out_dir:
            target = out_dir / f"{eid}.{EXT[args.format]}"
            target.write_text(text, encoding="utf8")
            print(f"wrote {target}")
        elif args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(text, encoding="utf8")
            print(f"wrote {args.out}")
        else:
            sys.stdout.write(text)
            if len(ids) > 1:
                sys.stdout.write("\n\n")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    failures = 0
    for eid in example_ids():
        example = load_example(eid)
        problems = verify_example(example, strict=not args.loose)
        path = config.ANALYSES_DIR / f"{eid}.json"
        if path.exists():
            problems_a = check_analysis(json.loads(path.read_text(encoding="utf8")), example)
        else:
            problems_a = ["no precomputed analysis file"]
        n_quotes = count_quotations(example)
        status = "OK  " if not (problems or problems_a) else "FAIL"
        print(f"{status} {eid}: {n_quotes} quotations checked against cached sources; analysis "
              f"{'valid' if not problems_a else 'INVALID'}")
        for pr in problems:
            print(f"     source: {pr}")
        for pr in problems_a:
            print(f"     analysis: {pr}")
        failures += bool(problems or problems_a)
    return 1 if failures else 0


def _cmd_backends(_: argparse.Namespace) -> int:
    for name, status in backend_status().items():
        print(f"{name:12s} {status}")
    print("auto         picks the first available LLM backend, otherwise precomputed")
    return 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    from .fetch import refresh_direct, refresh_lex
    failures = refresh_direct(only=args.only)
    if args.lex:
        failures += refresh_lex()
    print("Done. Now run: python -m reg_intent_reviewer verify")
    return 1 if failures else 0


def _cmd_lex_probe(_: argparse.Namespace) -> int:
    from .lex import LexClient, LexError
    from .sources import locate, normalise
    example = load_example("storage-b6")
    client = LexClient()
    try:
        meta = client.legislation_lookup("uksi", 2020, 1401)
        print("Lex lookup uksi/2020/1401 ->", meta.get("title"))
        hits = client.section_search(
            "licensee must not own, develop, manage or operate an electricity storage facility")
    except LexError as exc:
        print(f"Lex not reachable: {exc}")
        return 2
    target = normalise(example["rule"]["text"])
    print(f"Lex semantic search returned {len(hits)} section(s):")
    found = False
    for h in hits[:5]:
        contains = target in normalise(h["text"])
        found = found or contains
        print(f"  - {h.get('title')!r} ({h.get('id')}) contains B6 1A text verbatim: {contains}")
    print("RESULT:", "Lex found and reproduced the B6 1A wording." if found else "Lex did not return the B6 1A wording.")
    return 0 if found else 1


def _cmd_schema(_: argparse.Namespace) -> int:
    print(json.dumps(load_schema(), indent=2))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    handler = {
        "list": _cmd_list, "review": _cmd_review, "verify": _cmd_verify, "backends": _cmd_backends,
        "fetch-sources": _cmd_fetch, "lex-probe": _cmd_lex_probe, "schema": _cmd_schema,
    }[args.command]
    return handler(args)
