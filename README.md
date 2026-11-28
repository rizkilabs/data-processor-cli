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

## Setup

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
