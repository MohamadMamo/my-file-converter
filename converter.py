"""Convert a UTF-8 CSV file to a JSON array, one record at a time."""

import argparse
import csv
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TextIO


def _headers(row: list[str]) -> list[str]:
    if not row:
        raise ValueError("Missing CSV header row")

    names = [name.strip() for name in row]
    seen = set()
    for column, name in enumerate(names, start=1):
        if not name:
            raise ValueError(f"Blank header in column {column}")
        if name in seen:
            raise ValueError(f"Duplicate header {name!r} in column {column}")
        seen.add(name)
    return names


def _write_json(source: TextIO, output: TextIO) -> int:
    reader = csv.reader(source, strict=True)
    try:
        names = _headers(next(reader, []))
        output.write("[")
        count = 0
        for row in reader:
            if len(row) != len(names):
                raise ValueError(
                    f"Wrong column count on CSV line {reader.line_num}: "
                    f"expected {len(names)}, got {len(row)}"
                )
            record = json.dumps(dict(zip(names, row)), ensure_ascii=False, indent=2)
            if count:
                output.write(",")
            output.write("\n  " + record.replace("\n", "\n  "))
            count += 1
        output.write("\n]\n" if count else "]\n")
        return count
    except csv.Error as exc:
        raise ValueError(f"CSV error near line {reader.line_num}: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("Input must be a UTF-8 CSV file") from exc


def convert(source: Path, destination: Path) -> int:
    """Write a new JSON file and return the number of CSV data rows."""
    if source == destination:
        raise ValueError("Choose a different output file from the input")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output already exists: {destination}")

    with source.open(encoding="utf-8-sig", newline="") as stream:
        with TemporaryDirectory(dir=destination.parent) as directory:
            staged = Path(directory) / "output.json"
            with staged.open("x", encoding="utf-8", newline="\n") as output:
                count = _write_json(stream, output)

            # A competing writer could have created the destination while we read.
            # Windows rename refuses to replace it. POSIX rename would overwrite it.
            if os.name == "nt":
                staged.rename(destination)
            else:
                destination.hardlink_to(staged)
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="CSV file with a header row")
    parser.add_argument("destination", type=Path, help="new JSON file to create")
    args = parser.parse_args()
    try:
        count = convert(args.source, args.destination)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Converted {count} {'row' if count == 1 else 'rows'}")


if __name__ == "__main__":
    main()
