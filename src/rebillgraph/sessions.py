"""Multi session profile mode for RebillGraph.

Profiles two or more transcript files the user names, one session per
file, then aggregates totals and exact repeated segments across
sessions. Local only. No network calls. No telemetry. No transcript
archive is created: files are read, summarised and left in place.

Rebilled accounting is split so nothing is counted twice:

* Within session rebilled tokens are the sum of each single session
  profile. They cover extra occurrences after the first occurrence
  inside the same session.
* Cross session first occurrence tokens cover the first occurrence of
  a segment in each later session that also contains it. A segment
  present in three sessions contributes two first occurrences here.
* Combined rebilled tokens are the sum of those two parts. Together
  they equal every occurrence after the very first one, across all
  sessions, for exact repeated segments.

Suppressed segment hashes are excluded from both parts and reported
separately, matching single session suppression. Near duplicate
grouping stays within each session in this alpha. Cross session
repeats are exact normalised hash matches only.
"""

from collections import Counter
from pathlib import Path

from .core import CATEGORIES, _safe_display, _validated_regular_file
from .core import profile_transcript
from .core import validate_suppression_config

_BILLING_KEYS = ("uncached_input_tokens", "cache_read_tokens",
                 "cache_write_tokens", "total_input_tokens",
                 "output_tokens", "reasoning_tokens",
                 "total_tokens_reported")

# Options that describe one transcript only. Applying one value to a
# set of sessions would mislabel the result, so they are refused with
# a clear message instead of being silently spread across sessions.
_SINGLE_SESSION_OPTIONS = ("price_config", "pricing_pack",
                           "pricing_model", "price_override",
                           "user_token_counts", "tokenizer_command")


def _billing_warnings(reported_events, reported_turns, turns, totals,
                      semantics):
    warnings = []
    if not reported_events:
        warnings.append("No reported usage fields were found in any session, so billing buckets are unknown and token counts are estimates.")
    elif reported_turns < turns:
        warnings.append("Reported usage covers %d of %d turns across sessions, so billing totals are partial." % (reported_turns, turns))
    if reported_events and totals["cache_read_tokens"] is None and totals["cache_write_tokens"] is None:
        warnings.append("No cache read or cache write counters were reported in any session, so cache billing cannot be separated from uncached input.")
    if len(semantics) > 1:
        warnings.append("Multiple input semantics were detected across sessions. Buckets were normalised per event before aggregation.")
    if totals["reasoning_tokens"] is not None:
        warnings.append("Reasoning tokens are shown separately for visibility. They are not added again where they are already inside output.")
    return warnings


def _aggregate_billing(summaries, turns):
    """Sum per session billing buckets, keeping unknowns as null."""
    totals = {}
    for key in _BILLING_KEYS:
        values = [item["billing"][key] for item in summaries
                  if item["billing"].get(key) is not None]
        totals[key] = sum(values) if values else None
    reported_events = sum(item["billing"]["reported_usage_events"]
                          for item in summaries)
    reported_turns = sum(item["billing"]["reported_turns"]
                         for item in summaries)
    total_input = totals["total_input_tokens"]

    def share(value):
        return round(value / total_input, 4) if value is not None and total_input else None

    semantics = sorted({name for item in summaries
                        for name in item["billing"].get("input_semantics", [])})
    result = {
        "label": "reported usage normalised into billing buckets and summed across sessions. Null means not reported in any session, not zero.",
        "reported_usage_events": reported_events,
        "reported_turns": reported_turns,
        "turns": turns,
        "coverage_share": round(reported_turns / turns, 4) if turns else 0,
    }
    result.update(totals)
    result.update({
        "cache_read_share_of_input": share(totals["cache_read_tokens"]),
        "cache_write_share_of_input": share(totals["cache_write_tokens"]),
        "uncached_share_of_input": share(totals["uncached_input_tokens"]),
        "input_semantics": semantics,
        "warnings": _billing_warnings(reported_events, reported_turns,
                                       turns, totals, semantics),
    })
    return result


