# Intent-matching regulation reviewer

A small, working prototype for the UK government's Incubator for AI (i.AI).

**The pitch.** AI tools that review regulation mostly ask "what can we cut?". This prototype asks a
different question: *does each rule's wording still match its stated purpose?* For a given rule it

1. quotes the rule **verbatim**, with its citation;
2. extracts the **stated purpose**, each point backed by a verified quotation (source, location, page);
3. tests the wording against the purpose, case by case, to find what the wording **over-captures**
   (blocked, but the purpose does not need it) and **under-captures**;
4. proposes the **smallest amendment** that closes the gap, with safeguards and counter-arguments.

Status: prototype, three worked examples. Not legal advice, and none of the analyses has yet been
reviewed by a lawyer, Ofgem or NESO.

## The core example: grid boosters and licence condition B6

GB transmission owners are banned from owning storage (B6 para 1A, inserted by SI 2020/1401). The
reason given is to keep storage markets competitive. But a battery that **never trades**, is
**dispatched only by the system operator** for network security, and is **paid for through regulated
allowances** cannot distort those markets. The ban catches it anyway, and the one exception is too
narrow. The tool finds that mismatch and drafts a minimal fix (a regulator-approved paragraph 1B
with five conditions, plus a 1C review and phase-out copied from the distribution licence in the same SI).

Verdict: **material mismatch, confidence medium**. Medium because there is no GB cost-benefit evidence,
the German regulator found its pilot would take about 23 years to pay back, and foreclosure of
third-party solutions is a real risk. The report says so.

Excerpt (full output: `docs/sample-output/storage-b6.md`, `.txt`, `.html`):

```text
VERDICT: MATERIAL MISMATCH (confidence: medium). The prohibition fits its purpose for trading
  storage but is wider than the purpose for non-trading, independently dispatched network-security
  storage (S3), and ambiguous for the same asset on an existing site (S4). ...

  S3 - A 'grid booster' battery at a constraint boundary on a site that is not one where the
      licensee carries out its transmission business. It never trades; the system operator alone
      dispatches it, after a fault, so that existing lines can carry more power in normal operation.
      Caught by wording?: yes; Needed for purpose?: no; Assessment: OVER-CAPTURED

  1B. Paragraph 1A does not prevent the licensee from owning, developing, managing or operating an
      electricity storage facility where the Authority has directed that each of the following is met:
  (a) the facility is necessary for the efficient, reliable and secure operation of the licensee's
      transmission system, including the management of constraints on that system;
  (b) following an open, transparent and non-discriminatory tendering procedure approved in advance
      by the Authority, no other person has been awarded the right to ... or could provide equivalent
      services at a reasonable cost and in a timely manner;
  (c) the facility is not used, whether directly or through any other person, to buy or sell
      electricity in the electricity markets;
  (d) the facility is dispatched only by the person responsible for the operation of the national
      electricity transmission system, in accordance with published criteria ...; and
  (e) the costs of the facility are recovered only through allowances approved by the Authority ...
```

## The other examples

| Id | Rule | Result |
|---|---|---|
| `storage-b6` | Transmission licence condition B6 para 1A (energy) | material mismatch, amend |
| `late-night-refreshment` | Licensing Act 2003 Sch 2 para 1: hot food/drink 23:00-05:00 is a licensable activity | minor mismatch, low confidence: the sources give no evidence on which suppliers cause harm, so the tool says "evidence needed" rather than inventing a fix |
| `psychoactive-substances` | Psychoactive Substances Act 2016 s.2: very wide definition | **no material mismatch**: the width is the point, and over-capture is handled by explicit exemptions. The tool should be able to say "leave it alone", and does |

## Run it

Needs Python 3.10+ (developed on 3.13) and `pdftotext` only if you refresh sources.

```bash
cd /workspace/projects/reg-intent-reviewer
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # already done on this box
.venv/bin/python -m reg_intent_reviewer list
.venv/bin/python -m reg_intent_reviewer review storage-b6                 # terminal report
.venv/bin/python -m reg_intent_reviewer review storage-b6 --format md     # or html, json
.venv/bin/python -m reg_intent_reviewer review --all --format md --out out/
.venv/bin/python -m reg_intent_reviewer verify                            # re-check every quote offline
.venv/bin/python -m pytest -q
```

### No-key mode (default)
No network and no API key needed. The `precomputed` backend loads a pre-generated analysis from
`data/analyses/` (written by Cody, schema-checked, every quote machine-verified). Sources are cached in
`data/sources/`, so the demo works offline.

