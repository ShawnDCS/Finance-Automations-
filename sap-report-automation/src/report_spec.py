"""Single source of truth for the report layout.

The template builder, the validation step and the pipeline's own
"expected numbers" calculation all read from here, so they cannot drift apart.
If finance changes the template layout, update this file and bump TEMPLATE_VERSION.
"""

TEMPLATE_VERSION = "v1"

# Sheet names the finance template must contain
SHEETS = ["Cover", "P&L Summary", "Checks", "Data"]

# Departments = columns on the P&L Summary sheet (B..D), in order
DEPARTMENTS = ["Sales", "Operations", "Admin"]

SUMMARY_HEADER_ROW = 5
SUMMARY_HEADERS = ["Report line", *DEPARTMENTS, "Total (month)", "YTD total"]

# (row number, label, kind)
#   data    -> pulled from the Data sheet with SUMIFS
#   formula -> calculated from other rows inside the template
#   blank   -> spacer row
REPORT_ROWS = [
    (6, "Revenue", "data"),
    (7, "Cost of sales", "data"),
    (8, "Gross profit", "formula"),
    (9, "", "blank"),
    (10, "Staff costs", "data"),
    (11, "Rent", "data"),
    (12, "Utilities", "data"),
    (13, "Marketing", "data"),
    (14, "Depreciation", "data"),
    (15, "Other operating expenses", "data"),
    (16, "Total operating expenses", "formula"),
    (17, "", "blank"),
    (18, "Operating profit", "formula"),
    (19, "Operating margin", "formula"),
]

DATA_LINES = [label for _, label, kind in REPORT_ROWS if kind == "data"]
OPEX_LINES = ["Staff costs", "Rent", "Utilities", "Marketing", "Depreciation",
              "Other operating expenses"]
OPERATING_PROFIT_ROW = 18

# Data sheet columns (row 1 = headers, data from row 2)
DATA_HEADERS = ["Period", "Department", "Report line", "Amount", "GL account",
                "Cost centre"]

# Cover sheet input cells written by the pipeline
COVER_CELLS = {
    "company_code": "B4",
    "period": "B5",          # numeric YYYYMM, e.g. 202611 - the formulas key off this
    "fiscal_year": "B6",
    "currency": "B7",
    "generated_at": "B8",
    "template_version": "B9",
    "source": "B10",
    "validation_status": "B11",
}

# Checks sheet layout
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


def operating_profit(line_totals: dict) -> float:
    """Same arithmetic as the template formulas, done in Python."""
    rev = line_totals.get("Revenue", 0.0)
    cos = line_totals.get("Cost of sales", 0.0)
    opex = sum(line_totals.get(l, 0.0) for l in OPEX_LINES)
    return rev - cos - opex