def _validate_paths(paths):
    if isinstance(paths, (str, Path)):
        raise ValueError("paths must be a sequence of transcript paths, not a single path")
    try:
        raw_list = list(paths)
    except TypeError:
        raise ValueError("paths must be a sequence of transcript paths") from None
    if len(raw_list) < 2:
        raise ValueError("multi session profile needs at least two transcript files")
    path_list = []
    seen = {}
    for position, item in enumerate(raw_list, start=1):
        try:
            resolved = _validated_regular_file(item)
        except FileNotFoundError:
            raise FileNotFoundError(
                "Transcript not found: " + str(item)) from None
        if resolved in seen:
            raise ValueError(
                "duplicate session file: sessions %d and %d name the same file (%s). "
                "Pass each transcript once so totals are not double counted."
                % (seen[resolved], position, resolved.name))
        seen[resolved] = position
        path_list.append(resolved)
    return path_list


def _validate_options(options):
    options = dict(options or {})
    for name in _SINGLE_SESSION_OPTIONS:
        if options.get(name):
            raise ValueError(
                name + " describes a single transcript and is not supported "
                "in multi session mode yet. Profile that session on its own "
                "for pricing, user counts or a tokenizer command.")
    top_cross_limit = options.pop("top_cross_limit", 10)
    if isinstance(top_cross_limit, bool) or not isinstance(top_cross_limit, int) or top_cross_limit < 0:
        raise ValueError("top_cross_limit must be a non negative whole number")
    suppression = validate_suppression_config(options.get("suppression_config"))
    return options, top_cross_limit, set(suppression["suppressed_hashes"])


def _record_segments(segment_sessions, index, position, source):
    for entry in index:
        record = segment_sessions.setdefault(entry["hash"], {
            "hash": entry["hash"],
            "category": entry["category"],
            "categories": set(),
            "chars": entry["chars"],
            "estimated_tokens": entry["estimated_tokens"],
            "preview": entry["preview"],
            "per_session": [],
        })
        record["categories"].add(entry["category"])
        record["per_session"].append({
            "session": position,
            "source": source,
            "category": entry["category"],
            "chars": entry["chars"],
            "estimated_tokens": entry["estimated_tokens"],
            "occurrences": entry["occurrences"],
            "first_turn": entry["first_turn"],
        })


def _session_summary(position, report):
    return {
        "session": position,
        "source": report["source"],
        "input_format": report["input_format"],
        "turns": report["turns"],
        "skipped_lines": report["skipped_lines"],
        "deduped_stream_chunks": report["deduped_stream_chunks"],
        "unique_segments": report["unique_segments"],
        "total_chars": report["total_chars"],
        "total_estimated_tokens": report["total_estimated_tokens"],
        "share_of_combined_estimated_tokens": 0,
        "categories": report["categories"],
        "tool_call_labels": report["tool_call_labels"],
        "rebilled": {
            "repeated_segments": report["rebilled"]["repeated_segments"],
            "rebilled_estimated_tokens": report["rebilled"]["rebilled_estimated_tokens"],
            "share_of_estimated_tokens": report["rebilled"]["share_of_estimated_tokens"],
        },
        "compaction_markers": len(report["compaction_turns"]),
        "compaction_turns": report["compaction_turns"],
        "reported_usage": report["reported_usage"],
        "reported_usage_turns": report["reported_usage_turns"],
        "billing": report["billing"],
        "near_duplicate_groups": len(report["near_duplicates"]["groups"]),
        "recommendations": len(report["recommendations"]),
        "suppressed_rebilled_estimated_tokens":
            report["suppression"]["suppressed_rebilled_estimated_tokens"],
    }


def _collect_sessions(path_list, profile_options):
    summaries = []
    segment_sessions = {}
    fingerprints = []
    for position, path in enumerate(path_list, start=1):
        report = profile_transcript(path, profile_options)
        index = report.pop("_segment_index")
        fingerprints.append(tuple(sorted(
            (entry["hash"], entry["occurrences"]) for entry in index)))
        _record_segments(segment_sessions, index, position, report["source"])
        summaries.append(_session_summary(position, report))
    total_tokens = sum(item["total_estimated_tokens"] for item in summaries)
    for item in summaries:
        item["share_of_combined_estimated_tokens"] = (
            round(item["total_estimated_tokens"] / total_tokens, 4)
            if total_tokens else 0)
    return summaries, segment_sessions, fingerprints, total_tokens


