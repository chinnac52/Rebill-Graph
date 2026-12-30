import json
import tempfile
import unittest
from pathlib import Path

from rebillgraph import profile_sessions, render_sessions_human
from rebillgraph import render_sessions_markdown, validate_output
from rebillgraph.core import (check_budget, normalize_record,
                              profile_transcript, render_human,
                              render_markdown)


def write_transcript(directory, name, records):
    path = Path(directory) / name
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8")
    return path


def tool_use(name, command):
    return {"type": "assistant", "message": {
        "role": "assistant",
        "content": [{"type": "tool_use", "name": name,
                     "input": {"command": command}}]}}


class ToolCallLabelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def profile(self, records, name="transcript.jsonl"):
        return profile_transcript(
            write_transcript(self.tmp.name, name, records))

    def test_distinct_calls_same_tool_are_not_rebilled(self):
        records = [{"role": "user",
                    "content": "Fix the failing parser tests in the "
                               "repository please."}]
        for i in range(20):
            records.append(tool_use("Bash", "run distinct check %d" % i))
            records.append({"type": "user", "message": {
                "role": "user",
                "content": [{"type": "tool_result", "content":
                             "Distinct output %d: check %d finished with "
                             "unique detail alpha%d beta%d gamma%d."
                             % (i, i, i, i, i)}]}})
        report = self.profile(records)
        # Totals and categories keep the label estimate, so the total
        # is unchanged. Only the repeat evidence goes away: before
        # this change the label alone reported 76 rebilled tokens,
        # 15.7 percent of the total, as the only repeated segment.
        self.assertEqual(report["total_estimated_tokens"], 484)
        self.assertEqual(report["categories"]["assistant"]["segments"], 20)
        self.assertEqual(
            report["categories"]["assistant"]["estimated_tokens"], 80)
        self.assertEqual(report["rebilled"]["repeated_segments"], 0)
        self.assertEqual(report["rebilled"]["rebilled_estimated_tokens"], 0)
        self.assertEqual(report["rebilled"]["top_repeated"], [])
        self.assertEqual(report["unique_segments"], 21)
        labels = report["tool_call_labels"]
        self.assertEqual(labels["calls"], 20)
        self.assertEqual(labels["distinct_tools"], 1)
        self.assertEqual(labels["estimated_tokens"], 80)
        self.assertEqual(labels["top_tools"],
                         [{"name": "Bash", "calls": 20,
                           "estimated_tokens": 80}])
        self.assertEqual(validate_output(report, "profile"), [])
        human = render_human(report)
        self.assertIn("Tool call labels: 20 calls to 1 tools (Bash x20)",
                      human)
        markdown = render_markdown(report)
        self.assertIn(
            "| Tool call labels excluded from repeat evidence | 20 calls |",
            markdown)
        self.assertNotIn("Bash", markdown)

    def test_all_structured_shapes_are_tagged(self):
        shapes = [
            {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Read", "input": {"n": 1}}]},
            {"role": "assistant", "content": None, "tool_calls": [
                {"function": {"name": "Read", "arguments": "{}"}}]},
            {"type": "response_item", "payload": {
                "type": "function_call", "name": "Read",
                "arguments": "{}"}},
        ]
        for record in shapes:
            turns = normalize_record(record)
            self.assertEqual(len(turns), 1)
            self.assertTrue(turns[0]["tool_call_label"])
            self.assertEqual(turns[0]["tool_name"], "Read")
            self.assertEqual(turns[0]["text"], "Tool call: Read")
        report = self.profile(shapes * 3)
        self.assertEqual(report["tool_call_labels"]["calls"], 9)
        self.assertEqual(report["rebilled"]["rebilled_estimated_tokens"], 0)

    def test_mcp_label_is_not_schema_or_attribution_noise(self):
        records = [
            {"role": "assistant", "content": None, "tool_calls": [
                {"function": {
                    "name": "mcp__github__search_code",
                    "arguments": json.dumps({"q": "query %d" % i})}}]}
            for i in range(10)
        ]
        report = self.profile(records)
        # Before this change this reported 81 rebilled tokens, a 90
        # percent rebilled share, and counted every label as an MCP
        # schema segment.
        self.assertEqual(report["rebilled"]["share_of_estimated_tokens"], 0)
        self.assertTrue(check_budget(report, max_rebilled_share=0.05)["passed"])
        mcp = report["analysis"]["mcp_overhead"]
        self.assertEqual(mcp["top_tools"], [])
        self.assertEqual(mcp["schema_segments"], 0)
        self.assertEqual(mcp["schema_rebilled_estimated_tokens"], 0)
        self.assertEqual(report["near_duplicates"]["groups"], [])
        # The call count signal survives in the aggregate.
        self.assertEqual(report["tool_call_labels"]["top_tools"][0]["name"],
                         "mcp__github__search_code")
        self.assertEqual(report["tool_call_labels"]["calls"], 10)

    def test_genuine_text_with_same_wording_still_repeats(self):
        # Exclusion is by structured origin, not by text matching, so
        # real assistant text is profiled like any other segment.
        report = self.profile([
            {"role": "assistant", "content": "Tool call: Bash"},
            {"role": "assistant", "content": "Tool call: Bash"},
            {"role": "assistant", "content": "Tool call: Bash"},
        ])
        self.assertEqual(report["tool_call_labels"]["calls"], 0)
        self.assertEqual(report["rebilled"]["repeated_segments"], 1)
        self.assertEqual(report["rebilled"]["rebilled_estimated_tokens"], 8)

    def test_repeated_tool_output_still_detected_beside_labels(self):
        log = "Parser failed at line forty two with token NUMBER."
        records = []
        for i in range(3):
            records.append(tool_use("Bash", "run tests attempt %d" % i))
            records.append({"role": "tool", "content": log})
        report = self.profile(records)
        self.assertEqual(report["tool_call_labels"]["calls"], 3)
        self.assertEqual(report["rebilled"]["repeated_segments"], 1)
        top = report["rebilled"]["top_repeated"][0]
        self.assertEqual(top["category"], "tool_output")
        self.assertEqual(top["preview"], log)

    def test_labels_do_not_count_as_compaction_reread(self):
        records = [tool_use("Bash", "first check"),
                   {"role": "compaction",
                    "content": "Compaction summary: parser bug isolated."},
                   tool_use("Bash", "second check")]
        report = self.profile(records)
        self.assertEqual(report["compaction_reread"]["reread_segments"], 0)
        self.assertEqual(report["tool_call_labels"]["calls"], 2)

    def test_identical_calls_are_not_claimed_as_repeats(self):
        # Arguments are not profiled, so the profiler cannot tell an
        # identical call from a different one and must not claim
        # either. The limitation says so in the report.
        report = self.profile([tool_use("Bash", "make test")] * 3)
        self.assertEqual(report["rebilled"]["rebilled_estimated_tokens"], 0)
        self.assertTrue(any("identical calls are not flagged" in item
                            for item in report["limitations"]))

    def test_malformed_names_become_safe_unknown_labels(self):
        report = self.profile([
            {"role": "assistant", "content": None, "tool_calls": [
                {"function": "not-a-dict"}, {"name": None}, "junk"]},
            tool_use("Bad\x1b[31mName", "check"),
        ])
        labels = report["tool_call_labels"]
        self.assertEqual(labels["calls"], 4)
        names = [item["name"] for item in labels["top_tools"]]
        self.assertIn("unknown", names)
        self.assertNotIn("\x1b", "".join(names))
        self.assertNotIn("\x1b", render_human(report))
        self.assertEqual(validate_output(report, "profile"), [])

    def test_same_tool_across_sessions_is_not_cross_repeat(self):
        shared = "s" * 40
        first = write_transcript(self.tmp.name, "first.jsonl", [
            {"role": "system", "content": shared},
            tool_use("Bash", "session one check"),
            tool_use("Bash", "session one other check"),
        ])
        second = write_transcript(self.tmp.name, "second.jsonl", [
            {"role": "system", "content": shared},
            tool_use("Bash", "session two check"),
        ])
        report = profile_sessions([first, second])
        cross = report["cross_session"]
        self.assertEqual(cross["repeated_segments"], 1)
        self.assertEqual(cross["top_repeated"][0]["preview"], shared)
        totals = report["totals"]
        self.assertEqual(totals["tool_call_labels"]["calls"], 3)
        self.assertEqual(totals["tool_call_labels"]["estimated_tokens"], 12)
        self.assertEqual(
            [s["tool_call_labels"]["calls"] for s in report["sessions"]],
            [2, 1])
        # Segment occurrences count profiled segments only, so the
        # three labels are not in it. Category and total tokens do
        # include them.
        self.assertEqual(totals["segment_occurrences"], 2)
        self.assertEqual(totals["unique_segments"], 1)
        self.assertEqual(validate_output(report, "sessions"), [])
        self.assertIn("Tool call labels: 3 calls",
                      render_sessions_human(report))
        markdown = render_sessions_markdown(report)
        self.assertIn(
            "| Tool call labels excluded from repeat evidence | 3 calls |",
            markdown)
        self.assertNotIn("Bash", markdown)


if __name__ == "__main__":
    unittest.main()
