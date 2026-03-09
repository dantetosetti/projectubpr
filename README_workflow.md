# UBPR → CAMELS Workflow

This workflow:

1. **Takes data from a UBPR PDF** (e.g. `IntegroUBPR.pdf`) or from existing parser output.
2. **Parses UBPR tables** using `ubpr_parser` (Camelot for PDF, or structured JSON).
3. **Converts extracted data** into structured JSON and a pandas DataFrame (`ubpr_metrics.json`, `ubpr_metrics.csv`).
4. **Applies CAMELS rules** from `camels_framework.yaml`.
5. **Calculates component ratings** for Capital, Asset Quality, Management (fallback if no governance data), Earnings, Liquidity, and Sensitivity to Market Risk.
6. **Produces a composite proxy CAMELS rating** using the framework’s “worse of two lowest” rule and override rules.
7. **Generates a summary report** (Markdown) with key metrics, component assessments, composite rating, and risk observations.

## Quick start

### Using existing CSV output (no PDF parsing)

If you already have tables extracted (e.g. from `ubpr_parser`):

```powershell
pip install pandas pyyaml openpyxl
python run_ubpr_camels_workflow.py --csv-dir "ubpr_parser\output\IntegroUBPR_csv" -o workflow_output --bank-name "Your Bank"
```

### Using a PDF file

1. Install PDF extraction dependencies (see `ubpr_parser/README.md`; requires Camelot and system deps):

   ```powershell
   cd ubpr_parser
   pip install -r requirements.txt
   ```

2. Run the full workflow from the project root:

   ```powershell
   cd ..
   pip install -r requirements.txt
   python run_ubpr_camels_workflow.py IntegroUBPR.pdf -o workflow_output --bank-name "Your Bank"
   ```

### Using a structured JSON file

```powershell
python run_ubpr_camels_workflow.py path/to/ubpr_structured.json -o workflow_output --bank-name "Your Bank"
```

## Output

- **`workflow_output/structured/`**  
  - `ubpr_metrics.csv` – flattened metrics (one row per metric).  
  - `ubpr_metrics.json` – same data as JSON.

- **`workflow_output/camels_assessment.json`**  
  - Component and composite ratings, drivers, overrides, limitations.

- **`workflow_output/camels_summary_report.md`**  
  - Human-readable summary: composite rating, component CAMELS assessments, key drivers, risk observations, confidence and limitations.

## Framework

- **`camels_framework.yaml`** – Defines scoring scale, component weights, composite rule (“worse of two lowest”), override rules, management fallback (use weakest of two components when governance data unavailable), and confidence/data limitation notes.

## Files

| File | Purpose |
|------|--------|
| `run_ubpr_camels_workflow.py` | Main entry: PDF/JSON → parse → structured data → CAMELS → report. |
| `ubpr_data_loader.py` | Loads parser CSV output; builds metrics dict and DataFrame/JSON. |
| `camels_rater.py` | Loads framework YAML; rates C/A/M/E/L/S and composite; applies overrides. |
| `camels_report.py` | Turns assessment dict into Markdown report. |
| `camels_framework.yaml` | CAMELS proxy rules and weights. |
| `ubpr_parser/` | PDF/JSON table extraction (see `ubpr_parser/README.md`). |
