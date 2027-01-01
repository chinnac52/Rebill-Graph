# Method

## Normalisation

Adapters convert generic, Claude Code style and Codex style records into turns with role, text and optional reported usage. Tool results become tool output. Streaming duplicate and cumulative chunks are deduped by stream or message identifier.

## Segmentation and exact repeats

Turn text splits into paragraph segments. Each segment is normalised by lowercasing and collapsing whitespace, then hashed with SHA 256. First occurrence is new context. Later exact occurrences add estimated tokens to rebilled estimated tokens.

## Tool call labels

Structured tool calls, meaning Anthropic tool_use blocks, OpenAI tool_calls and Codex function_call payloads, become name only assistant labels such as "Tool call: Bash". Arguments are not profiled, because they can carry commands, file contents and secrets and their shapes vary by harness.

A name only label cannot prove a repeated call, since twenty calls to one tool usually carry twenty different arguments. Labels therefore count toward turns, category totals and total estimated tokens, and are reported in a tool_call_labels aggregate with calls, distinct tools, estimated tokens and top tools, but they never enter the segment index. That keeps them out of exact repeats, near duplicate groups, compaction reread, file, skill and MCP attribution and multi session cross repeats. Before this rule, twenty distinct Bash calls reported as one segment repeated twenty times, and repeated MCP tool names counted as MCP schema overhead.

The trade off is explicit: genuinely identical calls are not flagged as repeats either, because the profiler cannot tell them apart from different calls without profiling arguments. Tool output is unaffected, so repeated logs and test output are still detected. Genuine transcript text that happens to read "Tool call: Bash" is not a structured label and is profiled like any other text. Unique segment counts and multi session segment occurrences count profiled segments only, so they exclude labels, while category segment counts include them.

## Near duplicates

Unique segments are grouped greedily against representatives in the same category using token set Jaccard similarity. Default threshold is 0.85. Pure number tokens are ignored for similarity so line number changes do not hide repeated logs. This is lexical grouping, not semantic understanding.

## Counterfactual estimates

Tool digest scenario assumes repeated tool output can be replaced by a digest keeping 20 percent of repeated tool tokens. Prefix cache scenario assumes a 90 percent discount on repeated system prefix tokens. These are transparent scenario assumptions in JSON output, not measured savings.

## Compaction reread

Segments first seen before the first compaction marker and repeated after it
are reported as a reread signal with estimated tokens. Occurrences after
compaction are counted exactly, even when a segment repeated many times
before compaction. This can indicate context that compaction failed to preserve, or normal repeated instructions. Inspect before judging.

## Multi session profile

The sessions command profiles two or more transcript files the user
names, one session per file, in the order given. It does not discover
or archive sessions. Each session keeps its own profile summary, and
totals sum turns, category tokens, compaction markers, reported usage
and billing buckets across sessions. A billing bucket stays null when
no session reported it.

Rebilled accounting splits so nothing is counted twice. Within
session rebilled tokens cover extra occurrences after the first
occurrence inside the same session. Cross session first occurrence
tokens cover the first occurrence of an exact repeated segment in
each later session that contains it. Combined rebilled tokens are
the sum of the two parts, which equals every occurrence after the
very first one across all sessions. Suppressed segment hashes are
excluded from both parts and reported separately.

Cross session repeats are exact normalised hash matches only in this
alpha. Near duplicate grouping stays within each session. Tool call
labels are summed in the totals aggregate and never count as cross
session repeats, so a tool used in every session is not by itself
repeat evidence. A segment
repeated in every session, such as a system prefix or repository
rules, may be intentional. Pricing, user supplied token counts and a
tokenizer command describe one transcript, so multi session mode
refuses them instead of spreading one value across sessions. The
same file passed twice is refused, and sessions with identical
segment occurrences draw a warning to check for transcript copies.

## Budget check

The check command compares rebilled share and total estimated tokens with user supplied limits. Exit code 0 means pass, 1 means budget exceeded, 2 means usage or file error.

## Pricing and billing buckets

Reported usage is normalised into uncached input, cache read, cache write, total input, output and reasoning buckets. Anthropic style split fields exclude cache from input_tokens, while OpenAI and Gemini style cached counts are subsets of input. Missing buckets stay null. See token-accounting.md.

Cost appears only with user supplied price per million tokens, currency, source and date, either as a single price config or as a dated pricing pack the user names. Every pack rate carries its own source and date, a rate with neither is rejected, and rates older than 90 days by default carry a stale warning instead of being presented as current prices. A price override must carry its own source and date, and untouched pack rates keep pack provenance. Optional cache read, cache write and output tier rates are required before a reported usage cost total is calculated. Estimated tokens are multiplied by the supplied input rate and labelled separately. No provider pricing database is included and no price is fetched.

## Doctor

Doctor checks input parsing, skipped lines, reported usage coverage, cache counters, estimate confidence, rebilled share, preview redaction and JSON schema validity. Verdict is ready, ready_with_warnings or not_ready. It diagnoses profile trustworthiness and never judges task quality.

## Recommendations, harness packs and verdict

Recommendations and harness pack items fire only when a stated metric crosses
a stated threshold. Each item carries evidence, caution and a verify step:
apply one change, rerun the same task, compare transcripts. Prefix advice is
capped at medium priority because prefix repetition is often intentional.
Compare verdict is improved, worse, mixed or inconclusive from rebilled share,
rebilled tokens, total tokens, skipped lines and turn comparability. It never
judges task quality.

## Suppression

Users can acknowledge intentional repeats in a local config holding segment
hashes only. Raw text is rejected. Suppressed repeats leave rebilled totals,
stay listed in the report, and total tokens do not change.

## Interpretation

High rebilled tool output often points to repeated logs or file dumps that could be digested. High system prefix share may be normal. Compaction markers followed by repeated segments can signal reread cost. RebillGraph reports evidence and estimates, not a verdict that every repeat is waste.
