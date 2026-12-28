import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from rebillgraph import (get_schema, profile_sessions, profile_transcript,
                         render_sessions_human, render_sessions_markdown,
                         segment_hash, validate_output)
from rebillgraph.cli import main

ROOT = Path(__file__).resolve().parents[1]

SHARED = "s" * 40          # 10 estimated tokens
TOOL_LOG = "t" * 80        # 20 estimated tokens
ONLY_SECOND = "u" * 40     # 10 estimated tokens


def write_transcript(directory, name, records):
    path = Path(directory) / name
    path.write_text("".join(json.dumps(record) + "\n" for record in records),
                    encoding="utf-8")
    return path


class MultiSessionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.first = write_transcript(self.tmp.name, "first.jsonl", [
            {"role": "system", "content": SHARED},
            {"role": "tool", "content": TOOL_LOG},
            {"role": "tool", "content": TOOL_LOG},
        ])
        self.second = write_transcript(self.tmp.name, "second.jsonl", [
            {"role": "system", "content": SHARED},
            {"role": "user", "content": ONLY_SECOND},
        ])

    def test_totals_and_cross_session_repeats(self):
        report = profile_sessions([self.first, self.second])
        totals = report["totals"]
        self.assertEqual(report["mode"], "multi_session")
        self.assertEqual(totals["sessions"], 2)
        self.assertEqual(totals["turns"], 5)
        self.assertEqual(totals["total_estimated_tokens"], 70)
        self.assertEqual(totals["unique_segments"], 3)
        self.assertEqual(totals["segment_occurrences"], 5)
        # Within session: second tool log occurrence, 20 tokens.
        self.assertEqual(totals["within_session_rebilled_estimated_tokens"], 20)
        # Cross session: shared segment first occurrence in session 2.
        self.assertEqual(
            totals["cross_session_first_occurrence_estimated_tokens"], 10)
        self.assertEqual(totals["combined_rebilled_estimated_tokens"], 30)
        self.assertEqual(
            totals["combined_rebilled_share_of_estimated_tokens"],
            round(30 / 70, 4))
        cross = report["cross_session"]
        self.assertEqual(cross["repeated_segments"], 1)
        self.assertEqual(cross["segments_in_all_sessions"], 1)
        top = cross["top_repeated"][0]
        self.assertEqual(top["hash"], segment_hash(SHARED))
        self.assertEqual(top["sessions_present"], 2)
        self.assertEqual(top["total_occurrences"], 2)
        self.assertEqual(
            [(e["session"], e["occurrences"])
             for e in top["occurrences_by_session"]],
            [(1, 1), (2, 1)])
        self.assertEqual(top["combined_rebilled_estimated_tokens"], 10)
        # Per session breakdown keeps input order and shares.
        self.assertEqual([s["source"] for s in report["sessions"]],
                         ["first.jsonl", "second.jsonl"])
        self.assertEqual(report["sessions"][0]["total_estimated_tokens"], 50)
        self.assertEqual(
            report["sessions"][0]["share_of_combined_estimated_tokens"],
            round(50 / 70, 4))
        self.assertEqual(
            totals["categories"]["system_prefix"]["estimated_tokens"], 20)
        self.assertEqual(validate_output(report, "sessions"), [])

    def test_no_double_count_across_three_sessions(self):
        # Shared segment: twice in session 1, once in sessions 2 and 3.
        # Every occurrence after the very first is 3 extra occurrences.
        a = write_transcript(self.tmp.name, "a.jsonl", [
            {"role": "system", "content": SHARED},
            {"role": "system", "content": SHARED},
        ])
        b = write_transcript(self.tmp.name, "b.jsonl", [
            {"role": "system", "content": SHARED},
        ])
        c = write_transcript(self.tmp.name, "c.jsonl", [
            {"role": "user", "content": SHARED},
        ])
        report = profile_sessions([a, b, c])
        totals = report["totals"]
        self.assertEqual(totals["within_session_rebilled_estimated_tokens"], 10)
        self.assertEqual(
            totals["cross_session_first_occurrence_estimated_tokens"], 20)
        self.assertEqual(totals["combined_rebilled_estimated_tokens"], 30)
        top = report["cross_session"]["top_repeated"][0]
        self.assertEqual(top["sessions_present"], 3)
        self.assertEqual(top["total_occurrences"], 4)
        self.assertEqual(top["within_session_rebilled_estimated_tokens"], 10)
        self.assertEqual(
            top["cross_session_first_occurrence_estimated_tokens"], 20)
        # Same text under two roles keeps both categories visible.
        self.assertEqual(top["categories"], ["system_prefix", "user"])
        self.assertEqual(report["cross_session"]["segments_in_all_sessions"], 1)

    def test_suppression_excludes_cross_session_repeats(self):
        report = profile_sessions([self.first, self.second], {
            "suppression_config": {
                "suppressed_hashes": [segment_hash(SHARED)],
                "suppressed_recommendations": [],
            },
        })
        cross = report["cross_session"]
        self.assertEqual(cross["repeated_segments"], 0)
        self.assertEqual(cross["suppressed_repeated_segments"], 1)
        self.assertEqual(cross["suppressed_first_occurrence_estimated_tokens"], 10)
        self.assertEqual(
            report["totals"]["cross_session_first_occurrence_estimated_tokens"], 0)
        self.assertEqual(report["totals"]["combined_rebilled_estimated_tokens"], 20)
        self.assertEqual(report["totals"]["total_estimated_tokens"], 70)

    def test_reported_usage_and_billing_aggregate(self):
        a = write_transcript(self.tmp.name, "usage-a.jsonl", [
            {"role": "assistant", "content": "done one",
             "usage": {"input_tokens": 100, "output_tokens": 10,
                       "cache_read_input_tokens": 40}},
        ])
        b = write_transcript(self.tmp.name, "usage-b.jsonl", [
            {"role": "assistant", "content": "done two",
             "usage": {"input_tokens": 50, "output_tokens": 5}},
            {"role": "user", "content": "next task please"},
        ])
        report = profile_sessions([a, b])
        billing = report["totals"]["billing"]
        self.assertEqual(report["totals"]["reported_usage_turns"], 2)
        self.assertEqual(billing["reported_turns"], 2)
        self.assertEqual(billing["turns"], 3)
        self.assertEqual(billing["cache_read_tokens"], 40)
        self.assertEqual(billing["output_tokens"], 15)
        self.assertIsNone(billing["cache_write_tokens"])
        self.assertEqual(validate_output(report, "sessions"), [])

    def test_empty_session_warns_and_totals_hold(self):
        empty = write_transcript(self.tmp.name, "empty.jsonl", [])
        report = profile_sessions([self.second, empty])
        self.assertEqual(report["totals"]["total_estimated_tokens"], 20)
        self.assertTrue(any("no profiled tokens" in w
                            for w in report["warnings"]))
        self.assertEqual(validate_output(report, "sessions"), [])

    def test_identical_copies_warn(self):
        records = [{"role": "system", "content": SHARED}]
        a = write_transcript(self.tmp.name, "copy-a.jsonl", records)
        b = write_transcript(self.tmp.name, "copy-b.jsonl", records)
        report = profile_sessions([a, b])
        self.assertTrue(any("identical segment occurrences" in w
                            for w in report["warnings"]))

    def test_top_cross_limit(self):
        other_shared = "v" * 40
        a = write_transcript(self.tmp.name, "limit-a.jsonl", [
            {"role": "system", "content": SHARED},
            {"role": "system", "content": other_shared},
        ])
        b = write_transcript(self.tmp.name, "limit-b.jsonl", [
            {"role": "system", "content": SHARED},
            {"role": "system", "content": other_shared},
        ])
        report = profile_sessions([a, b], {"top_cross_limit": 1})
        self.assertEqual(report["cross_session"]["repeated_segments"], 2)
        self.assertEqual(len(report["cross_session"]["top_repeated"]), 1)
        with self.assertRaises(ValueError):
            profile_sessions([a, b], {"top_cross_limit": -1})

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            profile_sessions([self.first])
        with self.assertRaises(ValueError):
            profile_sessions(str(self.first))
        with self.assertRaises(ValueError):
            profile_sessions([self.first, self.first])
        with self.assertRaises(FileNotFoundError):
            profile_sessions([self.first, Path(self.tmp.name) / "missing.jsonl"])
        for options in ({"price_config": {"price_per_million_tokens": 1}},
                        {"user_token_counts": {"total_tokens": 10}},
                        {"tokenizer_command": "python3 counter.py"}):
            with self.assertRaises(ValueError):
                profile_sessions([self.first, self.second], options)

    def test_single_profile_shape_unchanged(self):
        report = profile_transcript(self.first)
        self.assertNotIn("_segment_index", report)
        self.assertEqual(validate_output(report, "profile"), [])

    def test_human_and_markdown_rendering(self):
        report = profile_sessions([self.first, self.second])
        human = render_sessions_human(report)
        self.assertIn("multi session profile: 2 sessions", human)
        self.assertIn("first.jsonl", human)
        self.assertIn("Top segments repeated across sessions", human)
        markdown = render_sessions_markdown(report)
        self.assertIn("multi session summary", markdown)
        # Shareable summary carries no file names, previews or hashes.
        self.assertNotIn("first.jsonl", markdown)
        self.assertNotIn(SHARED, markdown)
        self.assertNotIn(segment_hash(SHARED), markdown)

    def test_schema_file_matches_embedded(self):
        on_disk = json.loads(
            (ROOT / "schemas" / "sessions-0.9.schema.json").read_text())
        self.assertEqual(on_disk, get_schema("sessions"))


class MultiSessionCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.first = write_transcript(self.tmp.name, "one.jsonl", [
            {"role": "system", "content": SHARED},
        ])
        self.second = write_transcript(self.tmp.name, "two.jsonl", [
            {"role": "system", "content": SHARED},
            {"role": "user", "content": ONLY_SECOND},
        ])

    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def test_cli_human_json_markdown_and_alias(self):
        code, out, _ = self.run_cli(
            ["sessions", str(self.first), str(self.second)])
        self.assertEqual(code, 0)
        self.assertIn("multi session profile", out)
        code, out, _ = self.run_cli(
            ["multi-session", str(self.first), str(self.second), "format=json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["mode"], "multi_session")
        self.assertEqual(validate_output(data, "sessions"), [])
        code, out, _ = self.run_cli(
            ["sessions", str(self.first), str(self.second), "format=markdown"])
        self.assertEqual(code, 0)
        self.assertIn("multi session summary", out)
        self.assertNotIn("one.jsonl", out)

    def test_cli_errors(self):
        code, _, err = self.run_cli(["sessions", str(self.first)])
        self.assertEqual(code, 2)
        self.assertIn("Usage: rebill sessions", err)
        code, _, err = self.run_cli(
            ["sessions", str(self.first), str(self.first)])
        self.assertEqual(code, 2)
        self.assertIn("duplicate session file", err)
        code, _, err = self.run_cli(
            ["sessions", str(self.first),
             str(Path(self.tmp.name) / "missing.jsonl")])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)
        code, _, err = self.run_cli(
            ["sessions", str(self.first), str(self.second), "format=flame"])
        self.assertEqual(code, 2)
        self.assertIn("Unknown sessions format", err)
        code, _, err = self.run_cli(
            ["sessions", str(self.first), str(self.second), "limit=many"])
        self.assertEqual(code, 2)
        self.assertIn("Invalid sessions limit", err)

    def test_cli_schema_sessions(self):
        code, out, _ = self.run_cli(["schema", "sessions"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["title"],
                         "RebillGraph multi session output 0.9")
        code, out, _ = self.run_cli(["help"])
        self.assertEqual(code, 0)
        self.assertIn("rebill sessions", out)


if __name__ == "__main__":
    unittest.main()
