# My File Converter

Convert tables between **CSV, JSON and Excel (.xlsx)** on your computer.
Use the drag-and-drop app or work from the command line. Each conversion
creates a new file and leaves the original untouched.

## Open the app

**On Windows**, download the **MyFileConverter-Windows** artifact from a
successful [Actions run](https://github.com/MohamadMamo/my-file-converter/actions/workflows/tests.yml) while signed in
to GitHub. Extract the ZIP and open `MyFileConverter.exe`. The portable
build includes Python and Excel support. It is unsigned and the artifact
is retained for 30 days.

**From source**, use Python 3.10 or newer. The first command is optional
if you only work with CSV and JSON.

```sh
python -m pip install -r requirements-excel.txt
python app.py
```

The app opens in your browser. If it doesn't open automatically, copy the
address printed in the terminal. The app listens only on this computer.
All interface assets are bundled locally.

1. Drop files onto the page, choose files or select **Try sample files**.
2. Select one output format. Files already in that format are skipped.
   For Excel input, you can enter the exact worksheet name.
3. Choose **Convert**. Two files can run at once. **Stop batch** lets the
   active files finish and pauses the rest. Resume or retry failures without
   repeating successful conversions.
4. Save individual results or download all successful files as a ZIP.
   Duplicate names in the ZIP get numbered suffixes.

Save your results before clearing the batch, refreshing or quitting. The
app keeps temporary outputs until you clear them or stop the app. Use
the power button or press Ctrl+C in the terminal to stop it. Closing the
browser tab alone leaves the local process running.

## Convert a batch from the command line

```sh
python batch.py examples/inventory.csv examples/inventory.json --to xlsx -o converted
```

The output folder is created if needed. This example creates
`inventory.xlsx` and `inventory (2).xlsx` in a fresh folder. Existing names
are reserved before processing. A failure is reported per file, the
other jobs continue, and the final exit code is nonzero if any input
failed. In the CLI, requesting a file's existing format counts as an error.

Use `--jobs 1` to reduce memory use for large workbooks. Use `--sheet`
to select a worksheet for all Excel inputs in a mixed batch.

## Convert one file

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
interrupted writes, competing writers, batch naming and ZIP downloads.

To run the optional interface checks with Node.js, use the commands below
from the repository root. The app itself does not require Node.js.

```sh
npm install --no-save --no-package-lock --ignore-scripts jsdom@26.1.0
node checks/interface.cjs
```

## License

[MIT](LICENSE)