def _category_totals(summaries, total_tokens):
    category_totals = {}
    for category in CATEGORIES:
        sums = {}
        for field in ("segments", "chars", "estimated_tokens"):
            sums[field] = sum(
                item["categories"].get(category, {}).get(field, 0)
                for item in summaries)
        if not sums["segments"]:
            continue
        sums["share_of_estimated_tokens"] = (
            round(sums["estimated_tokens"] / total_tokens, 4)
            if total_tokens else 0)
        category_totals[category] = sums
    return category_totals


def _cross_item(record):
    per_session = record["per_session"]
    # First occurrence in each later session, priced with that
    # session first occurrence estimate. Whitespace or case edits
    # can make the same normalised segment differ by a token or
    # two between sessions, and each session paid its own size.
    cross_tokens = sum(entry["estimated_tokens"] for entry in per_session[1:])
    within_tokens = sum(entry["estimated_tokens"] * (entry["occurrences"] - 1)
                        for entry in per_session)
    return {
        "hash": record["hash"],
        "category": record["category"],
        "categories": sorted(record["categories"]),
        "chars": record["chars"],
        "estimated_tokens": record["estimated_tokens"],
        "sessions_present": len(per_session),
        "total_occurrences": sum(entry["occurrences"] for entry in per_session),
        "occurrences_by_session": [
            {"session": entry["session"], "source": entry["source"],
             "occurrences": entry["occurrences"],
             "first_turn": entry["first_turn"]}
            for entry in per_session
        ],
        "within_session_rebilled_estimated_tokens": within_tokens,
        "cross_session_first_occurrence_estimated_tokens": cross_tokens,
        "combined_rebilled_estimated_tokens": within_tokens + cross_tokens,
        "preview": record["preview"],
    }


def _cross_repeated(segment_sessions, suppressed_hashes):
    cross_repeated = []
    suppressed_cross = []
    for record in segment_sessions.values():
        if len(record["per_session"]) < 2:
            continue
        item = _cross_item(record)
        if record["hash"] in suppressed_hashes:
            suppressed_cross.append(item)
        else:
            cross_repeated.append(item)
    cross_repeated.sort(key=lambda item: (
        item["combined_rebilled_estimated_tokens"],
        item["cross_session_first_occurrence_estimated_tokens"],
        item["hash"]), reverse=True)
    return cross_repeated, suppressed_cross


def _session_warnings(summaries, fingerprints, skipped_total):
    warnings = []
    for item in summaries:
        if not item["total_estimated_tokens"]:
            warnings.append("Session %d (%s) has no profiled tokens. Check its format before trusting totals."
                            % (item["session"], item["source"]))
    if skipped_total:
        warnings.append("%d lines or records were skipped across sessions. Skipped records can hide usage or tool output."
                        % skipped_total)
    for first in range(len(fingerprints)):
        for second in range(first + 1, len(fingerprints)):
            if fingerprints[first] and fingerprints[first] == fingerprints[second]:
                warnings.append(
                    "Sessions %d and %d have identical segment occurrences. "
                    "Check they are not copies of the same transcript before "
                    "reading cross session repeats as evidence."
                    % (first + 1, second + 1))
    source_counts = Counter(item["source"] for item in summaries)
    for source, count in sorted(source_counts.items()):
        if count > 1:
            warnings.append("%d sessions share the file name %s. Session numbers tell them apart in this report."
                            % (count, source))
    return warnings


