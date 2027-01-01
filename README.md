# RebillGraph

**See what your coding agent keeps paying to reread.**

RebillGraph is a free, local first profiler for coding agent
transcripts. Point it at a Claude Code, Codex, Cursor or generic
JSONL transcript you already have, and it maps which exact
segments kept coming back turn after turn: repeated tool output,
system prefix repetition, near duplicates, compaction markers and
prompt cache evidence. Nothing is uploaded. No account, no
network calls, no telemetry.

![Status alpha](https://img.shields.io/badge/status-alpha-orange)
![Licence MIT](https://img.shields.io/badge/licence-MIT-green)
![Python 3.10 plus](https://img.shields.io/badge/python-3.10%2B-blue)
![Local only](https://img.shields.io/badge/privacy-local%20only-purple)

Status: alpha, version 0.9.0, MIT licence, Python 3.10 or newer.
Token counts are estimates unless your transcript carries reported
usage. Repeated context is evidence to inspect, not automatic
proof of waste, and there is no savings guarantee.

## Try it in 30 seconds

Clone and run the bundled synthetic example. No install needed,
nothing uploaded:

```bash
git clone https://github.com/chinnac52/Rebill-Graph.git
cd Rebill-Graph
PYTHONPATH=src python3 -m rebillgraph profile examples/synthetic-transcript.jsonl
```

Excerpt of the real output from that synthetic example, run on
30 Dec 2026. These are made up example numbers, not user data:

```text
Turns: 10  Skipped lines: 0  Unique segments: 8
Total estimated tokens: 254 (estimate: ceil(chars / 4) per segment, unless reported usage is present below)
  tool_output: 3 segments, 78 estimated tokens, 30.7% of estimated total
Rebilled repeated context: 2 repeated segments, 64 estimated tokens, 25.2% of estimated total
Top repeated segments:
  [0a9acc5b2a0af812] tool_output, 2 occurrences, first turn 3, 30 rebilled estimated tokens
    Test output: parser_test failed at line 42. Expected token IDENT, received token NUMBER. Stack trace saved to build log.
```

That last block is the point. The profiler names the segment,
the turn it first appeared in, and what the repeats cost in
estimated tokens. You decide whether it mattered.

Ready to profile your own transcript? Install from GitHub, the
only distribution channel. There is no PyPI package, by design:

```bash
python3 -m pip install "git+https://github.com/chinnac52/Rebill-Graph.git"
rebill profile path/to/your-transcript.jsonl
rebill doctor path/to/your-transcript.jsonl
```

Doctor checks how much you should trust the profile before you
act on it. Profiling several sessions together is covered in the
quickstart below. Full install options, including pipx and pinning
the alpha tag, are in the install section below.

## Who it is for

* You use Claude Code, Codex, Cursor or another coding agent and your quota or bill feels higher than the visible work explains.
* You maintain agent instructions, skills or MCP tools and want evidence about what they cost per turn.
* You want a local CI budget check on a synthetic or consented transcript fixture.

Not for you if you want a hosted dashboard, exact provider billing, or automatic prompt rewriting. RebillGraph shows evidence. You decide the change, then compare before and after.

## Why RebillGraph

Coding agents resend system instructions, repository rules, file content, test logs and summaries across turns. That repeated context can consume quota, latency and money, yet most users only see a total. RebillGraph answers practical questions from a transcript you already have:

* Which exact segments returned, in which turns, and how many estimated tokens were rebilled?
* How much context came from system prefix, user, assistant, tool output and compaction?
* Which tool outputs are near duplicates with small edits?
* Where did compaction happen, and what repeated after it?
* Under clear scenario assumptions, what could tool output digesting or prefix caching change?
* If you supply your own dated price, what is the estimated cost of total and rebilled tokens?

No account. No network calls. No telemetry. No prompt upload. See the [honest comparison](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/comparison.md) for where usage dashboards, live monitors and archives are stronger.

## Feedback wanted

This alpha needs real world transcript shapes, not real transcripts. If a format breaks or a category misleads, open an issue with a minimal synthetic sample: [github.com/chinnac52/Rebill-Graph/issues](https://github.com/chinnac52/Rebill-Graph/issues). Never post real transcripts, secrets or private code. Honest issue reports help most. If the tool helped you see your own sessions more clearly, a star helps other developers find it.

## What it does

* Profiles generic JSONL plus Claude Code, Codex and Cursor style
  transcripts, with OpenAI and Anthropic messages array JSON and a
  limited plain text fallback.
* Finds exact repeated segments by hash and near duplicate groups
  by a transparent similarity threshold you can inspect.
* Splits estimated tokens by category: system prefix, user,
  assistant, tool output and compaction, with compaction markers
  and reread signals.
* Keeps estimates and reported usage in separate buckets, with
  billing buckets for cache read and cache write where reported,
  and a confidence level with reasons.
* Compares two transcripts with a verdict of improved, worse,
  mixed or inconclusive, so one change at a time can be checked.
* Profiles two or more sessions together, with a per session
  breakdown, combined totals and exact segments repeated across
  sessions, split so nothing is double counted. Human, JSON and
  shareable Markdown output, and no transcript archive is created.
* Runs a CI budget check with SARIF and GitHub Actions annotation
  output, plus a pre-commit hook and composite action.
* Exports human, JSON, Markdown, flame tree and accessible local
  HTML reports with no scripts or external assets. The HTML report
  works offline, prints as a plain summary, and carries a redaction
  checklist to work through before sharing it.
* Stays local: redacted previews, a redact command, hashed only
  suppression config, and a doctor diagnostic before you act.

Full feature detail, method and limits: [documentation index](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/README.md),
[comparison](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/comparison.md),
[token accounting](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/token-accounting.md),
[benchmarks](https://github.com/chinnac52/Rebill-Graph/blob/main/BENCHMARKS.md).

## How it works

![RebillGraph architecture diagram: transcript file through adapters, segment graph and analysis to local reports, with no network](https://raw.githubusercontent.com/chinnac52/Rebill-Graph/main/docs/assets/architecture.svg)

![Bar chart of rebilled tokens in a 20,000 turn synthetic transcript, with duplicate instruction, skill and MCP signals](https://raw.githubusercontent.com/chinnac52/Rebill-Graph/main/docs/assets/large-context-proof.svg)


```mermaid
flowchart LR
  A[Transcript JSONL] --> B[Adapter normalisation]
  B --> C[Streaming dedupe]
  C --> D[Paragraph segmentation]
  D --> E[Hash and category totals]
  E --> F[Exact repeats]
  E --> G[Near duplicate groups]
  F --> H[Human, JSON or flame report]
  G --> H
  H --> I[Counterfactual estimate]
```

Method details are in [docs/method.md](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/method.md). Input shapes are in [docs/input-format.md](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/input-format.md).

## Install RebillGraph from GitHub

Install from GitHub, the only distribution channel:

```bash
python3 -m pip install "git+https://github.com/chinnac52/Rebill-Graph.git"
```

That provides both `rebill` and `rebillgraph` commands. Prefer an isolated tool install with pipx:

```bash
pipx install "git+https://github.com/chinnac52/Rebill-Graph.git"
```

Pin the alpha tag for reproducibility:

```bash
python3 -m pip install "git+https://github.com/chinnac52/Rebill-Graph.git@v0.9.0-alpha"
```

Or install from a local checkout:

```bash
git clone https://github.com/chinnac52/Rebill-Graph.git
cd Rebill-Graph
python3 -m pip install .
```

Without installing:

```bash
PYTHONPATH=src python3 -m rebillgraph help
```

There is no PyPI package, by design. If `pip install rebillgraph` ever resolves, it is not this project. Upgrade by rerunning the GitHub install command. Uninstall with `python3 -m pip uninstall rebillgraph` or `pipx uninstall rebillgraph`.

## Quickstart

```bash
rebill profile examples/synthetic-transcript.jsonl
rebill doctor examples/synthetic-transcript.jsonl
rebill compare examples/synthetic-transcript.jsonl examples/synthetic-transcript-after.jsonl
rebill sessions examples/synthetic-transcript.jsonl examples/synthetic-transcript-after.jsonl
rebill check examples/synthetic-transcript.jsonl max-rebilled-share=0.30
rebill export examples/synthetic-transcript.jsonl report.html
rebill help
```

Every other command is in the table below. The price and pricing pack
examples use zero as a safe placeholder. Replace model, price, currency,
source and date with your own verified values before using cost output.

## Example output

Excerpt of an actual run on 30 Dec 2026 against the synthetic
example. Lines are shown exactly as printed, with some lines
omitted for length:

```text
RebillGraph alpha profile: synthetic-transcript.jsonl
Turns: 10  Skipped lines: 0  Unique segments: 8
Total estimated tokens: 254 (estimate: ceil(chars / 4) per segment, unless reported usage is present below)
Reported usage from transcript (1 turns): input_tokens=1200, output_tokens=80, total_tokens=1280

By category:
  system_prefix: 2 segments, 68 estimated tokens, 26.8% of estimated total
  user: 2 segments, 41 estimated tokens, 16.1% of estimated total
  assistant: 2 segments, 43 estimated tokens, 16.9% of estimated total
  tool_output: 3 segments, 78 estimated tokens, 30.7% of estimated total
  compaction: 1 segments, 24 estimated tokens, 9.4% of estimated total
Compaction markers at turns: 7

Rebilled repeated context: 2 repeated segments, 64 estimated tokens, 25.2% of estimated total
Top repeated segments:
  [adf3da4a89caa638] system_prefix, 2 occurrences, first turn 1, 34 rebilled estimated tokens
    You are a coding agent. Follow the repository instructions, run tests before claiming success, and keep changes small and reviewable.
  [0a9acc5b2a0af812] tool_output, 2 occurrences, first turn 3, 30 rebilled estimated tokens
    Test output: parser_test failed at line 42. Expected token IDENT, received token NUMBER. Stack trace saved to build log.

Counterfactual estimate, not a savings guarantee:
  Tool output digest keeping 20% of repeated tool tokens could avoid about 24 estimated tokens
  Prefix caching at 90% discount could discount about 31 repeated prefix estimated tokens

Recommendations, evidence based:
  [high] Digest repeated tool output: Keep a short digest of repeated logs and test output in context, and fetch full output only when needed. Compare before and after with rebill compare.
    Evidence: tool_output_rebilled_share=0.1181, threshold 0.05. Caution: Scenario arithmetic only. Keep error lines and identifiers needed for the task.
```

## Commands

| Command | Purpose |
| --- | --- |
| `rebill profile FILE` | Human readable profile |
| `rebill profile FILE json` | Machine readable JSON for scripts and CI |
| `rebill profile FILE flame` | Text flame tree by category and repeated segment |
| `rebill profile FILE markdown` | Shareable Markdown summary with aggregate counts only, no transcript content or source path |
| `rebill export FILE report.html` | Accessible local HTML report, no scripts or external assets |
| `rebill check FILE max-rebilled-share=0.30 format=sarif` | SARIF budget result for code scanning |
| `rebill check FILE max-rebilled-share=0.30 format=annotations` | GitHub Actions annotations |
| `rebill check FILE max-rebilled-share=0.30 format=markdown` | Budget verdict plus aggregate Markdown summary for a CI job summary, no transcript content or source path |
| `rebill profile FILE json PRICE.json` | JSON profile with user supplied dated pricing |
| `rebill profile FILE json pricing-pack=PACK.json pricing-model=MODEL` | JSON profile with a dated pricing pack rate for one model |
| `rebill profile FILE json pricing-pack=PACK.json pricing-model=MODEL price-override=OVERRIDE.json` | Dated pricing pack with a field by field override carrying its own source and date |
| `rebill pricing-pack PACK.json` | Inspect a dated pricing pack: rates, source, date, age and stale warnings |
| `rebill schema pricing-pack` | Print the dated pricing pack JSON schema |
| `rebill check FILE max-rebilled-share=0.30` | CI budget check, exit 1 when exceeded |
| `rebill compare BEFORE AFTER` | Delta total, rebilled, categories and compaction between two transcripts |
| `rebill compare BEFORE AFTER json` | Machine readable compare output |
| `rebill sessions FILE1 FILE2 [FILE3 ...]` | Multi session profile: per session breakdown, combined totals, exact segments repeated across sessions. Alias: `rebill multi-session` |
| `rebill sessions FILE1 FILE2 format=json` | Machine readable multi session output |
| `rebill sessions FILE1 FILE2 format=markdown` | Shareable Markdown multi session summary, aggregate counts only, no transcript content or source path |
| `rebill profile FILE human tokens=300` | Profile with user supplied token count kept separate |
| `rebill profile FILE human harness=codex` | Harness pack for claude-code, codex, cursor or generic |
| `rebill profile FILE human suppress=suppression.json` | Acknowledge intentional repeats by segment hash |
| `rebill suppress-hash < segment.txt` | Print a suppression config with the segment hash only |
| `rebill doctor FILE` | Diagnose usage coverage, cache counters, confidence, redaction and schema validity |
| `rebill discover DIR` | List transcript candidates in a directory you name, metadata only, content not read |
| `rebill schema profile` | Print the versioned profile JSON schema. Compare, doctor and sessions schemas are also available |
| `rebill redact FILE` | Print text with common secret patterns redacted |
| `rebill version` | Print version |
| `rebill help` | Print help |

## RebillGraph documentation

Start with the [documentation index](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/README.md), then use the task guides for [Claude Code token usage](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/claude-code-token-usage.md), [Codex token usage](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/codex-token-usage.md) and [Cursor context usage](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/cursor-context-usage.md).

* [Attribution analysis](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/analysis.md)
* [Adapter SDK and discovery](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/adapter-sdk.md)
* [Token accounting](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/token-accounting.md)
* [Comparison with other approaches](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/comparison.md)
* [Benchmarks](https://github.com/chinnac52/Rebill-Graph/blob/main/BENCHMARKS.md)

## Token and cost method

Estimated tokens use ceil(chars / 4) per segment. This is transparent and reproducible, but it is not a provider tokenizer. Reported usage fields stay separate and are never allocated across segments by guesswork. Each report carries a heuristic confidence level, high, medium or low, with reasons based on text shape. It is not measured tokenizer accuracy. You can pass user supplied counts with tokens, rebilled-tokens, input-tokens, output-tokens, token-source and tokenizer options. They stay separate and the delta against the estimate is shown.

Compare output is estimated token deltas between two transcripts, plus a verdict of improved, worse, mixed or inconclusive with reasons. Different tasks are not a controlled experiment. For a fair check, rerun the same task with one change, compare, and judge task quality yourself. The tool never judges answer quality.

Suppression config is local and hashed only: `suppressed_hashes` holds 16 hex character segment hashes and `suppressed_recommendations` holds recommendation ids. Raw segment text is rejected, so a secret cannot be stored by accident. Suppressed repeats are excluded from rebilled totals and listed in the report. Total tokens do not change.

Reported usage is normalised into billing buckets: uncached input, cache read, cache write, total input, output and reasoning tokens. Provider semantics differ. Anthropic style split fields exclude cache from input_tokens, while OpenAI and Gemini style cached counts are subsets of input. Null means not reported, not zero. See [docs/token-accounting.md](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/token-accounting.md).

Cost output only appears when you supply pricing yourself: either a price
config with `price_per_million_tokens`, `currency`, `source` and `date`,
or a dated pricing pack file you name with `pricing-pack=PACK.json` and
`pricing-model=MODEL`. A pack holds one rate set per model in plain JSON
you can inspect and edit. Every pack rate must carry its own price,
currency, source and date: a rate with no source or no date is rejected.
Rates older than 90 days by default carry a stale warning with the rate
date and age, and are never presented as current prices. Use
`pricing-as-of=YYYY-MM-DD` and `pricing-stale-after-days=N` to change the
staleness check, `rebill pricing-pack PACK.json` to inspect a pack before
use, and `price-override=OVERRIDE.json` to override pack rates field by
field. An override must carry its own source and date, and rates it does
not touch keep the pack source and date in the output provenance.
Optional cache read, cache write and output tier rates are required
before a reported usage cost total is calculated. Estimated cost stays
separate from reported usage cost and is not a bill. RebillGraph does not
maintain a provider pricing database, fetches no price, and makes no
money savings claim. The shipped example pack holds zero placeholder
rates for synthetic models only.

## Privacy and security

Transcripts can contain private code, secrets and personal data. RebillGraph reads only the file you name, writes to standard output, makes no network calls and sends no telemetry. Previews are redacted and truncated. Redaction is a safety net, not a guarantee. Review exports before sharing. See [PRIVACY.md](https://github.com/chinnac52/Rebill-Graph/blob/main/PRIVACY.md), [SECURITY.md](https://github.com/chinnac52/Rebill-Graph/blob/main/SECURITY.md) and [THREAT_MODEL.md](https://github.com/chinnac52/Rebill-Graph/blob/main/THREAT_MODEL.md).

## Limitations

* Alpha software. Adapters cover common shapes with synthetic fixtures, not every vendor transcript variant. Cursor style support is fixture based and must be checked against real exports before broad claims.
* Plain text fallback recognises simple role prefixes only. It cannot recover tool structure or reported usage reliably.
* Near duplicate grouping is lexical, not semantic. Related but distinct text can group together. In multi session mode, near duplicates are grouped within each session only, and cross session repeats are exact matches.
* Token counts are estimates unless reported usage is present.
* Repeated context is not automatically waste. Safety instructions and system prefixes may repeat by design.
* Counterfactuals are scenario arithmetic, not controlled experiment results.
* GitHub only distribution, no PyPI package.

## Try it, then tell me where it breaks

Run the synthetic example above. It takes under a minute and
uploads nothing. If your transcript shape parses badly or a
category misleads, open an issue with a minimal synthetic sample.
Never post a real transcript, secrets or private code.

Small tested synthetic fixture contributions are welcome, see
[CONTRIBUTING.md](https://github.com/chinnac52/Rebill-Graph/blob/main/CONTRIBUTING.md).
If RebillGraph helped you see your sessions more clearly,
starring the repo helps other developers find it.

## Roadmap

See [ROADMAP.md](https://github.com/chinnac52/Rebill-Graph/blob/main/ROADMAP.md) for planned work.

Documentation: [FAQ](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/faq.md), [comparison](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/comparison.md), [integrations](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/integrations.md), [integration tutorials](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/integration-tutorials.md), [method](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/method.md), [token accounting](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/token-accounting.md) and [accessibility and platforms](https://github.com/chinnac52/Rebill-Graph/blob/main/docs/accessibility-and-platforms.md).

## Contributing

See [CONTRIBUTING.md](https://github.com/chinnac52/Rebill-Graph/blob/main/CONTRIBUTING.md). Small tested synthetic fixture contributions are welcome. Never commit real transcripts, secrets or private code.

## Licence

MIT. See [LICENSE](https://github.com/chinnac52/Rebill-Graph/blob/main/LICENSE).
