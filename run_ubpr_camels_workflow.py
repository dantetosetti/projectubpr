"""
End-to-end workflow: PDF → UBPR parser → structured data → CAMELS assessment → report.

Usage:
  python run_ubpr_camels_workflow.py path/to/ubpr.pdf
  python run_ubpr_camels_workflow.py path/to/ubpr.pdf -o ./output
  python run_ubpr_camels_workflow.py --csv-dir ubpr_parser/output/IntegroUBPR_csv  (skip PDF parse, use existing CSVs)
"""

import argparse
import json
import os
import sys
from pathlib import Path

# Project root
ROOT = Path(__file__).resolve().parent
UBPR_PARSER_DIR = ROOT / "ubpr_parser"
CAMELS_FRAMEWORK_PATH = ROOT / "camels_framework.yaml"


def run_parser(pdf_path: str, output_dir: Path) -> Path:
    """Run ubpr_parser on PDF; return path to CSV directory."""
    sys.path.insert(0, str(UBPR_PARSER_DIR))
    import parse_ubpr
    csv_dir = output_dir / "ubpr_parser_output"
    csv_dir.mkdir(parents=True, exist_ok=True)
    n = parse_ubpr.parse_ubpr(pdf_path, output_dir=str(csv_dir))
    if n == 0:
        raise RuntimeError("Parser extracted no tables from PDF.")
    base = Path(pdf_path).stem
    return csv_dir / f"{base}_csv"


def run_parser_json(json_path: str, output_dir: Path) -> Path:
    """Run ubpr_parser on JSON; return path to CSV directory."""
    sys.path.insert(0, str(UBPR_PARSER_DIR))
    import parse_ubpr
    csv_dir = output_dir / "ubpr_parser_output"
    csv_dir.mkdir(parents=True, exist_ok=True)
    n = parse_ubpr.parse_ubpr_json(json_path, output_dir=str(csv_dir))
    if n == 0:
        raise RuntimeError("Parser extracted no tables from JSON.")
    base = Path(json_path).stem
    return csv_dir / f"{base}_csv"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="UBPR → Parse → Structured data → CAMELS assessment → Markdown report",
    )
    parser.add_argument(
        "input_path",
        nargs="?",
        help="Path to UBPR PDF or JSON file (optional if --csv-dir is set)",
    )
    parser.add_argument(
        "-o", "--output-dir",
        default=None,
        help="Output directory for parser output, structured data, and report (default: ./workflow_output)",
    )
    parser.add_argument(
        "--csv-dir",
        default=None,
        help="Use existing parser CSV directory instead of running parser (skips PDF/JSON step)",
    )
    parser.add_argument(
        "--bank-name",
        default="",
        help="Bank/institution name for the report",
    )
    parser.add_argument(
        "--no-parse",
        action="store_true",
        help="Do not run parser; use --csv-dir or existing workflow_output",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir or (ROOT / "workflow_output"))
    output_dir.mkdir(parents=True, exist_ok=True)

    csv_dir = None
    source_label = ""

    if args.csv_dir:
        csv_dir = Path(args.csv_dir)
        if not csv_dir.is_dir():
            print(f"Error: CSV directory not found: {csv_dir}", file=sys.stderr)
            sys.exit(1)
        source_label = str(csv_dir)
    elif args.input_path:
        inp = Path(args.input_path)
        if not inp.is_file():
            print(f"Error: Input file not found: {inp}", file=sys.stderr)
            sys.exit(1)
        source_label = str(inp)
        if args.no_parse:
            # Guess CSV dir from input name
            base = inp.stem
            csv_dir = output_dir / "ubpr_parser_output" / f"{base}_csv"
            if not csv_dir.is_dir():
                print(f"Error: --no-parse but CSV dir not found: {csv_dir}", file=sys.stderr)
                sys.exit(1)
        elif inp.suffix.lower() == ".json":
            print("Running UBPR parser (JSON)...")
            csv_dir = run_parser_json(str(inp), output_dir)
        else:
            print("Running UBPR parser (PDF)...")
            csv_dir = run_parser(str(inp), output_dir)
    else:
        print("Error: Provide input_path (PDF/JSON) or --csv-dir", file=sys.stderr)
        sys.exit(1)

    # Load and convert to structured data
    print("Loading parser output and building structured metrics...")
    from ubpr_data_loader import load_parser_output, metrics_to_dataframe, metrics_to_json

    metrics, tables, table_names = load_parser_output(csv_dir)
    if not metrics:
        print("Error: No metrics extracted from CSV tables.", file=sys.stderr)
        sys.exit(1)

    df = metrics_to_dataframe(metrics)
    structured_dir = output_dir / "structured"
    structured_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(structured_dir / "ubpr_metrics.csv", index=False, encoding="utf-8")
    metrics_to_json(metrics, structured_dir / "ubpr_metrics.json")
    print(f"  Metrics: {len(metrics)}; saved to {structured_dir}")

    # CAMELS assessment
    print("Running CAMELS assessment (camels_framework.yaml)...")
    from camels_rater import run_camels_assessment

    if not CAMELS_FRAMEWORK_PATH.is_file():
        print(f"Error: Framework not found: {CAMELS_FRAMEWORK_PATH}", file=sys.stderr)
        sys.exit(1)

    assessment = run_camels_assessment(
        metrics,
        CAMELS_FRAMEWORK_PATH,
        use_management_fallback=True,
    )

    # Save assessment JSON (without non-serializable)
    def _serialize(obj):
        if hasattr(obj, "item"):  # numpy scalar
            return obj.item()
        raise TypeError(type(obj))

    assessment_path = output_dir / "camels_assessment.json"
    with open(assessment_path, "w", encoding="utf-8") as f:
        json.dump(assessment, f, indent=2, default=_serialize)
    print(f"  Assessment saved to {assessment_path}")

    # Report
    bank_name = args.bank_name or Path(source_label).stem.replace("_", " ").title()
    from camels_report import write_report

    report_path = output_dir / "camels_summary_report.md"
    write_report(assessment, report_path, bank_name=bank_name, source_file=source_label)
    print(f"  Report saved to {report_path}")

    print("")
    print("Done. Summary:")
    print(f"  Composite proxy rating: {assessment['composite_rating']} — {assessment['composite_label']}")
    print(f"  Components: " + ", ".join(f"{c['component']}={c['rating']}" for c in assessment["component_ratings"]))


if __name__ == "__main__":
    main()
