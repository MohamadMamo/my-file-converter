import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import converter

ROOT = Path(__file__).resolve().parent


class ConverterTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.source = self.folder / "input file.csv"
        self.destination = self.folder / "output file.json"

    def run_cli(self):
        return subprocess.run(
            [sys.executable, ROOT / "converter.py", self.source, self.destination],
            capture_output=True,
            encoding="utf-8",
            timeout=10,
        )

    def test_inventory_example(self):
        original = (ROOT / "examples/inventory.csv").read_bytes()
        self.source.write_bytes(original)
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Converted 1 row")
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(
            self.destination.read_text(encoding="utf-8"),
            (ROOT / "examples/inventory.json").read_text(encoding="utf-8"),
        )

    def test_bom_quoted_fields_and_order(self):
        self.source.write_bytes(
            (
                ' id ,note,amount\r\n'
                '007,"He said ""hello""\r\nمرحبا",\r\n'
                '002,  two spaces  ,12.30\r\n'
            ).encode("utf-8-sig")
        )
        self.assertEqual(converter.convert(self.source, self.destination), 2)
        records = json.loads(self.destination.read_text(encoding="utf-8"))
        self.assertEqual(list(records[0]), ["id", "note", "amount"])
        self.assertEqual(
            records,
            [
                {"id": "007", "note": 'He said "hello"\r\nمرحبا', "amount": ""},
                {"id": "002", "note": "  two spaces  ", "amount": "12.30"},
            ],
        )

    def test_header_only(self):
        self.source.write_bytes(b"id,item\n")
        self.assertEqual(converter.convert(self.source, self.destination), 0)
        self.assertEqual(self.destination.read_bytes(), b"[]\n")

    def test_invalid_input_fails_without_leaving_files(self):
        cases = [
            (b"", "Missing CSV header"),
            (b"\n", "Missing CSV header"),
            (b"id,   \n", "Blank header in column 2"),
            (b"id, id \n", "Duplicate header"),
            (b"id,item\n1,ok\n2\n", "line 3: expected 2, got 1"),
            (b"id,item\n1,a,b\n", "line 2: expected 2, got 3"),
            (b'id,item\n1,"first\nsecond"\n2\n', "line 4"),
            (b'id,item\n1,"unfinished', "CSV error near line 2"),
            (b"id,item\n1,\xff\n", "UTF-8"),
        ]
        for data, message in cases:
            with self.subTest(data=data):
                self.source.write_bytes(data)
                result = self.run_cli()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(self.source.read_bytes(), data)
                self.assertEqual(list(self.folder.iterdir()), [self.source])

    def test_missing_source(self):
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(self.source.name, result.stderr)
        self.assertFalse(self.destination.exists())

    def test_same_file(self):
        self.source.write_bytes(b"id\n007\n")
        self.destination = self.source
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("different output file", result.stderr)
        self.assertEqual(self.source.read_bytes(), b"id\n007\n")

    def test_existing_destination(self):
        self.source.write_bytes(b"id\n007\n")
        self.destination.write_bytes(b"keep me")
        result = self.run_cli()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.destination.read_bytes(), b"keep me")

    def test_write_failure_removes_partial_output(self):
        def fail_mid_write(source, output):
            output.write("[")
            output.flush()
            self.assertFalse(self.destination.exists())
            raise OSError("disk full")

        self.source.write_bytes(b"id\n007\n")
        with patch("converter._write_json", fail_mid_write):
            with self.assertRaisesRegex(OSError, "disk full"):
                converter.convert(self.source, self.destination)
        self.assertEqual(list(self.folder.iterdir()), [self.source])
        self.assertEqual(self.source.read_bytes(), b"id\n007\n")

    def test_concurrent_writer_wins_without_being_overwritten(self):
        write_json = converter._write_json

        def simulate_race(source, output):
            count = write_json(source, output)
            self.destination.write_bytes(b"another program")
            return count

        self.source.write_bytes(b"id\n007\n")
        with patch("converter._write_json", simulate_race):
            with self.assertRaises(FileExistsError):
                converter.convert(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"another program")
        self.assertCountEqual(self.folder.iterdir(), [self.source, self.destination])

    def test_large_input(self):
        with self.source.open("w", encoding="utf-8") as stream:
            stream.write("id,item\n")
            for index in range(20_000):
                stream.write(f"{index:05},قلم\n")
        self.assertEqual(converter.convert(self.source, self.destination), 20_000)
        records = json.loads(self.destination.read_text(encoding="utf-8"))
        self.assertEqual(len(records), 20_000)
        self.assertEqual(records[0]["id"], "00000")
        self.assertEqual(records[-1], {"id": "19999", "item": "قلم"})


if __name__ == "__main__":
    unittest.main()
