# Data Processor CLI

![Tests](https://github.com/rizkiskey/data-processor-cli/actions/workflows/tests.yml/badge.svg)

A command-line tool to read, clean, validate, and process CSV/JSON datasets,
built with Python, Pandas, and NumPy.

## Features

- Reads CSV and JSON files
- Cleans data: missing values, duplicates, whitespace, wrong formats
- Validates data against rules defined in a JSON file
- Processes data: statistics, filtering, sorting, grouping, outliers, scaling
- Logging to the console and to a file, with clear error messages

## Requirements

- Python 3.10 or newer
- Pandas and NumPy (installed from `requirements.txt`)

## Installation

```bash
git clone https://github.com/rizkiskey/data-processor-cli.git
cd data-processor-cli

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Quick Start

Run the tool with `python -m data_processor <command> <input> [options]`.
The input file goes right after the command name.

```bash
# Clean a dataset and save the result
python -m data_processor clean sample_data/messy_users.csv -o output/clean_users.csv

# Validate it against a rules file (exit code 3 when issues are found)
python -m data_processor validate sample_data/messy_users.csv --rules sample_data/rules_users.json

# Summary statistics
python -m data_processor stats sample_data/messy_users.csv --columns age salary

# Filter and sort (always quote conditions so the shell does not treat > as a redirect)
python -m data_processor filter sample_data/sales.csv --where "unit_price>=100" --sort unit_price --desc

# Group by and aggregate
python -m data_processor aggregate sample_data/sales.csv --group-by region --metrics quantity:sum unit_price:mean
```

Every command first reads and cleans the input, then runs its own step.

### Example output

```text
$ python -m data_processor validate sample_data/messy_users.csv --rules sample_data/rules_users.json

Cleaning report
  Rows before                   8
  Rows after                    6
  Empty rows removed            0
  Duplicates removed            2
  Invalid numbers               2
  Invalid dates                 1
  Rows missing required values  0
  Missing values filled         0

Validation: checked 6 rows against 10 rules
Found 6 issues in 4 rows
  age.not_null: 1
  age.range: 1
  email.email: 1
  email.not_null: 1
  join_date.not_null: 1
  name.not_null: 1

Row numbers are 0-based positions in the cleaned data
 row    column       value       rule                  message
 ...
```

```text
$ python -m data_processor aggregate sample_data/sales.csv --group-by region --metrics quantity:sum unit_price:mean order_id:count

region  quantity_sum  unit_price_mean  order_id_count
  East          13.0           157.50               3
 North          18.0            75.75               4
 South           9.0            54.00               3
```

(The cleaning report is printed first, as above.)

## Commands

| Command     | Description                                               |
| ----------- | --------------------------------------------------------- |
| `clean`     | Clean a dataset and save or preview it                    |
| `validate`  | Clean, then validate with a rules file                    |
| `stats`     | Statistics for numeric columns                            |
| `filter`    | Filter rows with `--where` and/or sort with `--sort`      |
| `aggregate` | Group rows and compute `--metrics` such as `quantity:sum` |

### Common options

| Option              | Description                                                      |
| ------------------- | ---------------------------------------------------------------- |
| `-o`, `--output`    | Save the result to a `.csv` or `.json` file (otherwise preview)  |
| `--fill`            | Fill missing numbers: `none` (default), `median`, `mean`, `zero` |
| `--text-fill`       | Replacement for missing text values                              |
| `--required`        | Drop rows with no value in these columns                         |
| `--numeric-columns` | Columns to treat as numbers (default: auto-detect)               |
| `--date-columns`    | Columns to treat as dates (default: names containing `date`)     |
| `-v`, `--verbose`   | Show log messages on stderr (`-v` info, `-vv` debug)             |
| `--log-file`        | Write a detailed debug log to a file                             |

`validate` also accepts `--rules` (required), `--valid-output`, and
`--invalid-output`. With `-o`, it saves the issue report.

## Cleaning Rules

The cleaner applies these steps in order:

1. Normalize column names (lowercase, trimmed, spaces become underscores)
2. Trim whitespace and convert null-like tokens (`""`, `N/A`, `null`, `none`, `nan`, `-`) to missing values
3. Remove rows that are completely empty
4. Remove duplicate rows (the first occurrence is kept)
5. Convert date columns (`YYYY-MM-DD` and `DD/MM/YYYY`) and numeric columns;
   values with a wrong format become missing and are counted in the report
6. Drop rows that are missing a required column (optional)
7. Fill missing numeric values with the median, mean, or zero (optional)

By default missing values are **not** filled (`--fill none`). Wrongly formatted
values such as `thirty` in a number column stay visible as missing and can be
reported by the validator instead of being silently replaced.

## Validation Rules

Validation reports problems without changing the data. Rules are defined in a
JSON file (use the normalized, lowercase column names):

```json
[
  { "column": "email", "rule": "email" },
  { "column": "age", "rule": "range", "min": 0, "max": 120 },
  {
    "column": "join_date",
    "rule": "date_range",
    "min": "2000-01-01",
    "max": "today"
  }
]
```

| Rule             | Options         | Description                                   |
| ---------------- | --------------- | --------------------------------------------- |
| `not_null`       | -               | A value is required                           |
| `unique`         | -               | Repeated values are flagged                   |
| `email`          | -               | Must look like `name@domain.tld`              |
| `range`          | `min`, `max`    | Must be a number within the bounds            |
| `date_range`     | `min`, `max`    | Must be a date within the bounds (`today` ok) |
| `allowed_values` | `values` (list) | Must be one of the listed values              |

All rules except `not_null` skip missing values, so "missing" and "invalid"
are reported separately.

## Processing Operations

| Operation  | Description                                                          |
| ---------- | -------------------------------------------------------------------- |
| Statistics | Count, mean, std, min, quartiles, median, and max per numeric column |
| Filter     | Keep rows that match every condition, e.g. `age>=30`                 |
| Sort       | Order rows by a column; missing values always go last                |
| Aggregate  | Group rows and compute `column:function`, e.g. `salary:mean`         |
| Outliers   | Flag values outside 1.5 x IQR (interquartile range)                  |
| Normalize  | Add a min-max or z-score scaled copy of numeric columns              |

Filter conditions use `column operator value` with the operators
`==`, `!=`, `>`, `>=`, `<`, `<=`. Numbers, dates (`2023-03-01`), and text
(`region==North`) are supported, and missing values never match.

Aggregation functions: `count`, `sum`, `mean`, `median`, `min`, `max`, `std`.
Rows with a missing group key are left out of the result.

Outlier detection and normalization are available in `data_processor.transformer`
(`find_outliers`, `normalize_columns`) for use from Python code.

## Logging and Error Handling

Results go to stdout; log messages go to stderr, so redirecting output
never mixes the two.

| Level     | Used for                                      | Console |
| --------- | --------------------------------------------- | ------- |
| `ERROR`   | An operation failed                           | always  |
| `WARNING` | Suspicious situations, e.g. an empty result   | always  |
| `INFO`    | Progress of each stage and row counts         | `-v`    |
| `DEBUG`   | Detected columns, per-rule results, arguments | `-vv`   |

The log file always records everything down to `DEBUG`.

Errors are reported as a single `ERROR:` line without a traceback. Handled
cases include missing, empty, malformed, or wrongly encoded files, unsupported
formats, unknown columns, invalid filters and rules, duplicate column names,
and output paths that would overwrite an input file. An unexpected bug is
also reported briefly; the full traceback is available with `-vv` or in the log file.

### Exit codes

| Code | Meaning                            |
| ---- | ---------------------------------- |
| 0    | Success                            |
| 1    | Error (bad file, bad option, etc.) |
| 2    | Invalid command-line usage         |
| 3    | Validation found issues            |
| 130  | Interrupted by the user (Ctrl+C)   |

## Project Structure

```text
data-processor-cli/
├── data_processor/
│   ├── __init__.py
│   ├── __main__.py          # python -m data_processor
│   ├── cli.py               # argument parsing and commands
│   ├── cleaner.py           # cleaning pipeline
│   ├── exceptions.py        # custom exceptions
│   ├── logging_config.py    # console and file logging
│   ├── reader.py            # CSV/JSON input
│   ├── rules_loader.py      # validation rules from JSON
│   ├── transformer.py       # statistics, filter, sort, aggregate, scaling
│   ├── validator.py         # rule-based validation
│   └── writer.py            # CSV/JSON output
├── sample_data/             # messy example datasets and rules
├── tests/                   # pytest test suite
├── requirements.txt
└── requirements-dev.txt
```

## Testing

```bash
pip install -r requirements-dev.txt
pytest -v
```

The tests run against the datasets in `sample_data/` and cover every module,
including error cases. They also run automatically on GitHub Actions.

## Design Notes

- **Cleaning and validation are separate.** The cleaner fixes what it safely
  can; the validator only reports problems and never changes the data.
- **Nothing is hidden.** Every cleaning step is counted in the report, and
  wrongly formatted values become missing instead of being guessed.
- **Safe by default.** The tool refuses to overwrite its own input files, and
  validation results are available as files (`--valid-output`, `--invalid-output`).

## Limitations

- The whole file is loaded into memory, so very large files are not supported.
- Files must be UTF-8 encoded.
- Only the date formats `YYYY-MM-DD` and `DD/MM/YYYY` are recognized.
- Filter conditions are combined with AND only.
