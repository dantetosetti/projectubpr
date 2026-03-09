"""
Load UBPR parser output (CSV tables) and convert to structured data for CAMELS.
Produces a normalized metrics dictionary and optional pandas DataFrame / JSON.
Supports both Poppy/JSON-style CSVs and Camelot PDF-derived CSVs (via normalizer).
"""

import json
import os
import re
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Camelot PDF output normalizer: convert numeric-column tables to Poppy layout
# ---------------------------------------------------------------------------

_DATE_RE = re.compile(r"12/31/(20\d{2})")


def _is_camelot_style(df: pd.DataFrame) -> bool:
    """True if DataFrame has generic numeric column names (0, 1, 2, ...)."""
    if len(df.columns) == 0:
        return False
    for c in df.columns:
        s = str(c).strip()
        if not s.isdigit():
            return False
    return True


def _find_date_row(df: pd.DataFrame) -> int | None:
    """Return first row index where a cell matches 12/31/YYYY."""
    for i in range(min(len(df), 15)):
        for j, v in enumerate(df.iloc[i]):
            if pd.isna(v):
                continue
            if _DATE_RE.search(str(v)):
                return i
    return None


def _find_bank_pct_header_row(df: pd.DataFrame) -> int | None:
    """Return first row index where both BANK and PCT appear in cells."""
    for i in range(min(len(df), 20)):
        row = df.iloc[i]
        cells = [str(x).strip().upper() for x in row if not pd.isna(x)]
        if "BANK" in cells and "PCT" in cells:
            return i
    return None


def _years_and_triplets_from_ratio_table(df: pd.DataFrame, date_row: int, header_row: int):
    """
    From date row and BANK/PCT header row, return list of (year, bank_col, pg_col, pct_col).
    Date row has 12/31/YYYY in some columns; header row has BANK, PG x, PCT. Triplet is (date_col-1, date_col, date_col+1).
    """
    date_row_vals = df.iloc[date_row]
    result = []
    for j in range(1, len(df.columns) - 1):
        v = date_row_vals.iloc[j] if j < len(date_row_vals) else None
        if v is None or pd.isna(v):
            continue
        m = _DATE_RE.search(str(v))
        if not m:
            continue
        year = m.group(1)
        bank_col, pg_col, pct_col = j - 1, j, j + 1
        result.append((year, bank_col, pg_col, pct_col))
    return sorted(result, key=lambda x: x[0], reverse=True)


def _years_and_value_cols_from_dollar_table(df: pd.DataFrame, date_row: int):
    """
    For dollar tables: row has 12/31/YYYY in cells. Return list of (year, col_index).
    """
    date_row_vals = df.iloc[date_row]
    result = []
    for j in range(len(date_row_vals)):
        v = date_row_vals.iloc[j] if j < len(date_row_vals) else None
        if v is None or pd.isna(v):
            continue
        m = _DATE_RE.search(str(v))
        if m:
            result.append((m.group(1), j))
    return sorted(result, key=lambda x: x[0], reverse=True)