def _totals(summaries, segment_sessions, category_totals, total_tokens,
            within_rebilled, cross_tokens_total):
    total_turns = sum(item["turns"] for item in summaries)
    combined_rebilled = within_rebilled + cross_tokens_total
    reported_usage = Counter()
    for item in summaries:
        reported_usage.update(item["reported_usage"])
    return {
        "sessions": len(summaries),
        "turns": total_turns,
        "skipped_lines": sum(item["skipped_lines"] for item in summaries),
        "deduped_stream_chunks": sum(item["deduped_stream_chunks"] for item in summaries),
        "unique_segments": len(segment_sessions),
        "segment_occurrences": sum(
            entry["occurrences"]
            for record in segment_sessions.values()
            for entry in record["per_session"]),
        "total_chars": sum(item["total_chars"] for item in summaries),
        "total_estimated_tokens": total_tokens,
        "categories": category_totals,
        "tool_call_labels": {
            "calls": sum(item["tool_call_labels"]["calls"] for item in summaries),
            "estimated_tokens": sum(
                item["tool_call_labels"]["estimated_tokens"] for item in summaries),
            "label": "synthetic tool call name labels summed across sessions, arguments not profiled. Counted in totals, excluded from within session and cross session repeated segment evidence, because a repeated tool name alone does not prove a repeated call.",
        },
        "compaction_markers": sum(item["compaction_markers"] for item in summaries),
        "reported_usage": dict(reported_usage),
        "reported_usage_turns": sum(item["reported_usage_turns"] for item in summaries),
        "billing": _aggregate_billing(summaries, total_turns),
        "within_session_rebilled_estimated_tokens": within_rebilled,
        "cross_session_first_occurrence_estimated_tokens": cross_tokens_total,
        "combined_rebilled_estimated_tokens": combined_rebilled,
        "combined_rebilled_share_of_estimated_tokens":
            round(combined_rebilled / total_tokens, 4) if total_tokens else 0,
    }


def profile_sessions(paths, options=None):
    """Profile several transcript files as sessions and aggregate them.

    paths is a sequence of two or more transcript paths, one session
    per file, in the order given. Options mirror profile_transcript
    for harness, suppression_config, near_threshold and near_limit,
    plus top_cross_limit for the cross session repeat list. Price
    config, user token counts and a tokenizer command describe one
    transcript, so they are refused here rather than spread across
    sessions. Returns a JSON ready dict. Raises ValueError for bad
    input shape and FileNotFoundError for a missing transcript.
    """
    path_list = _validate_paths(paths)
    options, top_cross_limit, suppressed_hashes = _validate_options(options)
    profile_options = dict(options)
    profile_options["_include_segment_index"] = True
    summaries, segment_sessions, fingerprints, total_tokens = \
        _collect_sessions(path_list, profile_options)
    cross_repeated, suppressed_cross = _cross_repeated(
        segment_sessions, suppressed_hashes)
    within_rebilled = sum(item["rebilled"]["rebilled_estimated_tokens"]
                          for item in summaries)
    cross_tokens_total = sum(
        item["cross_session_first_occurrence_estimated_tokens"]
        for item in cross_repeated)
    totals = _totals(summaries, segment_sessions,
                     _category_totals(summaries, total_tokens), total_tokens,
                     within_rebilled, cross_tokens_total)
    return {
        "tool": "RebillGraph",
        "version": "0.9.0",
        "alpha": True,
        "mode": "multi_session",
        "label": "estimated token totals across sessions the user named, with exact repeated segments across sessions. Repeated context is evidence to inspect, not automatic proof of waste.",
        "sessions": summaries,
        "totals": totals,
        "cross_session": {
            "repeated_segments": len(cross_repeated),
            "segments_in_all_sessions": sum(
                1 for item in cross_repeated
                if item["sessions_present"] == len(summaries)),
            "first_occurrence_estimated_tokens": cross_tokens_total,
            "suppressed_repeated_segments": len(suppressed_cross),
            "suppressed_first_occurrence_estimated_tokens": sum(
                item["cross_session_first_occurrence_estimated_tokens"]
                for item in suppressed_cross),
            "top_repeated": cross_repeated[:top_cross_limit],
            "label": "exact normalised hash matches present in at least two sessions. First occurrence tokens count the first occurrence in each later session only, so combined rebilled tokens never double count within session repeats. Near duplicates are grouped within each session only in this alpha.",
        },
        "warnings": _session_warnings(summaries, fingerprints,
                                      totals["skipped_lines"]),
        "privacy": "local only, no network, no telemetry, previews redacted and truncated, no transcript archive created",
        "limitations": [
            "Token counts are estimates unless transcripts carry reported usage fields.",
            "Cross session repeats are exact normalised hash matches. Near duplicate grouping stays within each session in this alpha.",
            "A segment repeated across sessions is not automatically waste: system prefixes, repository rules and safety instructions may repeat by design in every session.",
            "Sessions are the files the user named, in the order given. RebillGraph does not discover, archive or date sessions by itself.",
            "Unique segment hashes from every named session are held in memory for one run, so very large session sets need memory in line with their unique segment count.",
            "Pricing, user supplied token counts and a tokenizer command describe one transcript and are not applied across sessions yet.",
            "Suppression is user acknowledgement by segment hash. It changes rebilled totals, not total tokens, and can hide real waste if misused.",
            "Structured tool calls are profiled as name only labels without arguments. Labels count toward category and total tokens but never toward within session or cross session repeats, so a tool used in every session is not by itself cross session repeat evidence.",
        ],
    }


