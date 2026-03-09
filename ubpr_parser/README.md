# UBPR Parser (PDF + JSON)

Extracts all tables from a UBPR (Uniform Bank Performance Report) from either:

- **PDF** — using [Camelot](https://camelot-py.readthedocs.io/) (one sheet/CSV per detected table).
- **Structured JSON** — UBPR data with `sections[].tables[]` containing `columns` and `rows` (one sheet/CSV per table, sheet names from `table_title`).

Output is structured for later mapping into UBPR sections.

## Setup

```bash
cd ubpr_parser
pip install -r requirements.txt
```

**Note:** For PDF input, `camelot-py[cv]` requires system dependencies (e.g. Ghostscript, OpenCV). See [Camelot installation](https://camelot-py.readthedocs.io/en/stable/user/install.html). JSON input does not require Camelot.

## Usage

**Structured JSON (recommended when you have pre-parsed UBPR JSON):**

```bash
python parse_ubpr.py "C:\Users\dtose\Downloads\poppy_bank_ubpr_structured.json"
```

**PDF:**

```bash
python parse_ubpr.py path/to/ubpr.pdf
```

Optional output directory:

```bash
python parse_ubpr.py path/to/ubpr.pdf -o ./my_output
python parse_ubpr.py path/to/poppy_bank_ubpr_structured.json -o ./my_output
```

## Output

- **Excel:** One workbook `{input_basename}_tables.xlsx` with one sheet per table (PDF: `Table_1`, …; JSON: sheet names from each table’s `table_title`).
- **CSV:** A folder `{input_basename}_csv/` with one file per table (`table_001.csv`, `table_002.csv`, …).

Defaults are written under `ubpr_parser/output/`.

## Scope

This script only performs **table extraction**. It does not interpret UBPR sections or run any analysis. Tables can be mapped to UBPR sections in a later step.
