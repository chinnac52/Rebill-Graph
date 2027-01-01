import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNTHETIC = ROOT / "examples" / "synthetic-transcript.jsonl"


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def run_check(max_share, fmt):
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src")
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "rebillgraph",
            "check",
            str(SYNTHETIC),
            f"max-rebilled-share={max_share}",
            f"format={fmt}",
        ],
        capture_output=True,
        text=True,
        env=env,
        cwd=ROOT,
        timeout=60,
    )


def simulate_action(max_share):
    """Mirror action.yml: main check, then Markdown summary append.

    Returns (main exit code, summary text). The summary run must
    never change the main exit code.
    """
    main = run_check(max_share, "annotations")
    with tempfile.TemporaryDirectory() as tmp:
        summary_path = Path(tmp) / "summary.md"
        summary_run = run_check(max_share, "markdown")
        summary_path.write_text(summary_run.stdout, encoding="utf-8")
        summary = summary_path.read_text(encoding="utf-8")
    return main, summary


class GithubActionDemoTests(unittest.TestCase):
    def test_demo_workflow_uses_local_action_read_only(self):
        demo = read("examples/github-actions-demo.yml")
        self.assertIn("uses: ./", demo)
        self.assertIn("permissions:\n  contents: read", demo)
        self.assertIn("examples/synthetic-transcript.jsonl", demo)
        self.assertIn("examples/synthetic-transcript-after.jsonl", demo)
        self.assertIn('max-rebilled-share: "0.30"', demo)
        self.assertIn('step-summary: "true"', demo)
        self.assertNotIn("secrets.", demo)
        self.assertNotIn("pull-requests: write", demo)
        self.assertNotIn("contents: write", demo)

    def test_downstream_example_uses_composite_action(self):
        example = read("examples/github-actions.example.yml")
        self.assertIn("uses: chinnac52/Rebill-Graph@", example)
        self.assertIn("permissions:\n  contents: read", example)
        self.assertIn("Never commit or upload a real private transcript", example)
        self.assertNotIn("pip install", example)
        self.assertNotIn("secrets.", example)

    def test_action_inputs_pass_through_environment(self):
        action = read("action.yml")
        run_block = action.split("run: |", 1)[1]
        self.assertNotIn("${{ inputs.", run_block)
        for name in ("TRANSCRIPT", "MAX_REBILLED_SHARE", "OUTPUT_FORMAT", "STEP_SUMMARY"):
            self.assertIn(name, action)
        self.assertIn("GITHUB_STEP_SUMMARY", action)

    def test_synthetic_demo_passes_budget_with_aggregate_summary(self):
        main, summary = simulate_action("0.30")
        self.assertEqual(main.returncode, 0, main.stderr)
        self.assertIn("budget check: passed", summary)
        self.assertIn("25.2%", summary)
        self.assertIn("254", summary)
        # Aggregate only: no transcript content, no source path.
        self.assertNotIn("coding agent", summary)
        self.assertNotIn("parser_test", summary)
        self.assertNotIn("synthetic-transcript", summary)

    def test_stricter_budget_fails_but_summary_still_written(self):
        main, summary = simulate_action("0.10")
        self.assertEqual(main.returncode, 1, main.stderr)
        self.assertIn("exceeds", main.stdout)
        self.assertIn("25.2%", summary)
        self.assertNotIn("coding agent", summary)

    def test_docs_describe_demo_and_local_proof_limits(self):
        integrations = read("docs/integrations.md")
        self.assertIn("examples/github-actions-demo.yml", integrations)
        self.assertIn("25.2 percent", integrations)
        self.assertIn("not been run as a public marketplace action", integrations)
        tutorials = read("docs/integration-tutorials.md")
        self.assertIn("github-actions-demo.yml", tutorials)
        self.assertIn("step-summary", tutorials)


if __name__ == "__main__":
    unittest.main()
