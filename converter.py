"""Convert tables between CSV, JSON and Excel (.xlsx) using the file extensions."""

import argparse
import csv
import json
import os
from collections.abc import Iterator
from contextlib import closing
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TextIO

from xlsx_io import read_xlsx, write_xlsx

FORMATS = {".csv", ".json", ".xlsx"}
Rows = Iterator[list[str]]


def _headers(row: list[str], format_name: str) -> list[str]:
    if not row:
        raise ValueError(f"Missing {format_name} header row")

    names = [name.strip() for name in row]
    seen = set()
    for column, name in enumerate(names, start=1):
        if not name:
            raise ValueError(f"Blank header in column {column}")
        if name in seen:
            raise ValueError(f"Duplicate header {name!r} in column {column}")
        seen.add(name)
    return names


def _read_csv(stream: TextIO) -> Rows:
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader, [])
        yield header
        for row in reader:
            if len(row) != len(header):
                raise ValueError(
                    f"Wrong column count on CSV line {reader.line_num}: "
                    f"expected {len(header)}, got {len(row)}"
                )
            yield row
    except csv.Error as exc:
        raise ValueError(f"CSV error near line {reader.line_num}: {exc}") from exc


def _json_object(pairs):
    # json.load normally discards earlier entries when a key is repeated.
    record = {}
    for key, value in pairs:
        name = key.strip()
        if name in record:
            raise ValueError(f"Duplicate JSON key {name!r}")
        record[name] = value
    return record


def _invalid_number(token: str):
    raise ValueError(f"Invalid JSON number {token!r}")


def _read_json(stream: TextIO) -> Rows:
    try:
        records = json.load(
            stream,
            object_pairs_hook=_json_object,
            parse_int=str,
            parse_float=str,
            parse_constant=_invalid_number,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    except RecursionError as exc:
        raise ValueError("JSON is too deeply nested") from exc

    if not isinstance(records, list) or not records or not isinstance(records[0], dict):
        raise ValueError("Expected a nonempty JSON array of objects to infer columns")
    names = list(records[0])
    yield names
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict) or record.keys() != records[0].keys():
            raise ValueError(f"JSON row {index} must have the same keys as row 1")
        row = []
        for name in names:
            value = record[name]
            if isinstance(value, (list, dict)):
                raise ValueError(f"Nested value in JSON row {index}, column {name!r}")
            if value is None:
                value = ""
            elif isinstance(value, bool):
                value = "true" if value else "false"
            row.append(value)
        yield row


def _read_rows(path: Path, sheet: str | None) -> Rows:
    if path.suffix.lower() == ".xlsx":
        yield from read_xlsx(path, sheet)
        return
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            if path.suffix.lower() == ".csv":
                yield from _read_csv(stream)
            else:
                yield from _read_json(stream)
    except UnicodeDecodeError as exc:
        raise ValueError(f"Input must be UTF-8: {path.name}") from exc


def _write_json(rows: Rows, output: TextIO) -> int:
    names = next(rows)
    output.write("[")
    count = 0
    for row in rows:
        obj = dict(zip(names, row, strict=True))
        record = json.dumps(obj, ensure_ascii=False, indent=2)
        if count:
            output.write(",")
        output.write("\n  " + record.replace("\n", "\n  "))
        count += 1
    output.write("\n]\n" if count else "]\n")
    return count


def _write_csv(rows: Rows, output: TextIO) -> int:
    writer = csv.writer(output)
    writer.writerow(next(rows))
    count = 0
    for count, row in enumerate(rows, start=1):
        writer.writerow(row)
    return count


def _write_rows(rows: Rows, path: Path) -> int:
    if path.suffix == ".xlsx":
        return write_xlsx(rows, path)
    with path.open("x", encoding="utf-8", newline="") as output:
        if path.suffix == ".csv":
            return _write_csv(rows, output)
        return _write_json(rows, output)


def convert(source: Path, destination: Path, *, sheet: str | None = None) -> int:
    """Convert a table into a new file and return the number of data rows."""
    if source == destination:
        raise ValueError("Choose a different output file from the input")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output already exists: {destination}")

    src, dst = source.suffix.lower(), destination.suffix.lower()
    if src not in FORMATS or dst not in FORMATS or src == dst:
        raise ValueError("Choose two different formats from .csv, .json and .xlsx")
    if sheet is not None and src != ".xlsx":
        raise ValueError("--sheet only applies to .xlsx input")

    with TemporaryDirectory(dir=destination.parent) as directory:
        staged = Path(directory) / f"output{dst}"
        with closing(_read_rows(source, sheet)) as rows:
            names = _headers(next(rows, []), src[1:].upper())
            count = _write_rows(chain([names], rows), staged)

        # A competing writer could have created the destination while we read.
        # Windows rename refuses to replace it. POSIX rename would overwrite it.
        if os.name == "nt":
            staged.rename(destination)
        else:
            destination.hardlink_to(staged)
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="input .csv, .json or .xlsx file")
    parser.add_argument("destination", type=Path, help="new file in a different format")
    parser.add_argument("--sheet", help="Excel worksheet name (default: first sheet)")
    args = parser.parse_args()
    try:
        count = convert(args.source, args.destination, sheet=args.sheet)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Converted {count} {'row' if count == 1 else 'rows'}")


if __name__ == "__main__":
    main()
