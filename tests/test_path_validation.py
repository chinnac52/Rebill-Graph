"""Path validation tests for user named input and report output paths.

A local tool must read the transcript the user names, including one
outside the working directory. It must not open directories, devices
or FIFOs as transcripts, and HTML export must not overwrite arbitrary
files through a crafted output argument.
"""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rebillgraph.cli import main  # noqa: E402
from rebillgraph.core import load_input, profile_transcript  # noqa: E402
from rebillgraph.sessions import profile_sessions  # noqa: E402

TRANSCRIPT = (
    '{"role": "user", "content": "hello"}\n'
    '{"role": "assistant", "content": "hello again"}\n'
)


def write_transcript(directory, name="transcript.jsonl"):
    path = Path(directory) / name
    path.write_text(TRANSCRIPT, encoding="utf-8")
    return path


def run_cli(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class InputPathTests(unittest.TestCase):
    def test_profile_outside_working_directory_still_works(self):
        with tempfile.TemporaryDirectory() as directory:
            path = write_transcript(directory)
            code, out, err = run_cli(["profile", str(path)])
            self.assertEqual(code, 0, err)
            self.assertIn("transcript.jsonl", out)

    def test_directory_is_refused_not_opened(self):
        with tempfile.TemporaryDirectory() as directory:
            code, _, err = run_cli(["profile", directory])
            self.assertEqual(code, 2)
            self.assertIn("directory", err)
            with self.assertRaises(IsADirectoryError):
                load_input(directory)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs mkfifo")
    def test_fifo_is_refused_without_blocking(self):
        with tempfile.TemporaryDirectory() as directory:
            fifo = Path(directory) / "pipe.jsonl"
            os.mkfifo(fifo)
            code, _, err = run_cli(["profile", str(fifo)])
            self.assertEqual(code, 2)
            self.assertIn("not a regular file", err)
            with self.assertRaises(ValueError):
                profile_transcript(fifo)

    def test_null_byte_path_is_refused(self):
        code, _, err = run_cli(["profile", "bad\x00name.jsonl"])
        self.assertEqual(code, 2)
        self.assertIn("null byte", err)

    def test_sessions_refuse_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            first = write_transcript(directory, "one.jsonl")
            with self.assertRaises((ValueError, IsADirectoryError)):
                profile_sessions([first, directory])


class ExportPathTests(unittest.TestCase):
    def test_export_html_in_nested_directory_works(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_transcript(directory)
            output = Path(directory) / "nested" / "report.html"
            code, _, err = run_cli(["export", str(source), str(output)])
            self.assertEqual(code, 0, err)
            self.assertIn("RebillGraph report",
                          output.read_text(encoding="utf-8"))

    def test_export_refuses_non_html_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_transcript(directory)
            victim = Path(directory) / "config.txt"
            victim.write_text("keep me\n", encoding="utf-8")
            code, _, err = run_cli(["export", str(source), str(victim)])
            self.assertEqual(code, 2)
            self.assertIn(".html", err)
            self.assertEqual(victim.read_text(encoding="utf-8"), "keep me\n")

    def test_export_refuses_traversal_to_non_html(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_transcript(directory)
            escape = str(Path(directory) / "sub" / ".." / "escape.txt")
            code, _, err = run_cli(["export", str(source), escape])
            self.assertEqual(code, 2)
            self.assertFalse((Path(directory) / "escape.txt").exists())

    def test_export_refuses_symlink_output(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_transcript(directory)
            target = Path(directory) / "target.html"
            target.write_text("keep me\n", encoding="utf-8")
            link = Path(directory) / "report.html"
            try:
                link.symlink_to(target)
            except OSError:
                self.skipTest("symlinks unavailable")
            code, _, err = run_cli(["export", str(source), str(link)])
            self.assertEqual(code, 2)
            self.assertIn("symlink", err)
            self.assertEqual(target.read_text(encoding="utf-8"), "keep me\n")

    def test_export_refuses_source_overwrite_via_dotdot(self):
        with tempfile.TemporaryDirectory() as directory:
            source = write_transcript(directory, "report.html")
            alias = str(Path(directory) / "sub" / ".." / "report.html")
            code, _, err = run_cli(["export", str(source), alias])
            self.assertEqual(code, 2)
            self.assertIn("overwrite", err)
            self.assertEqual(source.read_text(encoding="utf-8"), TRANSCRIPT)


if __name__ == "__main__":
    unittest.main()
