"""
Load UBPR parser output (CSV tables) and convert to structured data for CAMELS.
Produces a normalized metrics dictionary and optional pandas DataFrame / JSON.
"""

import json
import os
import re
from pathlib import Path

import pandas as pd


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
        name_col = _detect_name_column(df)
        year_cols = _detect_year_value_columns(df)
        tables.append(df)
        table_names.append(p.name)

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
