# Roadmap

RebillGraph is a free, local first profiler for coding agent context
rebilling. This roadmap lists planned product work. No item is a promise
of date or savings.

## Current alpha

* Transcript adapters for common JSONL, JSON and plain text shapes.
* Exact and near duplicate repeat evidence, category totals, compaction
  markers, reported usage buckets and redacted previews.
* Human, JSON, flame and accessible standalone HTML reports.
* Compare verdicts, recommendations, harness packs, hashed suppression,
  doctor checks, JSON schemas, SARIF and annotation budget output.
* Multi session profile mode with per session breakdown, combined
  totals and exact repeated segments across sessions, still local
  and without a transcript archive by default. Near duplicate
  grouping across sessions is not included yet.
* Dated pricing packs that users can inspect and override, with
  source and date on every rate, stale warnings past 90 days by
  default, and no hidden pricing database. The shipped example pack
  holds zero placeholder rates for synthetic models only.
* Local only core: no account, no network calls, no telemetry.

## Planned

* More transcript adapters from documented shapes, each with synthetic
  fixtures and tests.
* Better estimate accuracy guidance using user supplied tokenizer counts.
* Controlled before and after examples with published method, so scenario
  estimates can be checked against measured outcomes.
* Stable JSON output contract for 1.0, with GitHub install as the distribution route.
* A local watch mode only if it can stay read only, private and clearly separate from live production tracing.
* Community adapters and recommendation packs through reviewed
  contributions.

## Principles

* Core free. Local only. No account, no telemetry.
* Repeated context is evidence to inspect, not automatic proof of waste.
* Estimates stay labelled. Reported and user supplied counts stay
  separate.
