"""HTML report polish: print layout, checklist and structure.

Synthetic data only. The exported report must stay standalone: no
scripts, no external assets and no network references, so it works
offline and can be printed as a plain summary.
"""
import json
import re
import tempfile
import unittest
from pathlib import Path

from rebillgraph import profile_transcript, render_html

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "synthetic-transcript.jsonl"


def write_rows(directory, rows, name="transcript.jsonl"):
    path = Path(directory) / name
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8")
    return path


class HtmlPolishTests(unittest.TestCase):
    def setUp(self):
        self.page = render_html(profile_transcript(EXAMPLE))

    def test_print_layout_rules_present(self):
        for needle in ("@media print", "@page{margin:15mm}",
                       ".skip,nav{display:none}",
                       "break-inside:avoid",
                       "thead{display:table-header-group}",
                       "body{color:#000;background:#fff"):
            self.assertIn(needle, self.page)

    def test_redaction_checklist_with_labelled_checkboxes(self):
        self.assertIn("Before sharing: redaction checklist", self.page)
        self.assertIn("pattern based and is not a guarantee", self.page)
        boxes = re.findall(r'<input type="checkbox" id="(share\d+)">',
                           self.page)
        self.assertEqual(len(boxes), 5)
        for box in boxes:
            self.assertIn('<label for="%s">' % box, self.page)
        self.assertEqual(len(set(boxes)), len(boxes))

    def test_heading_order_and_contents_anchors_resolve(self):
        levels = [int(level) for level
                  in re.findall(r"<h([1-6])[\s>]", self.page)]
        self.assertEqual(levels[0], 1)
        self.assertEqual(levels.count(1), 1)
        for previous, current in zip(levels, levels[1:]):
            self.assertLessEqual(current, previous + 1)
        ids = set(re.findall(r'id="([^"]+)"', self.page))
        anchors = re.findall(r'href="#([^"]+)"', self.page)
        self.assertTrue(anchors)
        for anchor in anchors:
            self.assertIn(anchor, ids)

    def test_summary_metrics_and_share_bars_repeat_text_values(self):
        self.assertIn('<dl class="metrics">', self.page)
        self.assertIn("<dt>Total estimated tokens</dt><dd>254</dd>",
                      self.page)
        self.assertIn("25.2% of estimated total", self.page)
        widths = [float(w) for w in
                  re.findall(r'style="width:([0-9.]+)%"', self.page)]
        self.assertTrue(widths)
        for width in widths:
            self.assertGreaterEqual(width, 0.0)
            self.assertLessEqual(width, 100.0)
        # Bars are decoration only: the share stays as table text.
        self.assertIn('aria-hidden="true"', self.page)
        self.assertIn("26.8%", self.page)

    def test_no_scripts_or_external_references(self):
        lowered = self.page.lower()
        for needle in ("<script", "http://", "https://", "src=",
                       "@import", "url("):
            self.assertNotIn(needle, lowered)

    def test_thousand_separators_for_large_counts(self):
        rows = [{"role": "user", "content": "word " * 2000},
                {"role": "assistant", "content": "reply " * 2000}]
        with tempfile.TemporaryDirectory() as directory:
            page = render_html(profile_transcript(
                write_rows(directory, rows)))
        self.assertRegex(page, r"<dd>\d{1,3},\d{3}</dd>")

    def test_long_paths_long_words_and_html_are_escaped(self):
        long_word = "x" * 300
        rows = [{"role": "user",
                 "content": "<script>alert(1)</script> " + long_word},
                {"role": "user",
                 "content": "<script>alert(1)</script> " + long_word}]
        name = "a very long transcript name " + "y" * 80 + ".jsonl"
        with tempfile.TemporaryDirectory() as directory:
            page = render_html(profile_transcript(
                write_rows(directory, rows, name=name)))
        self.assertIn("overflow-wrap:anywhere", page)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn(long_word[:60], page)

    def test_footer_states_local_estimate_limits(self):
        self.assertIn("Generated locally by RebillGraph 0.9.0 (alpha)",
                      self.page)
        self.assertIn("No network, no telemetry", self.page)
        self.assertIn("not automatic proof of waste", self.page)


if __name__ == "__main__":
    unittest.main()
