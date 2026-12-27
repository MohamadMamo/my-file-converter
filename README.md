# My File Converter

Convert tables between **CSV, JSON and Excel (.xlsx)** on your computer.
Choose two different file extensions. Each conversion creates a new file and
leaves the original untouched.

## Quick start

Use Python 3.10 or newer. From the project directory, try both directions
with the included inventory. CSV and JSON need only the standard library.

```sh
python converter.py examples/inventory.csv inventory.json
python converter.py inventory.json restored.csv
```

Use `py` on Windows or `python3` on macOS and Linux if needed. If a
destination already exists, choose a fresh filename.

The [sample CSV](examples/inventory.csv) has a leading zero and a comma
inside the quoted item name.

```csv
id,item,finish
007,"حامل, هاتف",matte
```

Both survive the conversion to [JSON](examples/inventory.json).

```json
[
  {
    "id": "007",
    "item": "حامل, هاتف",
    "finish": "matte"
  }
]
```

## Excel support

Install the optional packages once in your Python environment. You can
read and write workbooks without a copy of Microsoft Excel.

```sh
python -m pip install -r requirements-excel.txt
```

Try the four Excel conversions with the same inventory.

```sh
python converter.py examples/inventory.csv stock.xlsx
python converter.py examples/inventory.json products.xlsx
python converter.py stock.xlsx stock.csv
python converter.py products.xlsx products.json --sheet Data
```

The converter reads the first worksheet by default. To export another one,
supply its exact name, for example `--sheet "Work orders"`. If the name
doesn't match, the error lists the available worksheets.

New workbooks have a single **Data** sheet with a frozen header, filters
and column widths based on the content. All cells are written as text, so
`007` stays intact and a value like `=1+1` remains literal text.

## What happens to your data

The converter preserves row order and column order. It trims surrounding
whitespace from column names and requires unique, nonempty names. Data
values keep their spaces. CSV and JSON input can include a UTF-8 byte-order
mark. Text output is UTF-8.

| Source | Rules |
| --- | --- |
| CSV | Use a comma delimiter and a header row. Quoted commas, doubled quotes and embedded line breaks are supported. Each row must have exactly the header's field count. |
| JSON | Supply a nonempty array of flat objects. The first object sets the column order. Later objects can reorder their keys but must have the same set. Duplicate keys, nested data and nonstandard numbers are rejected. |
| Excel | Use a rectangular table starting at A1 with column names in the first row. Missing cells become empty strings. Paste formulas as values before exporting. Older `.xls` files are unsupported. |

- A header-only CSV or worksheet produces `[]` in JSON. An empty JSON
  array has no column names, so it cannot be converted back to a table.
- JSON output uses strings for all cell values. On JSON input, numbers
  retain their written form, booleans become `true` or `false`, and
  `null` becomes an empty cell.
- Excel dates and times use ISO format. Excel display formats such as
  currency symbols and zero padding are lost. Store identifiers as text
  in the original workbook to keep their leading zeros.
- CSV contains plain field values. Spreadsheet apps can interpret text
  beginning with `=` as a formula when opening CSV. Choose `.xlsx` output
  to store those fields explicitly as text.

## File size and output safety

CSV to JSON streams one row at a time. JSON input and Excel output are
held in memory. Excel input reads worksheet rows incrementally. Python's
default CSV field limit is 131,072 characters. Excel output rejects cells
longer than 32,767 characters to prevent truncation.

Allow space for the complete output in the destination directory. The
converter stages the output there and publishes it only after writing
succeeds. It refuses to overwrite a file even if another program creates
it during conversion. On macOS and Linux the destination filesystem must
support hard links. On Windows the converter uses a rename.

Errors go to standard error and return a nonzero exit status. For a
multiline CSV record, a column-count error identifies the line where
the record ends. Use `python converter.py --help` for command syntax.

## Run the tests

```sh
python -m unittest -v
```

Install the Excel packages to include the workbook tests. The suite also
checks operation without those packages, malformed input, large files,
interrupted writes and competing writers.

## License

[MIT](LICENSE)
