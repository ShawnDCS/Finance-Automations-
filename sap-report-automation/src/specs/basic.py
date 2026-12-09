"""Spec: basic monthly P&L by department (the original small demo)."""

NAME = "basic"
TEMPLATE_VERSION = "v1"
TEMPLATE_FILE = "Finance_Monthly_PL_Template_v1.xlsx"
TITLE = "Monthly P&L Report"
SUMMARY_TITLE = "Profit & Loss by Department"
SUMMARY_NOTE = ("Revenue shown positive, costs shown positive. "
                "Operating profit = Revenue - Cost of sales - Operating expenses.")

DEPARTMENTS = ["Sales", "Operations", "Admin"]

# (row, label, kind, expr)
#   data  -> SUMIFS from the Data sheet
#   calc  -> list of (sign, label): +1 / -1 of other rows
#   ratio -> (numerator label, denominator label)
#   blank -> spacer
REPORT_ROWS = [
    (6, "Revenue", "data", None),
    (7, "Cost of sales", "data", None),
    (8, "Gross profit", "calc", [(1, "Revenue"), (-1, "Cost of sales")]),
    (9, "", "blank", None),
    (10, "Staff costs", "data", None),
    (11, "Rent", "data", None),
    (12, "Utilities", "data", None),
    (13, "Marketing", "data", None),
    (14, "Depreciation", "data", None),
    (15, "Other operating expenses", "data", None),
    (16, "Total operating expenses", "calc",
     [(1, "Staff costs"), (1, "Rent"), (1, "Utilities"), (1, "Marketing"),
      (1, "Depreciation"), (1, "Other operating expenses")]),
    (17, "", "blank", None),
    (18, "Operating profit", "calc", [(1, "Gross profit"), (-1, "Total operating expenses")]),
    (19, "Operating margin", "ratio", ("Operating profit", "Revenue")),
]

KPI_LABEL = "Operating profit"

# Dashboard: KPI tiles (any report rows) and the cost lines in the bar chart
DASHBOARD_TILES = ["Revenue", "Operating profit", "Gross profit", "Operating margin"]
DASHBOARD_BARS = ["Staff costs", "Rent", "Utilities", "Marketing", "Depreciation", "Other operating expenses"]
