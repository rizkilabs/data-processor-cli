# Data Processor CLI

A command-line tool to read, clean, validate, and process CSV/JSON datasets
using Python, Pandas, and NumPy.

## Status

Work in progress.

## Planned Features

- Read CSV and JSON files
- Clean missing values, duplicates, and malformed data
- Validate data formats
- Process data with summary statistics
- Logging and error handling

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
(`region==North`) are supported. Missing values never match a condition.

Aggregation functions: `count`, `sum`, `mean`, `median`, `min`, `max`, `std`.
Rows with a missing group key are left out of the result.

## Usage

Run the tool with `python -m data_processor <command> <input> [options]`.
Put the input file right after the command name.

```bash
# Clean a dataset and save the result
python -m data_processor clean sample_data/messy_users.csv -o output/clean_users.csv

# Validate against a rules file (exit code 3 when issues are found)
python -m data_processor validate sample_data/messy_users.csv --rules sample_data/rules_users.json

# Summary statistics
python -m data_processor stats sample_data/messy_users.csv --columns age salary

# Filter and sort (always quote conditions so the shell does not treat > as a redirect)
python -m data_processor filter sample_data/sales.csv --where "unit_price>=100" --sort unit_price --desc

# Group by and aggregate
python -m data_processor aggregate sample_data/sales.csv --group-by region --metrics quantity:sum unit_price:mean
```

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

### Exit codes

| Code | Meaning                            |
| ---- | ---------------------------------- |
| 0    | Success                            |
| 1    | Error (bad file, bad option, etc.) |
| 2    | Invalid command-line usage         |
| 3    | Validation found issues            |

## Logging and Error Handling

Results go to stdout; log messages go to stderr, so redirecting output
never mixes the two.

| Level     | Used for                                      | Console |
| --------- | --------------------------------------------- | ------- |
| `ERROR`   | An operation failed                           | always  |
| `WARNING` | Suspicious situations, e.g. an empty result   | always  |
| `INFO`    | Progress of each stage and row counts         | `-v`    |
| `DEBUG`   | Detected columns, per-rule results, arguments | `-vv`   |

```bash
# Show progress
python -m data_processor clean sample_data/messy_users.csv -v

# Keep a full debug log in a file
python -m data_processor validate sample_data/messy_users.csv \
  --rules sample_data/rules_users.json --log-file output/run.log
```

Errors are reported as a single `ERROR:` line without a traceback. Handled
cases include missing, empty, malformed, or wrongly encoded files, unsupported
formats, unknown columns, invalid filters and rules, duplicate column names,
and output paths that would overwrite an input file. An unexpected bug is
also reported briefly; the full traceback is available with `-vv` or in the log file.

## Setup

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
