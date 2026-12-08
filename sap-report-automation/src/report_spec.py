"""The active report layout ("spec").

Each report type lives in src/specs/<name>.py (rows, departments, template file, version).
`use(name)` loads one into this module, so the template builder, the validation step and
the pipeline's own KPI calculation all read the same definition and cannot drift apart.

Cell positions on Cover / Checks / Data are shared by every spec (defined below).
If finance changes a template layout, update its spec file and bump TEMPLATE_VERSION.
"""
import importlib

# ---------- shared by every spec ----------
SHEETS = ["Cover", "P&L Summary", "Checks", "Data"]
SUMMARY_HEADER_ROW = 5
DATA_HEADERS = ["Period", "Department", "Report line", "Amount", "GL account", "Cost centre"]
COVER_CELLS = {
    "company_code": "B4",
    "period": "B5",          # numeric YYYYMM, e.g. 202611 - the formulas key off this
    "fiscal_year": "B6",
    "currency": "B7",
    "generated_at": "B8",
    "template_version": "B9",
    "source": "B10",
    "validation_status": "B11",
    "entity_name": "B12",
}
CHECKS_HEADER_ROW = 3
CHECKS_FIRST_ROW = 4
RECON_CELLS = {
    "pipeline_op_month": "G4",
    "template_op_month": "G5",
    "diff_month": "G6",
    "pipeline_op_ytd": "G7",
    "template_op_ytd": "G8",
    "diff_ytd": "G9",
}

# ---------- filled by use() ----------
NAME = TEMPLATE_VERSION = TEMPLATE_FILE = TITLE = SUMMARY_TITLE = SUMMARY_NOTE = KPI_LABEL = None
DEPARTMENTS, REPORT_ROWS, SUMMARY_HEADERS, DATA_LINES = [], [], [], []
OPERATING_PROFIT_ROW = None


def use(name: str = "basic"):
    """Activate a spec by name (src/specs/<name>.py)."""
    mod = importlib.import_module(f"src.specs.{name}")
    g = globals()
    for key in ("NAME", "TEMPLATE_VERSION", "TEMPLATE_FILE", "TITLE", "SUMMARY_TITLE",
                "SUMMARY_NOTE", "DEPARTMENTS", "REPORT_ROWS", "KPI_LABEL"):
        g[key] = getattr(mod, key)
    g["SUMMARY_HEADERS"] = ["Report line", *DEPARTMENTS, "Total (month)", "YTD total"]
    g["DATA_LINES"] = [label for _, label, kind, _ in REPORT_ROWS if kind == "data"]
    g["OPERATING_PROFIT_ROW"] = next(r for r, label, _, _ in REPORT_ROWS if label == KPI_LABEL)
    return mod


def evaluate(line_totals: dict) -> dict:
    """Evaluate every calc / ratio row from data-line totals - same arithmetic as the template."""
    v = {label: line_totals.get(label, 0.0) for label in DATA_LINES}
    for _, label, kind, expr in REPORT_ROWS:
        if kind == "calc":
            v[label] = sum(sign * v[ref] for sign, ref in expr)
        elif kind == "ratio":
            num, den = expr
            v[label] = 0.0 if v[den] == 0 else v[num] / v[den]
    return v


def operating_profit(line_totals: dict) -> float:
    return evaluate(line_totals)[KPI_LABEL]


use("basic")   # default so imports work before settings are read