def render_sessions_human(report):
    """Render a plain text multi session report."""
    totals = report["totals"]
    cross = report["cross_session"]
    lines = [
        "RebillGraph alpha multi session profile: %d sessions" % totals["sessions"],
        report["label"],
        "Turns: %d  Skipped lines: %d  Unique segments across sessions: %d  Segment occurrences: %d" % (
            totals["turns"], totals["skipped_lines"],
            totals["unique_segments"], totals["segment_occurrences"]),
        "Total estimated tokens: %d" % totals["total_estimated_tokens"],
        "Combined rebilled repeated context: %d estimated tokens, %.1f%% of estimated total" % (
            totals["combined_rebilled_estimated_tokens"],
            totals["combined_rebilled_share_of_estimated_tokens"] * 100),
        "  Within session repeats: %d estimated tokens" % totals["within_session_rebilled_estimated_tokens"],
        "  First occurrence in later sessions: %d estimated tokens across %d repeated segments" % (
            totals["cross_session_first_occurrence_estimated_tokens"],
            cross["repeated_segments"]),
    ]
    tool_labels = totals.get("tool_call_labels") or {}
    if tool_labels.get("calls"):
        lines.append(
            "Tool call labels: %d calls, %d estimated tokens counted in "
            "totals, excluded from repeated segment evidence because "
            "arguments are not profiled" % (
                tool_labels["calls"], tool_labels.get("estimated_tokens", 0)))
    if totals["reported_usage"]:
        usage_text = ", ".join("%s=%d" % (key, value)
                                for key, value in sorted(totals["reported_usage"].items()))
        lines.append("Reported usage across sessions (%d turns): %s"
                     % (totals["reported_usage_turns"], usage_text))
    billing = totals.get("billing") or {}
    if billing.get("reported_usage_events"):
        lines.append("Billing buckets from reported usage: uncached input %s, cache read %s, cache write %s, total input %s, output %s, reasoning %s" % (
            billing.get("uncached_input_tokens"), billing.get("cache_read_tokens"),
            billing.get("cache_write_tokens"), billing.get("total_input_tokens"),
            billing.get("output_tokens"), billing.get("reasoning_tokens")))
        for warning in billing.get("warnings", []):
            lines.append("Billing warning: " + warning)
    lines.append("")
    lines.append("By session:")
    for item in report["sessions"]:
        lines.append("  Session %d: %s (%s), %d turns, %d estimated tokens, %.1f%% of combined total" % (
            item["session"], _safe_display(item["source"]),
            item["input_format"], item["turns"],
            item["total_estimated_tokens"],
            item["share_of_combined_estimated_tokens"] * 100))
        lines.append("    Within session rebilled: %d estimated tokens, %.1f%% of session total, %d repeated segments, %d compaction marker%s" % (
            item["rebilled"]["rebilled_estimated_tokens"],
            item["rebilled"]["share_of_estimated_tokens"] * 100,
            item["rebilled"]["repeated_segments"],
            item["compaction_markers"],
            "" if item["compaction_markers"] == 1 else "s"))
    lines.append("")
    lines.append("By category across sessions:")
    for category, values in totals["categories"].items():
        lines.append("  %s: %d segments, %d estimated tokens, %.1f%% of estimated total" % (
            category, values["segments"], values["estimated_tokens"],
            values["share_of_estimated_tokens"] * 100))
    if cross["top_repeated"]:
        lines.append("")
        lines.append("Top segments repeated across sessions:")
        for item in cross["top_repeated"]:
            where = ", ".join("session %d x%d" % (entry["session"], entry["occurrences"])
                              for entry in item["occurrences_by_session"])
            lines.append("  [%s] %s, %d sessions, %d occurrences (%s), %d combined rebilled estimated tokens" % (
                item["hash"], item["category"], item["sessions_present"],
                item["total_occurrences"], where,
                item["combined_rebilled_estimated_tokens"]))
            lines.append("    " + _safe_display(item["preview"]).replace("\n", " "))
    if cross["suppressed_repeated_segments"]:
        lines.append("")
        lines.append("Suppression applied across sessions: %d repeated segments acknowledged, %d first occurrence estimated tokens excluded" % (
            cross["suppressed_repeated_segments"],
            cross["suppressed_first_occurrence_estimated_tokens"]))
    for warning in report.get("warnings", []):
        lines.append("Warning: " + _safe_display(warning))
    lines.append("")
    lines.append("Privacy: " + report["privacy"])
    lines.append("Limits: token counts are estimates unless reported usage is present. Repeated across sessions does not always mean waste.")
    return "\n".join(lines) + "\n"


