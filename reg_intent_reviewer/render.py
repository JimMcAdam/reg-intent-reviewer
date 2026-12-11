"""Render report blocks (see report.py) as Markdown, terminal text or static HTML."""

from __future__ import annotations

import html
import shutil
import textwrap
from typing import Any

from .examples import Example
from .report import Block, build_report

FORMATS = ("md", "text", "html", "json")


# ---------------------------------------------------------------- Markdown ----
def _md_cell(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def to_markdown(blocks: list[Block]) -> str:
    out: list[str] = []
    for b in blocks:
        kind = b[0]
        if kind == "title":
            out.append(f"# {b[1]}")
        elif kind == "h2":
            out.append(f"## {b[1]}")
        elif kind == "h3":
            out.append(f"### {b[1]}")
        elif kind == "p":
            out.append(b[1])
        elif kind == "note":
            out.append(f"*{b[1]}*")
        elif kind == "warn":
            out.append(f"> **{b[1]}**")
        elif kind == "quote":
            quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in b[1].splitlines())
            attribution = f">\n> - {b[2]}"
            extras = "".join(f"\n> - {e}" for e in b[3])
            out.append(quoted + "\n" + attribution + extras)
        elif kind == "code":
            out.append("~~~text\n" + b[1] + "\n~~~")
        elif kind == "bullets":
            out.append("\n".join(f"- {item}" for item in b[1]))
        elif kind == "table":
            header, rows = b[1], b[2]
            lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
            lines += ["| " + " | ".join(_md_cell(c) for c in row) + " |" for row in rows]
            out.append("\n".join(lines))
        elif kind == "verdict":
            out.append(f"> **Verdict: {b[2]}**")
        else:  # pragma: no cover - defensive
            raise ValueError(f"unknown block kind {kind!r}")
    return "\n\n".join(out) + "\n"


