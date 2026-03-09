"""
UBPR table extractor: PDF (Camelot) or structured JSON.

Extracts all tables from a UBPR PDF or from a UBPR structured JSON file and saves
them as Excel (one sheet per table) and as individual CSV files. No analysis or
UBPR modeling—table extraction only.
"""

import argparse
import json
import os
import sys

import pandas as pd

# Default output directory (relative to script location)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUTPUT_DIR = os.path.join(SCRIPT_DIR, "output")


def sanitize_sheet_name(name: str, max_len: int = 31) -> str:
    """Make a string valid for an Excel sheet name (length and character rules)."""
    invalid = set('[]:*?/\\')
    safe = "".join(c if c not in invalid else "_" for c in name)
    return safe[:max_len] or "Sheet"


def parse_ubpr_json(json_path: str, output_dir: str | None = None) -> int:
    """
    Load a UBPR structured JSON file, flatten all section tables, and save to Excel and CSV.

    Expects JSON with top-level "sections", each containing "tables" with "columns" and "rows".
    Each row is a dict keyed by column names (e.g. metric_name, line_item, 2025_bank, ...).

    Args:
        json_path: Path to the UBPR structured JSON file.
        output_dir: Directory for output files. Defaults to ubpr_parser/output.

    Returns:
        Number of tables extracted.
    """
    if output_dir is None:
        output_dir = DEFAULT_OUTPUT_DIR

    os.makedirs(output_dir, exist_ok=True)

    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    sections = data.get("sections") or []
    all_tables: list[tuple[str, pd.DataFrame]] = []

    for section in sections:
        for tbl in section.get("tables") or []:
            columns = tbl.get("columns") or []
            rows = tbl.get("rows") or []
            if not columns:
                continue
            # Build rows: each row dict may use any column key (e.g. metric_name or line_item)
            table_title = tbl.get("table_title") or "Untitled"
            row_list = []
            for r in rows:
                row_list.append([r.get(col) for col in columns])
            df = pd.DataFrame(row_list, columns=columns)
            all_tables.append((table_title, df))

    n_tables = len(all_tables)
    if n_tables == 0:
        print("No tables found in the JSON (expected 'sections[].tables' with 'columns' and 'rows').")
        return 0

    base_name = os.path.splitext(os.path.basename(json_path))[0]
    excel_path = os.path.join(output_dir, f"{base_name}_tables.xlsx")
    csv_dir = os.path.join(output_dir, f"{base_name}_csv")
    os.makedirs(csv_dir, exist_ok=True)

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        for i, (title, df) in enumerate(all_tables):
            sheet_name = sanitize_sheet_name(title)
            df.to_excel(writer, sheet_name=sheet_name, index=False)
            csv_path = os.path.join(csv_dir, f"table_{i + 1:03d}.csv")
            df.to_csv(csv_path, index=False, encoding="utf-8")

    print(f"Extracted {n_tables} table(s) from JSON.")
    print(f"  Excel: {excel_path}")
    print(f"  CSV:  {csv_dir}")
    return n_tables


def parse_ubpr(pdf_path: str, output_dir: str | None = None) -> int:
    """
    Load a UBPR PDF, extract all tables with Camelot, and save to Excel and CSV.

    Args:
        pdf_path: Path to the UBPR PDF file.
        output_dir: Directory for output files. Defaults to ubpr_parser/output.

    Returns:
        Number of tables extracted.
    """
    if output_dir is None:
        output_dir = DEFAULT_OUTPUT_DIR

    # Ensure output directory exists so we can write Excel and CSV files
    os.makedirs(output_dir, exist_ok=True)

    # --- Step 1: Load the PDF and extract all tables with Camelot ---
    # pages="all" reads every page; Camelot detects table regions on each page
    # and returns a TableList of Table objects (each has a .df pandas DataFrame)
    import camelot
    tables = camelot.read_pdf(pdf_path, pages="all", flavor="stream")

    n_tables = len(tables)
    if n_tables == 0:
        print("No tables detected in the PDF.")
        return 0

    # Derive base name from PDF filename for output file naming
    base_name = os.path.splitext(os.path.basename(pdf_path))[0]
    excel_path = os.path.join(output_dir, f"{base_name}_tables.xlsx")
    csv_dir = os.path.join(output_dir, f"{base_name}_csv")
    os.makedirs(csv_dir, exist_ok=True)

    # --- Step 2: Iterate over each detected table, convert to pandas, and save ---
    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        for i, table in enumerate(tables):
            # Convert Camelot table to pandas DataFrame (Camelot provides .df)
            df = table.df

            # Save to Excel: one sheet per table (names must be valid for Excel)
            sheet_name = sanitize_sheet_name(f"Table_{i + 1}")
            df.to_excel(writer, sheet_name=sheet_name, index=False)

            # Save to CSV: one file per table for later mapping to UBPR sections
            csv_path = os.path.join(csv_dir, f"table_{i + 1:03d}.csv")
            df.to_csv(csv_path, index=False, encoding="utf-8")

    # --- Step 3: Report how many tables were extracted ---
    print(f"Extracted {n_tables} table(s).")
    print(f"  Excel: {excel_path}")
    print(f"  CSV:  {csv_dir}")
    return n_tables


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract all tables from a UBPR PDF (Camelot) or structured JSON (Excel + CSV)."
    )
    parser.add_argument(
        "input_path",
        help="Path to the UBPR PDF file or UBPR structured JSON file",
    )
    parser.add_argument(
        "-o", "--output-dir",
        default=None,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    args = parser.parse_args()

    if not os.path.isfile(args.input_path):
        print(f"Error: File not found: {args.input_path}", file=sys.stderr)
        sys.exit(1)

    path_lower = args.input_path.lower()
    if path_lower.endswith(".json"):
        n = parse_ubpr_json(args.input_path, output_dir=args.output_dir)
    elif path_lower.endswith(".pdf"):
        n = parse_ubpr(args.input_path, output_dir=args.output_dir)
    else:
        print("Error: Input must be a .pdf or .json file.", file=sys.stderr)
        sys.exit(1)

    if n == 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
