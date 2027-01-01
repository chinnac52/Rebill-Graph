# Architecture

## Shape

Small Python package, standard library only at runtime.

* src/rebillgraph/core.py: adapters, streaming dedupe, segmentation, hashing, near duplicates, counterfactuals, compaction reread, budget checks, estimate confidence, user token counts, reported billing buckets, recommendations, harness packs, compare verdict, doctor checks, hashed suppression, profiling and rendering.
* src/rebillgraph/pricing.py: user price config validation, dated pricing pack validation with source and date per rate, model selection, field by field override with per rate provenance, and stale rate warnings. No price is fetched and no pricing database is shipped.
* src/rebillgraph/sessions.py: multi session aggregation over single session profiles, with per session breakdown, combined totals and exact repeated segments across sessions. No transcript archive is created.
* src/rebillgraph/schemas.py: versioned profile, compare, doctor, multi session and pricing pack JSON schemas plus a standard library validator for the schema subset used.
* src/rebillgraph/cli.py: profile, sessions, compare, check, doctor, schema, pricing-pack inspection, export, redact, discover, suppress-hash, version and help commands.
* tests: synthetic unit and CLI tests.
* examples: generic, Claude Code style, Codex style, price config and dated pricing pack examples.
* benchmarks: reproducible synthetic benchmark.

## Data flow

1. Read JSONL lines from a user supplied file.
2. Normalise generic or nested agent records into turns.
3. Dedupe streaming duplicate and cumulative chunks.
4. Classify category and split paragraph segments.
5. Hash exact segments and group near duplicates.
6. Calculate category totals, rebilled estimates and counterfactual scenarios.
7. Apply user supplied dated pricing only when provided, from a price config or a dated pricing pack the user names, with stale warnings past the threshold.
8. Score estimate confidence from text shape and keep user supplied counts separate.
9. Build evidence based recommendations and the selected harness pack from triggering metrics. Apply hashed suppression before rebilled totals.
10. Normalise reported usage into billing buckets per provider semantics, keeping missing buckets null.
11. Render human, JSON, flame, HTML, compare, doctor or multi session report with verdict, reasons and redacted previews. Multi session mode profiles each named file separately, then aggregates totals and exact cross session repeats without double counting within session repeats.

## Design choices

* Local only, no server, database, account, network or telemetry.
* Transparent token estimate, reported usage separate.
* Lexical near duplicates with stated threshold, not hidden semantic scoring.
* Pricing requires source and date on every rate to prevent stale hardcoded claims. Pack rates are inspectable plain JSON the user owns and can override, never a hidden database.
* Synthetic fixtures only in repository tests and examples.