def _safe_float_camelot(x) -> float | None:
    """Parse number from cell; strip commas and handle N/A."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    s = str(x).strip().replace(",", "").replace("%", "")
    if not s or s.upper() in ("N/A", "NA", "-", ""):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def normalize_camelot_table(df: pd.DataFrame) -> pd.DataFrame | None:
    """
    Convert a Camelot-extracted UBPR table (columns 0,1,2,...) into Poppy-style
    layout: metric_name, YYYY_bank, YYYY_pg3, YYYY_pct (or YYYY_bank for dollar tables).
    Returns None if table doesn't look like a data table.
    """
    if not _is_camelot_style(df) or len(df) < 3:
        return None

    date_row = _find_date_row(df)
    bank_pct_row = _find_bank_pct_header_row(df)

    # Ratio table: has date row and BANK/PCT header
    if date_row is not None and bank_pct_row is not None and date_row == bank_pct_row - 1:
        triplets = _years_and_triplets_from_ratio_table(df, date_row, bank_pct_row)
        if not triplets:
            return None
        rows = []
        for i in range(bank_pct_row + 1, len(df)):
            name_val = df.iloc[i, 0]
            if pd.isna(name_val) or not str(name_val).strip():
                continue
            name = str(name_val).strip()
            if name.upper().endswith(":") and len(name) < 50:
                continue
            row_dict = {"metric_name": name}
            has_any = False
            for year, bank_col, pg_col, pct_col in triplets:
                bank_val = _safe_float_camelot(df.iloc[i, bank_col] if bank_col < len(df.columns) else None)
                pg_val = _safe_float_camelot(df.iloc[i, pg_col] if pg_col < len(df.columns) else None)
                pct_val = _safe_float_camelot(df.iloc[i, pct_col] if pct_col < len(df.columns) else None)
                row_dict[f"{year}_bank"] = bank_val
                row_dict[f"{year}_pg3"] = pg_val
                row_dict[f"{year}_pct"] = pct_val
                if bank_val is not None or pg_val is not None or pct_val is not None:
                    has_any = True
            if has_any:
                rows.append(row_dict)
        if not rows:
            return None
        return pd.DataFrame(rows)
    # Dollar table: date row, no BANK/PCT (or header row has dates only)
    if date_row is not None:
        year_cols = _years_and_value_cols_from_dollar_table(df, date_row)
        if not year_cols:
            return None
        header_row = date_row
        rows = []
        for i in range(date_row + 1, len(df)):
            name_val = df.iloc[i, 0]
            if pd.isna(name_val) or not str(name_val).strip():
                continue
            name = str(name_val).strip()
            if name.upper().endswith(":") and len(name) < 50:
                continue
            row_dict = {"metric_name": name}
            has_any = False
            for year, col in year_cols:
                if col >= len(df.columns):
                    continue
                v = _safe_float_camelot(df.iloc[i, col])
                row_dict[f"{year}_bank"] = v
                if v is not None:
                    has_any = True
            if has_any:
                rows.append(row_dict)
        if not rows:
            return None
        return pd.DataFrame(rows)
    return None


def _detect_name_column(df: pd.DataFrame) -> str | None:
    """Return column name that holds metric/line names (metric_name, line_item, etc.)."""
    for c in df.columns:
        if str(c).lower() in ("metric_name", "line_item", "item", "metric"):
            return c
    # First column often is the name
    if len(df.columns) > 0 and df.iloc[:, 0].dtype == object:
        return df.columns[0]
    return None


def _detect_year_value_columns(df: pd.DataFrame) -> list[tuple[str, str | None]]:
    """
    Return list of (value_col, pct_col) for each year.
    Handles: 2025_bank / 2025_pct, or 2025, or Q4_2025.
    """
    value_cols = []
    # Pattern: 2025_bank, 2024_bank, ... or 2025, 2024, ...
    for col in df.columns:
        c = str(col)
        if re.match(r"^\d{4}_bank$", c):
            year = c.replace("_bank", "")
            pct_col = f"{year}_pct" if f"{year}_pct" in df.columns else None
            value_cols.append((col, pct_col))
        elif re.match(r"^\d{4}$", c) and "_" not in c:
            value_cols.append((col, None))
    value_cols.sort(key=lambda x: x[0], reverse=True)  # latest first
    return value_cols


def _safe_float(x) -> float | None:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "").replace("%", "")
    if not s or s in ("", "n/a", "NA", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def load_parser_output(csv_dir: str | Path) -> tuple[dict, list[pd.DataFrame], list[str]]:
    """
    Load all table_*.csv files from a UBPR parser output directory.

    Returns:
        metrics: Dict mapping metric name (normalized) -> {
            "value": float (latest year),
            "value_latest_year": str,
            "pct": float | None (peer percentile if available),
            "history": {year: value},
            "raw_name": str
        }
        tables: List of DataFrames in order
        table_names: List of filenames (e.g. table_001.csv)
    """
    csv_dir = Path(csv_dir)
    if not csv_dir.is_dir():
        raise FileNotFoundError(f"Not a directory: {csv_dir}")

    tables = []
    table_names = []
    all_metrics: dict[str, dict] = {}

    for p in sorted(csv_dir.glob("table_*.csv")):
        df = pd.read_csv(p, encoding="utf-8")
        tables.append(df)
        table_names.append(p.name)

        # Use Poppy-style columns if present; else try normalizing Camelot PDF output
        name_col = _detect_name_column(df)
        year_cols = _detect_year_value_columns(df)
        if (not name_col or not year_cols) and _is_camelot_style(df):
            normalized = normalize_camelot_table(df)
            if normalized is not None:
                df = normalized
            name_col = _detect_name_column(df)
            year_cols = _detect_year_value_columns(df)
        if not name_col or not year_cols:
            continue

        for _, row in df.iterrows():
            raw_name = row.get(name_col)
            if raw_name is None or (isinstance(raw_name, float) and pd.isna(raw_name)):
                continue
            raw_name = str(raw_name).strip()
            if not raw_name:
                continue
            # Normalize key: lowercase, collapse spaces, remove extra punctuation
            key = re.sub(r"\s+", " ", raw_name).strip().lower()
            key = re.sub(r"[^\w\s&%.+-]", "", key)

            value = None
            pct = None
            latest_year = None
            history = {}

            for val_col, pct_col in year_cols:
                v = _safe_float(row.get(val_col))
                if v is not None:
                    if value is None and latest_year is None:
                        value = v
                        latest_year = val_col.replace("_bank", "").replace("_", "")
                    yr = val_col.replace("_bank", "").replace("_", "")
                    history[yr] = v
                if pct_col and pct is None and value is not None:
                    pct_val = _safe_float(row.get(pct_col))
                    if pct_val is not None:
                        pct = pct_val

            if key and (value is not None or history):
                # Prefer ratio-style values (0-100) over dollar amounts when same key appears in multiple tables
                existing = all_metrics.get(key)
                if existing and value is not None and existing.get("value") is not None:
                    ev, nv = existing["value"], value
                    if 0 <= ev <= 100 and nv > 1000:
                        continue  # keep ratio, skip dollar amount
                    if ev > 1000 and 0 <= nv <= 100:
                        pass  # overwrite with ratio
                if key not in all_metrics or value is not None:
                    all_metrics[key] = {
                        "value": value,
                        "value_latest_year": latest_year,
                        "pct": pct,
                        "history": history,
                        "raw_name": raw_name,
                    }

    return all_metrics, tables, table_names


def get_metric(metrics: dict, *names: str) -> tuple[float | None, float | None]:
    """
    Look up a metric by possible names. Returns (value, pct) or (None, None).
    """
    for n in names:
        key = re.sub(r"\s+", " ", n).strip().lower()
        key = re.sub(r"[^\w\s&%.+-]", "", key)
        if key in metrics:
            m = metrics[key]
            return m.get("value"), m.get("pct")
        # Try partial match (e.g. "leverage ratio" in "leverage ratio")
        for k in metrics:
            if key in k or k in key:
                m = metrics[k]
                return m.get("value"), m.get("pct")
    return None, None


def metrics_to_dataframe(metrics: dict) -> pd.DataFrame:
    """Convert metrics dict to a flat DataFrame (one row per metric)."""
    rows = []
    for name, m in metrics.items():
        rows.append({
            "metric": name,
            "raw_name": m.get("raw_name", name),
            "value": m.get("value"),
            "latest_year": m.get("value_latest_year"),
            "pct": m.get("pct"),
            **{f"y_{k}": v for k, v in (m.get("history") or {}).items()},
        })
    return pd.DataFrame(rows)


def metrics_to_json(metrics: dict, path: str | Path | None = None) -> str:
    """Serialize metrics to JSON. If path given, write file and return path."""
    # Convert for JSON (no NaN)
    def clean(obj):
        if isinstance(obj, dict):
            return {k: clean(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [clean(x) for x in obj]
        if isinstance(obj, float) and (obj != obj or obj == float("inf") or obj == float("-inf")):
            return None
        return obj

    out = json.dumps(clean(metrics), indent=2)
    if path:
        Path(path).write_text(out, encoding="utf-8")
    return out