# ------------------------------------------------------------ terminal text ----
class _Style:
    def __init__(self, color: bool) -> None:
        self.color = color

    def wrap(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.color else text

    bold = lambda self, t: self.wrap("1", t)       # noqa: E731
    dim = lambda self, t: self.wrap("2", t)        # noqa: E731
    red = lambda self, t: self.wrap("1;31", t)     # noqa: E731
    green = lambda self, t: self.wrap("1;32", t)   # noqa: E731
    yellow = lambda self, t: self.wrap("1;33", t)  # noqa: E731
    cyan = lambda self, t: self.wrap("1;36", t)    # noqa: E731


def to_text(blocks: list[Block], width: int | None = None, color: bool = False) -> str:
    """Plain-text report for a terminal (ANSI styling only if color=True)."""
    width = width or min(shutil.get_terminal_size((100, 20)).columns, 110)
    st = _Style(color)
    out: list[str] = []

    def para(text: str, indent: str = "", subsequent: str | None = None) -> list[str]:
        sub = indent if subsequent is None else subsequent
        lines: list[str] = []
        for chunk in str(text).splitlines() or [""]:
            lines += textwrap.wrap(chunk, width=width, initial_indent=indent, subsequent_indent=sub,
                                   break_long_words=False, break_on_hyphens=False) or [indent]
        return lines

    for b in blocks:
        kind = b[0]
        if kind == "title":
            title_lines = textwrap.wrap(b[1], width=width) or [b[1]]
            rule_line = st.bold("=" * min(width, max(len(line) for line in title_lines)))
            out += ["", rule_line] + [st.bold(line) for line in title_lines] + [rule_line, ""]
        elif kind == "h2":
            out += ["", st.cyan(b[1].upper()), st.cyan("-" * min(width, len(b[1])))]
        elif kind == "h3":
            out += ["", st.bold(b[1] + ":")]
        elif kind == "p":
            out += para(b[1]) + [""]
        elif kind == "note":
            out += [st.dim(line) for line in para(b[1])] + [""]
        elif kind == "warn":
            out += [st.yellow(line) for line in para("!! " + b[1], subsequent="   ")] + [""]
        elif kind == "quote":
            lines = []
            for src_line in b[1].splitlines():
                lines += para(src_line, indent="  | ")
            out += lines
            out += [st.dim(line) for line in para(b[2], indent="    - ", subsequent="      ")]
            for extra in b[3]:
                out += [st.dim(line) for line in para(extra, indent="    - ", subsequent="      ")]
            out.append("")
        elif kind == "code":
            out += ["  " + st.dim("-" * (width - 4))]
            for src_line in b[1].splitlines():
                out += para(src_line, indent="  ", subsequent="      ")
            out += ["  " + st.dim("-" * (width - 4)), ""]
        elif kind == "bullets":
            for item in b[1]:
                out += para(item, indent="  * ", subsequent="    ")
            out.append("")
        elif kind == "table":
            header, rows = b[1], b[2]
            for row in rows:
                head = f"{row[0]}"
                out += para(head + " - " + str(row[1]), indent="  ", subsequent="      ")
                rest = "; ".join(f"{h}: {c}" for h, c in zip(header[2:], row[2:]))
                if len(header) > 2:
                    out += [st.dim(line) for line in para(rest, indent="      ")]
                elif len(row) == 2:
                    pass
            out.append("")
        elif kind == "verdict":
            paint = {"none": st.green, "minor": st.yellow, "material": st.red}[b[1]]
            out += [paint(line) for line in para("VERDICT: " + b[2], subsequent="  ")] + [""]
    return "\n".join(out).rstrip() + "\n"


# -------------------------------------------------------------------- HTML ----
_CSS = """
body{font:16px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#1d1d1b}
h1{font-size:1.7rem;border-bottom:4px solid #c50878;padding-bottom:.3rem}
h2{margin-top:2rem;border-bottom:1px solid #b1b4b6;padding-bottom:.2rem}
blockquote{margin:1rem 0;padding:.6rem 1rem;background:#f3f2f1;border-left:5px solid #505a5f}
blockquote .src{display:block;font-size:.85rem;color:#505a5f;margin-top:.4rem}
.warn{background:#fff7bf;border:1px solid #ffdd00;padding:.7rem 1rem;font-weight:600}
.verdict{padding:.8rem 1rem;font-weight:700;border-left:8px solid}
.verdict.none{background:#e6f4ec;border-color:#00703c}.verdict.minor{background:#fff7bf;border-color:#ffdd00}
.verdict.material{background:#fde8e4;border-color:#d4351c}
pre{background:#0b0c0c;color:#f3f2f1;padding:1rem;overflow:auto;white-space:pre-wrap}
table{border-collapse:collapse;width:100%;font-size:.9rem}th,td{border:1px solid #b1b4b6;padding:.35rem .5rem;vertical-align:top;text-align:left}
th{background:#f3f2f1}.note{color:#505a5f;font-style:italic}
"""


def to_html(blocks: list[Block]) -> str:
    e = html.escape
    out: list[str] = []
    title = ""
    for b in blocks:
        kind = b[0]
        if kind == "title":
            title = b[1]
            out.append(f"<h1>{e(b[1])}</h1>")
        elif kind == "h2":
            out.append(f"<h2>{e(b[1])}</h2>")
        elif kind == "h3":
            out.append(f"<h3>{e(b[1])}</h3>")
        elif kind == "p":
            out.append(f"<p>{e(b[1])}</p>")
        elif kind == "note":
            out.append(f"<p class='note'>{e(b[1])}</p>")
        elif kind == "warn":
            out.append(f"<p class='warn'>{e(b[1])}</p>")
        elif kind == "quote":
            body = "".join(f"<p>{e(line)}</p>" for line in b[1].splitlines() if line.strip())
            extras = "".join(f"<span class='src'>{e(x)}</span>" for x in [b[2], *b[3]])
            out.append(f"<blockquote>{body}{extras}</blockquote>")
        elif kind == "code":
            out.append(f"<pre>{e(b[1])}</pre>")
        elif kind == "bullets":
            out.append("<ul>" + "".join(f"<li>{e(i)}</li>" for i in b[1]) + "</ul>")
        elif kind == "table":
            head = "".join(f"<th>{e(h)}</th>" for h in b[1])
            rows = "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in b[2])
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>")
        elif kind == "verdict":
            out.append(f"<p class='verdict {e(b[1])}'>Verdict: {e(b[2])}</p>")
    return ("<!DOCTYPE html>\n<html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{e(title)}</title>"
            f"<style>{_CSS}</style></head><body>\n" + "\n".join(out) + "\n</body></html>\n")


# ----------------------------------------------------------------- front door --
def render(example: Example, analysis: dict[str, Any], fmt: str = "md", color: bool = False,
           width: int | None = None) -> str:
    """Render one reviewed example in the chosen format (md, text, html or json)."""
    if fmt == "json":
        import json
        return json.dumps({"example": example, "analysis": analysis}, indent=2, ensure_ascii=False) + "\n"
    blocks = build_report(example, analysis)
    if fmt == "md":
        return to_markdown(blocks)
    if fmt == "text":
        return to_text(blocks, width=width, color=color)
    if fmt == "html":
        return to_html(blocks)
    raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