### LLM mode
Same pipeline, but the analysis comes from a model. Set one of:

| Backend | Environment variables |
|---|---|
| `openai` (any OpenAI-compatible endpoint) | `OPENAI_API_KEY`; optional `OPENAI_BASE_URL` (default https://api.openai.com/v1), `OPENAI_MODEL`, `OPENAI_JSON_MODE=0` to turn off JSON mode |
| `anthropic` | `ANTHROPIC_API_KEY`; optional `ANTHROPIC_BASE_URL`, `ANTHROPIC_MODEL` |
| `grok` (xAI Grok) | `XAI_API_KEY`; optional `XAI_BASE_URL` (default https://api.x.ai/v1), `XAI_MODEL`, `XAI_JSON_MODE=0` to turn off JSON mode. If `XAI_BASE_URL` is unset, `OPENAI_BASE_URL` is used as a generic override |
| any LLM backend | `REG_REVIEW_MODEL` overrides the model name; `--model` overrides that |

```bash
export OPENAI_API_KEY=...            # or ANTHROPIC_API_KEY, or XAI_API_KEY for Grok
.venv/bin/python -m reg_intent_reviewer review storage-b6 --backend openai --model <your-model>

export XAI_API_KEY=...               # Grok: key from https://console.x.ai
.venv/bin/python -m reg_intent_reviewer review storage-b6 --backend grok            # default model grok-4.7
.venv/bin/python -m reg_intent_reviewer review storage-b6 --backend grok --model grok-4.3 --format md
.venv/bin/python -m reg_intent_reviewer backends     # shows what is available
```

The OpenAI and Anthropic default model names (`gpt-4o`, `claude-sonnet-4-5`) are placeholders: pass a
model you have access to. The Grok default, `grok-4.7`, was checked against xAI's documentation on
11 Dec 2026 (docs.x.ai now redirects to docs.grok.com): its models page lists `grok-4.7` as the latest
flagship and recommends it "for everything else, including code", and xAI's own chat-completions
examples use it. Model names change, so override it with `--model`, `REG_REVIEW_MODEL` or `XAI_MODEL`.

Grok details, from xAI's docs and OpenAPI spec (checked 11 Dec 2026): base URL `https://api.x.ai/v1`,
Bearer auth with `XAI_API_KEY`, and the OpenAI-compatible `POST /v1/chat/completions`, whose
`response_format` accepts `{"type": "json_object"}` (this is what the backend sends). xAI now calls
Chat Completions "legacy" and recommends its Responses API; Chat Completions is still documented, but
if xAI retires it the Grok backend would need moving to `/v1/responses`.

`--backend auto` picks the first LLM backend whose key is set, in the order OpenAI, Anthropic, Grok,
and otherwise falls back to precomputed. Grok is last so adding it did not change earlier behaviour.

You can also reach Grok through the generic OpenAI backend: set `OPENAI_API_KEY` to your xAI key and
`OPENAI_BASE_URL=https://api.x.ai/v1`, then run `--backend openai --model grok-4.7`.

**No API key was present in the environment, so every LLM path, Grok included, has only been tested
against mocked HTTP responses**, not against a real model. Expect to tune the prompt
(`backends/prompt.py`) the first time.

How the LLM is kept honest: the model is handed the rule plus a numbered list of already-verified
evidence items (P1, P2... purpose; K comparators; C context; X counterpoints). It must cite
**evidence IDs, never write quotes**. Unknown IDs, schema violations and inconsistent verdicts
(e.g. "amend" with no draft) are rejected. All output is stamped `UNREVIEWED_AI_OUTPUT` and the report
says so at the top.

## Architecture

```text
data/sources/  cached originals + MANIFEST.json (url, retrieved date, sha256)
data/examples/ the rule text + a library of verified evidence items per example
      |   every quote must appear verbatim in a cached source (sources.py, examples.py verify)
      v
backends/      precomputed | openai | anthropic | grok  ->  analysis JSON
      |   validated against schema/analysis.schema.json + consistency checks (analysis.py)
      v
report.py -> render.py   blocks -> Markdown / terminal text / HTML / JSON
cli.py         list, review, verify, backends, fetch-sources, lex-probe, schema
```

The integrity mechanism is the point: **no quotation in any report is typed by an AI**. Quotes live in
the example files and are checked against hashed source files (`verify`, and in the tests; tests also
prove that a fabricated quote or a tampered source is caught). The analysis only refers to them by ID.
JSON schema: `python -m reg_intent_reviewer schema`.

## Sources (all retrieved 2026-12-10, cached in `data/sources/`)

24 sources, listed with URL, retrieval method and sha256 in `data/sources/MANIFEST.json`. Main ones:
- SI 2020/1401 (legislation.gov.uk XML) and its Explanatory Memorandum (para 7.8 is the purpose statement)
- Directive (EU) 2019/944 recital 62 and Article 54 (the origin of the rule)
- Ofgem keeling schedule Dec 2020, and Ofgem's Oct 2026 and Jul 2026 licence modification documents (B6 wording)
- Ofgem draft Prohibition on Generating Guidance (Feb 2021)
- NESO: 2026 Thermal Constraints Update, Annual Balancing Cost Report data workbook, "Balancing Act" blog parts 2-3
- TransnetBW Kupferzell project pages; Bundesnetzagentur approval of 5 Sep 2023 (German; translations in reports are labelled "unofficial translation")
- Licensing Act 2003 (Sch 2, s.4) and Explanatory Notes; Psychoactive Substances Act 2016 and Explanatory Notes

### Figures supplied in the brief, as checked

| Figure | Result |
|---|---|
| Constraint costs ~£1.9bn in 2025-26 | **Corrected**: NESO workbook gives £1,958m (£1.96bn; NESO rounds to £2.0bn). This is thermal constraints, not all balancing costs |
| NESO forecast £3.9bn for 2027 | **Verified** as NESO's short-term forecast of *thermal* constraint costs (sensitive to gas prices) |
| Kupferzell 250 MW | **Verified** (BNetzA approval: 250 MW / 250 MWh). But it is *under construction*, not shown as operating |
| Ofgem PDF is B6 guidance | **Not so**: it is draft guidance on *distribution* conditions 31D/43B. Used only as "analogous" evidence and labelled so |

### i.AI Lex and legislation.gov.uk: what actually worked
- Lex's public REST API (https://lex.lab.i.ai.gov.uk) worked with **no API key**. `lex-probe` looked up SI 2020/1401 and a plain-English semantic search for the rule returned B6 para 1A (reg 3 of the SI) verbatim in the top results. Responses are cached under `data/sources/lex/` and used as a cross-check.
- Lex also returned the Explanatory Notes used for the two other examples. Caveat: the `limit` parameter on search was ignored (always 10 results), so filter client-side.
- legislation.gov.uk's CLML XML (`/data.xml`) worked directly and is the primary source of rule text. Lex is a cross-check, not the only source.
- EUR-Lex scripted download returned HTTP 202 (bot challenge); the recitals were captured via a web reader, and Article 54 comes from legislation.gov.uk's EU archive.
- Live Lex test: `RUN_NETWORK=1 .venv/bin/python -m pytest` (passed on 2026-12-10).

## Tests
`.venv/bin/python -m pytest -q` gives 105 passed, 1 skipped offline (the skipped one is the live Lex test); 106 passed with `RUN_NETWORK=1`. They cover quote verification (including fabricated and tampered cases), schema and consistency checks, all three examples through every output format and the CLI, the backends against mocked HTTP, and the Lex client.

## Limitations (please read before showing this to anyone)
- **Not legal advice; analyses are AI-drafted and unreviewed.** The draft amendment is illustrative, not parliamentary-counsel drafting.
- Only three examples, and the analyses are hand-built by an assistant, not produced at scale by a model. The LLM path is untested against a real model.
- The tool checks that quotes are *genuine*, not that the *reasoning* is right. That still needs a human expert.
- Germany is an imperfect precedent: TransnetBW owns and operates its grid, whereas in GB owners (TOs) and the system operator (NESO) are separate.
- The cached SI text lacks "or energy management", which appears in Ofgem's published licence text. The reason is not established (flagged as an open question; check Ofgem's Electronic Public Register).
- No GB cost-benefit evidence for grid boosters is included, and none was found.
- Late-night refreshment: no evidence on actual harms, so no amendment is proposed.
- A Wills Act example was considered and dropped: no official source for the purpose of "presence".

## What still needs Jim
- An LLM API key (OpenAI-compatible or Anthropic) to try live mode.
- A GitHub account/repo if he wants to publish. Nothing has been pushed anywhere.
- His read of the storage analysis, ideally checked by someone who knows transmission licensing, before it is shown to i.AI as more than a prototype.

## Licence

The code is released under the [MIT Licence](LICENSE). Cached source documents in `data/sources/` stay under their publishers' own terms (UK legislation and many public-sector documents are under the Open Government Licence v3.0).
