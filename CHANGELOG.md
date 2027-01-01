# Changelog

## Unreleased

* GitHub Action integration proof: a demo workflow example,
  examples/github-actions-demo.yml, runs the local composite
  action on the synthetic transcripts with read only permissions,
  and the downstream example now uses the composite action
  instead of installing from a checkout. Local simulation tests
  assert the synthetic transcript passes a 30 percent budget at
  25.2 percent rebilled, fails a 10 percent budget, and that the
  job summary holds aggregate counts only, with no transcript
  content or source path. Local simulation only, not a public
  marketplace run, and no real transcript was used.
* HTML report polish: contents list with in page anchors, scannable
  summary metrics with thousand separators, category share bars that
  repeat the table text values, structured recommendations, a
  redaction checklist with labelled checkboxes to work through
  before sharing, and a footer restating the local and estimate
  limits. Print layout is black on white with the contents hidden,
  a repeating table header and page break avoidance. Still inline
  style only, with no scripts and no external assets, so the report
  works offline. Dark mode, forced colours and visible focus
  outlines are covered in the style rules and tests.
* Dated pricing packs: a user named JSON pack holds one rate set per
  model, and every rate must carry its own price, currency, source and
  ISO date, so a pack with no source or no date is rejected. Profile
  options pricing-pack, pricing-model, price-override, pricing-as-of
  and pricing-stale-after-days, a rebill pricing-pack inspection
  command, a pricing pack JSON schema, and a synthetic zero placeholder
  example pack. Rates older than 90 days by default carry a stale
  warning with date and age in JSON and human output and are never
  presented as current prices. An override must carry its own source
  and date, untouched pack rates keep pack provenance in the new
  rate_provenance output, and changing currency requires overriding
  every tier rate. Pricing output gains origin, pack name, model, as
  of date, age, stale flag, warnings and overridden fields, in the
  profile schema as well. No pricing database is shipped and no price
  is fetched. Multi session mode refuses pricing pack options, like
  price config. Estimated cost stays separate from reported usage
  cost, is not a bill, and is not a savings claim.
* Path validation hardening: user named input paths are canonicalised
  and must be regular files, so directories, devices and FIFOs are
  refused before opening. HTML export now requires an .html output
  name and still refuses symlink output and overwriting the source
  transcript, including through ".." aliases.
* Tool call label noise reduction: structured tool calls (Anthropic
  tool_use blocks, OpenAI tool_calls and Codex function_call payloads)
  are profiled as name only labels without arguments, and a repeated
  tool name alone no longer counts as repeated context. Labels still
  count toward turns, categories and total estimated tokens, and are
  reported as a tool_call_labels aggregate with calls, distinct tools,
  estimated tokens and top tools, in single and multi session output.
  They are excluded from exact and near duplicate repeats, compaction
  reread, file, skill and MCP attribution and cross session repeats,
  so twenty distinct calls to one tool no longer report as one
  segment repeated twenty times, and an MCP tool name no longer
  counts as MCP schema overhead. Genuine transcript text with the
  same wording is still profiled normally. Because arguments are not
  profiled, genuinely identical calls are not flagged as repeats
  either. Profile and sessions JSON schemas gain the new field.
* Multi session profile mode: rebill sessions takes two or more
  transcript files, one session per file, and reports a per session
  breakdown, combined category and billing totals, and exact segments
  repeated across sessions with occurrences by session. Combined
  rebilled tokens split into within session repeats plus first
  occurrence in later sessions, so nothing is double counted.
  Suppression by segment hash applies across sessions. Human, JSON
  and shareable Markdown output, a sessions JSON schema, and a
  profile_sessions library function. Near duplicate grouping stays
  within each session in this alpha, pricing and user token counts
  stay single transcript only, and no transcript archive is created.
  Alias: rebill multi-session.
* GitHub Action job summary: the composite action writes the aggregate
  Markdown budget summary to the job summary by default, and
  rebill check gains format=markdown with the budget verdict plus the
  shareable profile summary. Aggregate counts only, no transcript
  content or source path, no pull request comment and no extra
  permission. Set the step-summary input to false to disable it.
* Security gate fixes: the GitHub Action now runs from its checkout
  without installing any package, the benchmark and tokenizer example
  confine command line paths to the working directory, and plain text
  role parsing is linear instead of a backtracking pattern.
* Shareable Markdown profile summary with aggregate counts, category
  totals and recommendation titles only. Source paths, segment previews,
  file names and hashes are omitted so users can review and paste it into
  an issue or pull request.
* Audit fixes: wider secret redaction including prefixed key names and
  provider token shapes, terminal control characters stripped from
  previews, exact compaction reread counts beyond the display turn cap,
  UTF 8 byte order mark and pretty printed single record JSON support,
  invalid reported usage counters dropped, price and option validation,
  attribution ranking before truncation, discovery truncation accuracy,
  CLI extra argument and broken pipe handling, GitHub Action inputs
  passed through the environment instead of shell interpolation, least
  privilege workflow permissions, HTML long word wrapping, accessible
  SVG descriptions and corrected schema links.

## 0.9.0 alpha, 25 Dec 2026

* Attribution analysis: file, skill and MCP overhead signals, duplicate
  instruction detection, repository context, provider cache counters and
  compaction efficiency, all labelled heuristic evidence to inspect.
