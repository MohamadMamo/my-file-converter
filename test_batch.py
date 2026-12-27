import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from batch import convert_batch


class BatchTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.output = self.folder / "converted"

    def test_conflicts_in_input_order_and_existing_files(self):
        self.output.mkdir()
        original = self.output / "item.json"
        original.write_bytes(b"keep")
        files = []
        for i in range(3):
            source = self.folder / str(i) / "item.csv"
            source.parent.mkdir()
            source.write_bytes(f"id\n00{i}\n".encode())
            files.append(source)
        results = list(convert_batch(files, self.output, "json", jobs=2))
        self.assertEqual(len(results), 3)
        self.assertEqual(original.read_bytes(), b"keep")
        for i in range(3):
            path = self.output / f"item ({i + 2}).json"
            self.assertEqual(json.loads(path.read_bytes()), [{"id": f"00{i}"}])

    def test_cli_partial_failure_and_success(self):
        ok = self.folder / "good file.csv"
        ok.write_bytes(b"id\n007\n")
        bad = self.folder / "bad.csv"
        bad.write_bytes(b"id,item\n007")
        cmd = [
            sys.executable, Path(__file__).with_name("batch.py"),
            "--to", "json", "-o", self.output, "--jobs", "1",
        ]
        result = subprocess.run([*cmd, bad, ok], text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 1)
        self.assertIn("bad.csv", result.stderr)
        self.assertIn("Converted 1 of 2 files", result.stdout)
        self.assertFalse((self.output / "bad.json").exists())
        self.assertEqual(json.loads((self.output / "good file.json").read_bytes()),
                         [{"id": "007"}])
        subprocess.run([*cmd, ok], capture_output=True, check=True, timeout=15)
        self.assertTrue((self.output / "good file (2).json").exists())

    def test_mixed_formats_and_sheet_routing(self):
        files = [self.folder / name for name in ("in.csv", "book.XLSX", "other.json")]
        with patch("batch.convert", return_value=2) as convert:
            results = list(convert_batch(files, self.output, "json", sheet="Orders"))
        self.assertEqual(len(results), 3)
        self.assertEqual(sum(r.count for r in results), 4)
        self.assertEqual(sum(bool(r.error) for r in results), 1)
        convert.assert_any_call(files[0], self.output / "in.json", sheet=None)
        convert.assert_any_call(files[1], self.output / "book.json", sheet="Orders")

    def test_reject_bad_options(self):
        for target, jobs in [("pdf", 1), ("csv", 0)]:
            with self.assertRaises(ValueError):
                list(convert_batch([], self.output, target, jobs=jobs))
        self.assertFalse(self.output.exists())
