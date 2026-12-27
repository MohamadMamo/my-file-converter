import csv
import json
import subprocess
import sys
import unittest
from datetime import date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory

from converter import convert

try:
    import openpyxl
except ImportError:
    openpyxl = None

ROOT = Path(__file__).resolve().parent


class FileTestCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.csv = self.folder / "inventory.CSV"
        self.json = self.folder / "inventory.JSON"
        self.xlsx = self.folder / "inventory.XLSX"

    def read_csv(self):
        with self.csv.open(encoding="utf-8", newline="") as stream:
            return list(csv.reader(stream))

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, ROOT / "converter.py", *args],
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )


class JsonAndFormatTests(FileTestCase):
    def test_json_to_csv_matches_example(self):
        result = self.run_cli(ROOT / "examples/inventory.json", self.csv)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "Converted 1 row")
        self.assertEqual(
            self.csv.read_text(encoding="utf-8"),
            (ROOT / "examples/inventory.csv").read_text(encoding="utf-8"),
        )

    def test_json_scalars_and_reordered_keys(self):
        self.json.write_text(
            '[{" id ": "007", "price": 12.30, "paid": true, "note": null},'
            ' {"note": "مرحبا", "paid": false, "id": 12345678901234567890,'
            ' "price": 1.2e+03}]',
            encoding="utf-8-sig",
        )
        self.assertEqual(convert(self.json, self.csv), 2)
        self.assertEqual(
            self.read_csv(),
            [
                ["id", "price", "paid", "note"],
                ["007", "12.30", "true", ""],
                ["12345678901234567890", "1.2e+03", "false", "مرحبا"],
            ],
        )

    def test_csv_json_round_trip(self):
        original = [
            ["id", "name", "note"],
            ["001", "حامل, هاتف", 'She said "hi"\r\nnext line'],
            ["", " padded ", "one\rtwo"],
        ]
        with self.csv.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(original)
        self.assertEqual(convert(self.csv, self.json), 2)
        self.csv.unlink()
        self.assertEqual(convert(self.json, self.csv), 2)
        self.assertEqual(self.read_csv(), original)

    def test_invalid_json_does_not_create_output(self):
        cases = [
            (b"[", "Invalid JSON"),
            (b"[\xff]", "UTF-8"),
            (b"[]", "nonempty JSON array"),
            (b'{"id": 1}', "array of objects"),
            (b"[1]", "array of objects"),
            (b"[{}]", "Missing JSON header"),
            (b'[{" ":1}]', "Blank header"),
            (b'[{"a":1,"a":2}]', "Duplicate JSON key"),
            (b'[{"a":1," a ":2}]', "Duplicate JSON key"),
            (b'[{"a":1},{"b":2}]', "same keys"),
            (b'[{"a":1},{"a":1,"b":2}]', "same keys"),
            (b'[{"a":1},null]', "JSON row 2"),
            (b'[{"a":[1]}]', "Nested value"),
            (b'[{"a":{}}]', "Nested value"),
            (b'[{"a": NaN}]', "Invalid JSON number"),
        ]
        for raw, message in cases:
            with self.subTest(raw=raw):
                self.json.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, message):
                    convert(self.json, self.csv)
                self.assertEqual(self.json.read_bytes(), raw)
                self.assertEqual(list(self.folder.iterdir()), [self.json])

    def test_reject_unsupported_formats_and_misplaced_sheet(self):
        self.csv.write_bytes(b"id\n001\n")
        for suffix in [".xls", ".txt", ".csv", ""]:
            with self.subTest(suffix=suffix):
                with self.assertRaisesRegex(ValueError, "different formats"):
                    convert(self.csv, self.folder / ("other" + suffix))
        result = self.run_cli(self.csv, self.json, "--sheet", "Data")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--sheet only applies", result.stderr)
        self.assertEqual(list(self.folder.iterdir()), [self.csv])

    def test_without_excel_dependencies(self):
        source = ROOT / "examples/inventory.json"
        cmd = [sys.executable, "-S", ROOT / "converter.py", source]
        subprocess.run([*cmd, self.csv], check=True, capture_output=True, timeout=10)
        result = subprocess.run(
            [*cmd, self.xlsx], capture_output=True, text=True, timeout=10
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requirements-excel.txt", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse(self.xlsx.exists())


@unittest.skipUnless(openpyxl, "Install requirements-excel.txt for Excel tests")
class ExcelTests(FileTestCase):
    def test_csv_excel_json_round_trip(self):
        rows = [
            ["id", "اسم", "note"],
            ["007", "حامل, هاتف", 'first\r\n"second"'],
            ["008", "  spaces  ", ""],
            ["", "", ""],
        ]
        with self.csv.open("w", encoding="utf-8", newline="") as stream:
            csv.writer(stream).writerows(rows)
        self.assertEqual(convert(self.csv, self.xlsx), 3)
        self.assertEqual(convert(self.xlsx, self.json), 3)
        self.assertEqual(
            json.loads(self.json.read_text(encoding="utf-8")),
            [dict(zip(rows[0], row)) for row in rows[1:]],
        )

    def test_json_excel_csv_preserves_literal_text(self):
        self.json.write_text(
            '[{"=header":"=1+1","id":"001","error":"#N/A"}]', encoding="utf-8"
        )
        self.assertEqual(convert(self.json, self.xlsx), 1)
        with self.xlsx.open("rb") as stream:
            book = openpyxl.load_workbook(stream)
            try:
                self.assertEqual(book.active.freeze_panes, "A2")
                self.assertEqual(book.active.auto_filter.ref, "A1:C2")
                for row in book.active:
                    self.assertTrue(all(cell.data_type == "s" for cell in row))
            finally:
                book.close()
        self.assertEqual(convert(self.xlsx, self.csv), 1)
        self.assertEqual(
            self.read_csv(), [["=header", "id", "error"], ["=1+1", "001", "#N/A"]]
        )

    def test_worksheet_selection_types_and_missing_cells(self):
        book = openpyxl.Workbook()
        book.active.append(["id"])
        book.active.append(["first"])
        sheet = book.create_sheet("Work orders")
        sheet.append(["date", "time", "timestamp", "price", "paid", "note"])
        sheet.append(
            [date(2026, 1, 2), time(9, 30), datetime(2026, 1, 2, 9), 2.5, True]
        )
        sheet.append([None, None, datetime(2026, 1, 3, 0, 0)])
        book.save(self.xlsx)
        book.close()
        self.assertEqual(convert(self.xlsx, self.json), 1)
        self.assertEqual(json.loads(self.json.read_bytes()), [{"id": "first"}])
        result = self.run_cli(self.xlsx, self.csv, "--sheet", "Work orders")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self.read_csv()[1],
            ["2026-01-02", "09:30:00", "2026-01-02T09:00:00", "2.5", "true", ""],
        )
        self.assertEqual(self.read_csv()[2][2], "2026-01-03T00:00:00")
        with self.assertRaisesRegex(ValueError, "Unknown worksheet.*Work orders"):
            convert(self.xlsx, self.folder / "other.json", sheet="Missing")

    def test_header_only(self):
        self.csv.write_bytes(b"id,item\n")
        self.assertEqual(convert(self.csv, self.xlsx), 0)
        self.assertEqual(convert(self.xlsx, self.json), 0)
        self.assertEqual(self.json.read_bytes(), b"[]\n")

    def test_invalid_workbook_and_invalid_cells(self):
        self.xlsx.write_bytes(b"not an Excel file")
        with self.assertRaisesRegex(ValueError, "Invalid Excel workbook"):
            convert(self.xlsx, self.csv)
        for data, message in [
            ([], "Missing XLSX header"),
            ([["id", " id "]], "Duplicate header"),
            ([["id"], ["1", "unlabelled"]], "row 2"),
            ([["id"], ["=1+1"]], "Formula in A2"),
        ]:
            with self.subTest(data=data):
                book = openpyxl.Workbook()
                for row in data:
                    book.active.append(row)
                book.save(self.xlsx)
                book.close()
                with self.assertRaisesRegex(ValueError, message):
                    convert(self.xlsx, self.csv)
                self.assertEqual(list(self.folder.iterdir()), [self.xlsx])

    def test_reject_truncation_and_invalid_characters(self):
        for value in ["x" * 32768, "a\x00b", "\uffff"]:
            with self.subTest(length=len(value)):
                self.json.write_text(json.dumps([{"item": value}]), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Excel cell A2"):
                    convert(self.json, self.xlsx)
                self.assertEqual(list(self.folder.iterdir()), [self.json])


if __name__ == "__main__":
    unittest.main()
