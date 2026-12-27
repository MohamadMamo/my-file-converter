# My File Converter

Convert **CSV to JSON** from the command line with Python 3.10 or newer.
The converter uses only the standard library and runs locally. Every field
stays a string, so product IDs such as `007` keep their leading zeros.

## Try it

From the project directory, run the included example with a fresh output name.

```sh
python converter.py examples/inventory.csv inventory.json
```

Use `py` on Windows or `python3` on macOS and Linux if needed. The command
prints `Converted 1 row` and creates `inventory.json` in the current directory.
Compare it with the [expected output](examples/inventory.json).

The [sample CSV](examples/inventory.csv) has a comma inside the quoted item name.

```csv
id,item,finish
007,"حامل, هاتف",matte
```

The two parts of the name stay together in the JSON array.

```json
[
  {
    "id": "007",
    "item": "حامل, هاتف",
    "finish": "matte"
  }
]
```

## Convert your own file

```sh
python converter.py "my data.csv" "my data.json"
```

The first path is the input. The second must be a **new file** in an existing
directory. Choose another filename to run the conversion again. Use
`python converter.py --help` for the command syntax.

| Input | Result |
| --- | --- |
| Comma-separated UTF-8 with or without a byte-order mark | A UTF-8 JSON array with one object per data row, in input order |
| First row | Column names become keys in the same order. Surrounding whitespace is trimmed. Names must be unique and nonempty after trimming. |
| Data cells | Empty cells become `""`. Spaces, quoted commas, doubled quotes and embedded line breaks are preserved. |
| Header row only | An empty array (`[]`) |

Each data row must have exactly as many fields as the header. A blank line
counts as a row with zero fields. The converter reports invalid input on
standard error and exits with a nonzero status. For a multiline record,
a column-count error gives the line where the record ends.

## File size and output safety

The converter processes one record at a time. Memory use depends on the
header and the largest record. Python's default CSV field limit is 131,072
characters per field. Allow enough space for the complete JSON file, which
can be larger than the CSV because each object repeats the column names.

The source is opened read-only. The converter writes to a temporary directory
beside the destination and makes the output visible only after a successful
write. It refuses to overwrite an existing path, even if another program
creates it during conversion. On macOS and Linux the destination filesystem
must support hard links. On Windows the converter uses a rename.

## Run the tests

```sh
python -m unittest -v
```

The tests cover the example, quoted and multilingual data, malformed input,
large files, write failures and competing writes.

## License

[MIT](LICENSE)