* Adapter SDK with validated custom adapters and safe opt-in transcript
  discovery that lists metadata only inside a directory the user names.
* Streaming JSONL profiling for large transcripts, large synthetic ground
  truth benchmark, controlled digest experiment and visual proof assets.
* Competitor benchmark harness that reports missing tools honestly and never
  installs anything.
* Large transcript performance: prefix filtering for near duplicate
  grouping, single pass attribution, and cheaper redaction, usage and
  character counting. The 100,000 turn synthetic corpus profiles in
  3.14 seconds at 85.9 MB peak RSS, down from 25.3 seconds and 172.6 MB,
  with exact rebilled tokens unchanged at 466,731. See BENCHMARKS.md.


## 0.8.0 alpha, 25 Dec 2026

* Reported billing buckets for uncached input, cache read, cache write, total input, output and reasoning tokens. Anthropic style split fields, OpenAI style subset fields and Gemini style metadata are normalised per event. Missing buckets stay null.
* Tier pricing guard: cache read, cache write and output rates are required before a reported usage cost total is calculated. Estimated cost stays separate and is not a bill.
* Doctor command for usage coverage, cache counters, estimate confidence, rebilled share, preview redaction and schema validity.
* Versioned JSON schemas for profile, compare and doctor output, with a standard library validator and schema command.
* Optional user supplied local tokenizer command, explicit only, no shell, timeout enforced, count kept separate.
* Package metadata licence format fixed after clean build proof exposed setuptools validation failure.
* Expanded tests to 64.

## 0.7.0 alpha, 25 Dec 2026

* Harness recommendation packs for Claude Code, Codex, Cursor and generic use. Every pack item cites metric, value, threshold, caution and a compare verify step. Prefix advice is never high priority, because prefix repetition is often intentional.
* Compare verdict: improved, worse, mixed or inconclusive, with reasons covering rebilled share, rebilled tokens, total tokens, skipped lines and turn count comparability.
* Local suppression config by segment hash only. Raw text entries are rejected. Suppressed repeats leave rebilled totals, stay listed, and total tokens are unchanged. Recommendation ids can also be suppressed.
* HTML report recommendations and harness pack sections with evidence, cautions and verify steps. Accessible headings, no scripts, no external assets.
* Synthetic false positive corpus: benign safety, licence and format repeats attract no high priority flag and no unsafe action. Wasteful tool log cases are detected. Precision and recall style estimates recorded in BENCHMARKS.md.
* Expanded tests to 51.

## 0.6.0 alpha, 25 Dec 2026

* Compare command for two transcripts, human and JSON: delta total and rebilled estimated tokens, rebilled share points, category deltas, compaction markers and reread, near duplicate groups and skipped lines.
* Recommendation engine: evidence based actions for tool output digesting, prefix caching, rebilled share budget, near duplicates, compaction reread, skipped lines and low estimate confidence. Every item cites metric, value, threshold and caution.
* Token estimate confidence levels with reasons, and optional user supplied token counts kept separate with delta shown.
* Synthetic after transcript example for compare proof.
* Error recovery tests for malformed mixed input, empty file, invalid UTF 8, directory input, bad price config and missing compare files.
* Expanded tests to 37. Benchmark rerun recorded in BENCHMARKS.md.

## 0.5.0 alpha release candidate proof, 25 Dec 2026

* Library API, pre-commit and GitHub Actions integration examples. Docker intentionally deferred with reason.
* Accessibility and platform notes, CLI help aliases and stronger error handling.
* Expanded tests to 27.

## 0.4.0 alpha, 25 Dec 2026

* Accessible standalone HTML report export, inline style only, no scripts or external assets, escaped and redacted previews.
* SARIF and GitHub Actions annotation output for budget checks.
* Cursor style bubbles, OpenAI messages array JSON, Anthropic messages array JSON and plain text fallback adapters with synthetic examples.
* Seeded parser fuzz tests, 20000 turn performance test and expanded redaction patterns.
* Local sdist and wheel build proof with clean virtual environment install. PyPI not published.
* Expanded tests to 22.

## 0.1.0 alpha, 25 Dec 2026

* First alpha build prepared locally.
* Generic JSONL profiler with segment hashing and repeated segment detection.
* Category totals for system prefix, user, assistant, tool output, compaction and other.
* Compaction marker detection and reported usage totals.
* Human and JSON output, redacted previews, redact command.
* Synthetic example transcript, unit and CLI tests, reproducible benchmark script.
* Professional repository documents, MIT licence and GitHub Actions CI.

## 0.2.0 alpha, 25 Dec 2026

* Claude Code style and Codex style nested transcript adapters with synthetic examples.
* Tool result blocks, function call output and token count usage handling.
* Streaming duplicate and cumulative chunk deduplication.
* Near duplicate grouping with token set Jaccard threshold.
* Counterfactual estimates for tool output digesting and prefix caching.
* Text flame tree report.
* Optional user supplied pricing with currency, source and date required.
* Expanded tests for adapters, dedupe, near duplicates, pricing, flame output and CLI price config.

## 0.3.0 alpha, 25 Dec 2026

* Compaction reread signal for segments repeated after compaction.
* CI budget check command with pass or fail exit code.
* Labelled synthetic proof corpus for near duplicate grouping.
* Near duplicate group limit option for proof and audit use.
* Compaction detection tightened so ordinary text mentioning compaction is not misclassified.
* Expanded tests to 15.
