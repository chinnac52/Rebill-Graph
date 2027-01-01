# Integrations

Status: alpha version 0.9.0. Use synthetic or consented transcript fixtures
in shared systems. Never commit or upload real private transcripts.

## Library API

See examples/library_api.py. Public functions include profile_transcript,
profile_sessions, compare_transcripts, doctor_transcript, check_budget,
render_human, render_sessions_human, render_sessions_markdown,
render_html, validate_output, get_schema, normalize_usage, redact_text,
validate_pricing_pack, inspect_pricing_pack, pricing_pack_models and
resolve_pricing. Profile options pricing_pack, pricing_model,
price_override, pricing_as_of and pricing_stale_after_days apply a dated
pricing pack to one transcript.
Treat report dictionaries as alpha API and pin a version in downstream code.

## JSON schemas

Versioned schemas live in the schemas folder:

* schemas/profile-0.9.schema.json
* schemas/compare-0.9.schema.json
* schemas/doctor-0.9.schema.json
* schemas/sessions-0.9.schema.json
* schemas/pricing-pack-0.9.schema.json

Print them from an installed package with rebill schema profile, rebill
schema compare, rebill schema doctor, rebill schema sessions or rebill
schema pricing-pack. A small standard library validator
is included for the schema subset used here. It is not a general JSON
Schema replacement.

## Pre-commit

The repository ships .pre-commit-hooks.yaml with hook id rebillgraph-budget
and entry rebill check. Downstream config supplies a synthetic or consented
transcript fixture and budget in args. Example local config:
examples/pre-commit-config.example.yaml. After public release, downstream
users can point pre-commit at this repository and a release revision. That
public form is not claimed as available yet.

## GitHub Actions

The repository ships a composite action in action.yml with inputs
transcript, max-rebilled-share, format and step-summary. It sets up
Python and runs the budget check straight from the action checkout,
with no package install step, using annotation, SARIF, JSON or
Markdown output. By default it also writes the aggregate Markdown
budget summary to the GitHub Actions job summary, so the verdict and
counts are visible on the run page. That summary holds aggregate
counts only, with no transcript content or source path. No pull
request comment is posted and no extra permission is needed. Set the
step-summary input to false to disable it. Example downstream
workflow: examples/github-actions.example.yml. Pin the action to a
release tag or commit you have reviewed before relying on it in a
required check.

Demo workflow for this repository:
examples/github-actions-demo.yml. Copy it to
.github/workflows/rebillgraph-demo.yml and it runs the composite
action from the same checkout, read only permissions, no secret and
no pull request comment. The synthetic transcript measures
25.2 percent rebilled, 64 of 254 estimated tokens, so it passes a
30 percent budget with exit code 0 and fails a 10 percent budget
with exit code 1. The synthetic after transcript measures
0.0 percent and passes the stricter 10 percent budget. The job
summary in both steps holds aggregate counts only, with no
transcript content and no source path.

Local proof: tests/test_github_action_demo.py simulates the action
by running the same check commands the action runs, in annotation
format for the verdict and Markdown format for the job summary,
and asserts the pass and fail exit codes, the 25.2 percent
aggregate summary, and that no transcript content or source path
reaches the summary. It also checks that inputs pass through the
environment, never string interpolation into the shell script.
That is a local simulation of the action logic. The composite
action has not been run as a public marketplace action, and no
real transcript was used.

## Local tokenizer command

A user can explicitly supply a trusted local tokenizer command with the
tokenizer-command profile option. The transcript path is appended as the
final argument. The command runs without a shell, with a timeout, and must
print a whole number or JSON with total_tokens. The count stays separate
from the estimate. Only run commands you trust with the transcript, because
the command is outside RebillGraph control. Example interface proof:
examples/tokenizer_counter.py counts words and is not a provider tokenizer.

## Docker decision

No Docker image is provided in this phase. The tool is a small standard
library Python CLI. A container would add image maintenance, registry and
supply chain work without solving a proven user need. Revisit if external
validation asks for containerised CI.
