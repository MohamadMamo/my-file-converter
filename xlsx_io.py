"""Read one Excel worksheet and write a table of literal text cells."""

import re
from collections.abc import Iterator
from contextlib import closing
from datetime import date, datetime, time
from pathlib import Path
from zipfile import BadZipFile

INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _openpyxl():
    try:
        import openpyxl
    except ImportError as exc:
        raise ValueError(
            "Excel support requires openpyxl. Run "
            "python -m pip install -r requirements-excel.txt"
        ) from exc
    return openpyxl


def _cell_text(cell) -> str:
    if cell.data_type == "f":
        raise ValueError(
            f"Formula in {cell.coordinate}. Paste formulas as values before converting."
        )
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, datetime) and value.time() == time.min:
        from openpyxl.styles.numbers import is_datetime

        # Excel stores a date as a whole number of days since the workbook epoch.
        if is_datetime(cell.number_format.lower()) == "date":
            return value.date().isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    return str(value)


def read_xlsx(path: Path, sheet: str | None) -> Iterator[list[str]]:
    excel = _openpyxl()
    try:
        with path.open("rb") as stream:
            book = excel.load_workbook(stream, read_only=True, keep_links=False)
            with closing(book):
                sheets = {ws.title: ws for ws in book.worksheets}
                if not sheets:
                    raise ValueError("Workbook has no worksheets")
                if sheet is None:
                    sheet = next(iter(sheets))
                if sheet not in sheets:
                    available = ", ".join(sheets)
                    raise ValueError(
                        f"Unknown worksheet {sheet!r}. Available: {available}"
                    )
                yield from _sheet_rows(sheets[sheet])
    except (BadZipFile, KeyError, IndexError, SyntaxError) as exc:
        raise ValueError(f"Invalid Excel workbook: {path.name}") from exc


def _sheet_rows(worksheet) -> Iterator[list[str]]:
    # Some writers omit dimensions or include unused, formatted columns.
    worksheet.reset_dimensions()
    rows = worksheet.iter_rows()
    header = [_cell_text(cell) for cell in next(rows, ())]
    yield header
    width = len(header)
    for index, cells in enumerate(rows, start=2):
        row = [_cell_text(cell) for cell in cells]
        if any(row[width:]):
            raise ValueError(f"Excel row {index} contains data beyond the header")
        yield row[:width] + [""] * max(0, width - len(row))


def _set_text(cell, value: str) -> None:
    # Validate before assigning. openpyxl silently truncates long strings.
    if len(value) > 32_767:
        raise ValueError(f"Excel cell {cell.coordinate} exceeds 32,767 characters")
    if INVALID_XML.search(value):
        raise ValueError(f"Unsupported character in Excel cell {cell.coordinate}")
    cell.value = value
    # openpyxl infers formulas and error codes from some strings.
    cell.data_type = "s"


def write_xlsx(rows: Iterator[list[str]], path: Path) -> int:
    excel = _openpyxl()
    book = excel.Workbook()
    sheet = book.active
    sheet.title = "Data"
    sheet.freeze_panes = "A2"
    header_font = excel.styles.Font(bold=True, color="FFFFFF")
    header_fill = excel.styles.PatternFill("solid", fgColor="175659")
    widths = {}
    count = 0
    with closing(book):
        for index, row in enumerate(rows, start=1):
            if index > 1_048_576 or len(row) > 16_384:
                raise ValueError("Table exceeds Excel's worksheet size limits")
            for column, value in enumerate(row, start=1):
                cell = sheet.cell(index, column)
                _set_text(cell, value)
                if index == 1:
                    cell.font = header_font
                    cell.fill = header_fill
                widths[column] = max(widths.get(column, 8), min(len(value), 48))
            count = index - 1
        for column, width in widths.items():
            letter = excel.utils.get_column_letter(column)
            sheet.column_dimensions[letter].width = width + 4
        sheet.auto_filter.ref = sheet.dimensions
        book.save(path)
    return count
