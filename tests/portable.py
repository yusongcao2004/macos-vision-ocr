import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "fixtures" / "misplaced.json"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from ocr_image import order_pages


def cli(*args, env=None):
    return subprocess.run(
        [sys.executable, "-B", str(ROOT / "ocr_image.py"), *args],
        capture_output=True, encoding="utf-8", timeout=10, env=env,
    )


def corrected():
    actual = json.loads(SAMPLE.read_text(encoding="utf-8"))
    actual["pages"][0]["lines"][1]["box"][1] = 0.58
    return actual


def check_document(document):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "observed.json"
        path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
        return cli("check", ROOT / "expected.json", path)


class PortableTests(unittest.TestCase):
    def test_misplaced_line(self):
        result = cli("check", ROOT / "expected.json", SAMPLE)
        self.assertEqual(result.returncode, 1)
        for detail in ("columns.png", "Glass jars", "outside"):
            self.assertIn(detail, result.stdout + result.stderr)

    def test_column_order_and_corrected_position(self):
        actual = corrected()
        lines = actual["pages"][0]["lines"]
        lines[:] = [lines[3], lines[0], lines[2], lines[1]]
        ordered = order_pages(actual, 0.5)
        self.assertEqual([line["text"] for line in ordered["pages"][0]["lines"]],
                         ["Paper boats", "Glass jars", "Grüne Töpfe", "Zwölf Gläser"])
        result = check_document(ordered)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_wrong_order(self):
        actual = corrected()
        actual["pages"][0]["lines"].reverse()
        self.assertEqual(check_document(actual).returncode, 1)

    def test_inclusive_decimal_edges(self):
        actual = corrected()
        lines = actual["pages"][0]["lines"]
        lines[0]["box"] = [0.01, 0.21, 0.18, 0.08]  # center on the left edge, 0.10
        lines[1]["box"] = [0.075, 0.46, 0.18, 0.46]  # center on the bottom edge, 0.69
        result = check_document(actual)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines[0]["box"][0] = 0.0099
        self.assertEqual(check_document(actual).returncode, 1)

    def test_decimal_ties_in_reading_order(self):
        actual = corrected()
        lines = actual["pages"][0]["lines"]
        left = {"text": "left", "box": [0.02, 0.04, 0.04, 0.06]}
        right = {"text": "right", "box": [0.01, 0.01, 0.12, 0.02]}
        lines[:] = [right, left]
        order_pages(actual, 0.07)  # right center is exactly on the split
        self.assertEqual(lines, [left, right])
        right["box"] = [0.11, 0.01, 0.12, 0.12]  # both center heights are now 0.07
        order_pages(actual)
        self.assertEqual(lines, [left, right])

    def test_read_with_synthetic_engine_output(self):
        actual = corrected()
        actual["pages"][0]["lines"].reverse()
        with tempfile.TemporaryDirectory() as work:
            engine = Path(work) / "reader"
            engine.write_text(
                '#!/bin/sh\n'
                '[ "$1" = "--languages" ] && [ "$2" = "en-US,de-DE" ] && '
                '[ "$3" = "--" ] && [ "$4" = "columns.png" ] && '
                '[ "$5" = "cover.pdf" ] || exit 2\n'
                'cat "$(dirname "$0")/raw.json"\n', encoding="utf-8")
            engine.chmod(0o700)
            (engine.parent / "raw.json").write_text(json.dumps(actual), encoding="utf-8")
            for encoding in ("ascii", "latin-1"):
                with self.subTest(encoding=encoding):
                    result = cli("read", "--engine", engine, "--split", "0.5",
                                 "--languages", "en-US,de-DE", "columns.png", "cover.pdf",
                                 env=dict(os.environ, PYTHONIOENCODING=encoding))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(check_document(json.loads(result.stdout)).returncode, 0)

    def test_missing_and_extra_pages(self):
        actual = corrected()
        cover = actual["pages"].pop()
        self.assertEqual(check_document(actual).returncode, 1)
        actual["pages"].extend([cover, dict(cover, source="extra.pdf")])
        self.assertEqual(check_document(actual).returncode, 1)

    def test_malformed_box(self):
        actual = corrected()
        actual["pages"][0]["lines"][0]["box"][2] = -0.22
        self.assertNotEqual(check_document(actual).returncode, 0)

    def test_incomplete_command(self):
        self.assertEqual(cli("check").returncode, 2)

    def test_engine_symlink_loop(self):
        with tempfile.TemporaryDirectory() as work:
            engine = Path(work) / "reader"
            engine.symlink_to(engine.name)
            result = cli("read", "--engine", engine, "columns.png")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith("error: "), result.stderr)
        self.assertFalse(result.stdout)

    def test_file_arguments_reach_engine_verbatim(self):
        names = ["", "page.png/", "-two words.png"]
        with tempfile.TemporaryDirectory() as work:
            engine = Path(work) / "echo arguments"
            engine.write_text("#!/bin/sh\nprintf '<%s>\\n' \"$@\" >&2\nexit 2\n", encoding="utf-8")
            engine.chmod(0o700)
            result = cli("read", "--engine", engine, "--", *names)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.splitlines(), [f"<{arg}>" for arg in ["--", *names]])

    def test_deeply_nested_input(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "nested.json"
            depth = sys.getrecursionlimit() + 100
            path.write_text("[" * depth + "]" * depth, encoding="utf-8")
            result = cli("check", ROOT / "expected.json", path)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith("error: "), result.stderr)

    def test_closed_output_pipe(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "observed.json"
            path.write_text(json.dumps(corrected()), encoding="utf-8")
            reader, writer = os.pipe()
            os.close(reader)
            with os.fdopen(writer, "wb") as output:
                result = subprocess.run(
                    [sys.executable, "-B", ROOT / "ocr_image.py", "check", ROOT / "expected.json", path],
                    stdout=output, stderr=subprocess.PIPE, encoding="utf-8", timeout=10,
                )
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith("error: "), result.stderr)
        self.assertNotIn("Exception ignored", result.stderr)


if __name__ == "__main__":
    unittest.main()
