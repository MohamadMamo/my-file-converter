"""Convert multiple tables to one format, keeping a result for each file."""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from converter import FORMATS, convert


def unique_name(filename: str, used: set[str]) -> str:
    """Reserve a filename, including on case-insensitive filesystems."""
    path = Path(filename)
    candidate = filename
    number = 1
    while candidate.casefold() in used:
        number += 1
        candidate = f"{path.stem} ({number}){path.suffix}"
    used.add(candidate.casefold())
    return candidate


@dataclass(frozen=True)
class Result:
    source: Path
    destination: Path | None = None
    count: int = 0
    error: str | None = None


def convert_batch(sources, output_dir: Path, target: str, *, sheet=None, jobs=2):
    """Plan names in input order and yield results in completion order."""
    suffix = "." + target.lower()
    if suffix not in FORMATS or jobs < 1:
        raise ValueError("Choose csv, json or xlsx and at least one worker")
    output_dir.mkdir(parents=True, exist_ok=True)
    used = {path.name.casefold() for path in output_dir.iterdir()}
    pending = {}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for source in sources:
            if source.suffix.lower() == suffix:
                yield Result(source, error=f"Already in {target.upper()} format")
                continue
            name = unique_name(source.stem + suffix, used)
            destination = output_dir / name
            worksheet = sheet if source.suffix.lower() == ".xlsx" else None
            future = pool.submit(convert, source, destination, sheet=worksheet)
            pending[future] = source, destination

        for future in as_completed(pending):
            source, destination = pending[future]
            try:
                count = future.result()
            except Exception as exc:
                # A failed workbook must not hide the rest of the batch.
                yield Result(source, error=str(exc) or type(exc).__name__)
            else:
                yield Result(source, destination, count)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=Path, help="input files")
    parser.add_argument("--to", required=True, choices=sorted(f[1:] for f in FORMATS))
    parser.add_argument("-o", "--output-dir", type=Path, required=True)
    parser.add_argument("--sheet", help="worksheet name for Excel inputs only")
    parser.add_argument("--jobs", type=int, default=2, help="parallel files (default 2)")
    args = parser.parse_args()
    total = len(args.sources)
    errors = 0
    try:
        results = convert_batch(
            args.sources, args.output_dir, args.to, sheet=args.sheet, jobs=args.jobs
        )
        for index, result in enumerate(results, start=1):
            prefix = f"[{index}/{total}] {result.source}"
            if result.error:
                print(f"{prefix} - {result.error}", file=sys.stderr, flush=True)
                errors += 1
            else:
                unit = "row" if result.count == 1 else "rows"
                print(f"{prefix} -> {result.destination} ({result.count} {unit})", flush=True)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Converted {total - errors} of {total} files")
    return int(errors > 0)


if __name__ == "__main__":
    sys.exit(main())