def render_sessions_markdown(report):
    """Render a shareable Markdown multi session summary.

    Aggregate counts only. Source paths, file names, segment previews
    and hashes are omitted, matching the single session Markdown
    summary, so the user can review and paste it into an issue or
    pull request.
    """
    totals = report["totals"]
    cross = report["cross_session"]
    lines = [
        "## RebillGraph multi session summary",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
        "| Sessions | %d |" % totals["sessions"],
        "| Turns | %d |" % totals["turns"],
        "| Total estimated tokens | %d |" % totals["total_estimated_tokens"],
        "| Combined rebilled repeated context | %d estimated tokens (%.1f%%) |" % (
            totals["combined_rebilled_estimated_tokens"],
            totals["combined_rebilled_share_of_estimated_tokens"] * 100),
        "| Within session repeats | %d estimated tokens |"
        % totals["within_session_rebilled_estimated_tokens"],
        "| First occurrence in later sessions | %d estimated tokens |"
        % totals["cross_session_first_occurrence_estimated_tokens"],
        "| Segments repeated across sessions | %d |" % cross["repeated_segments"],
        "| Tool call labels excluded from repeat evidence | %d calls |" % (
            (totals.get("tool_call_labels") or {}).get("calls", 0)),
        "| Compaction markers | %d |" % totals["compaction_markers"],
        "",
        "### By session",
        "",
        "| Session | Turns | Estimated tokens | Share of combined | Within session rebilled |",
        "| ---: | ---: | ---: | ---: | ---: |",
    ]
    for item in report["sessions"]:
        lines.append("| %d | %d | %d | %.1f%% | %d estimated tokens (%.1f%%) |" % (
            item["session"], item["turns"], item["total_estimated_tokens"],
            item["share_of_combined_estimated_tokens"] * 100,
            item["rebilled"]["rebilled_estimated_tokens"],
            item["rebilled"]["share_of_estimated_tokens"] * 100))
    lines.extend([
        "",
        "### By category across sessions",
        "",
        "| Category | Estimated tokens | Share |",
        "| --- | ---: | ---: |",
    ])
    for category, values in totals["categories"].items():
        safe_category = str(category).replace("|", "/").replace("\n", " ")
        lines.append("| %s | %d | %.1f%% |" % (
            safe_category, values["estimated_tokens"],
            values["share_of_estimated_tokens"] * 100))
    lines.extend([
        "",
        "Token counts are estimates unless reported usage is present. Repeated context is evidence to inspect, not automatic proof of waste. Cross session repeats are exact matches only in this alpha.",
        "",
        "Generated locally with [RebillGraph](https://github.com/chinnac52/Rebill-Graph). No transcript content is included in this summary.",
    ])
    return "\n".join(lines) + "\n"
