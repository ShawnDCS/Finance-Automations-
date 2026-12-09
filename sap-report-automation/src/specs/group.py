"""Spec: big-pharma affiliate P&L down to net profit (gross-to-net, functional opex, one-offs,
finance costs, FX, tax)."""

NAME = "group"
TEMPLATE_VERSION = "v1"
TEMPLATE_FILE = "Group_Affiliate_PL_Template_v1.xlsx"
TITLE = "Affiliate Monthly P&L - Meridian Pharma Group"
SUMMARY_TITLE = "Affiliate P&L by Function, to Net Profit"
SUMMARY_NOTE = ("Local currency. Net sales = Gross sales - Gross-to-net deductions. Operating profit = Gross margin "
                "- Operating expenses (incl. restructuring & one-offs). Net profit = Profit before tax - Income tax.")

DEPARTMENTS = ["Commercial", "Medical & Regulatory", "Supply Chain", "G&A"]

OPEX = ["Selling & marketing", "Medical & regulatory affairs", "Research & development",
        "Distribution & logistics", "General & administrative", "Depreciation & amortisation",
        "Restructuring & one-off items"]

REPORT_ROWS = [
    (6, "Gross sales", "data", None),
    (7, "Gross-to-net deductions", "data", None),
    (8, "Net sales", "calc", [(1, "Gross sales"), (-1, "Gross-to-net deductions")]),
    (9, "", "blank", None),
    (10, "Cost of goods sold", "data", None),
    (11, "Gross margin", "calc", [(1, "Net sales"), (-1, "Cost of goods sold")]),
    (12, "Gross margin %", "ratio", ("Gross margin", "Net sales")),
    (13, "", "blank", None),
    (14, "Selling & marketing", "data", None),
    (15, "Medical & regulatory affairs", "data", None),
    (16, "Research & development", "data", None),
    (17, "Distribution & logistics", "data", None),
    (18, "General & administrative", "data", None),
    (19, "Depreciation & amortisation", "data", None),
    (20, "Restructuring & one-off items", "data", None),
    (21, "Total operating expenses", "calc", [(1, line) for line in OPEX]),
    (22, "", "blank", None),
    (23, "Operating profit", "calc", [(1, "Gross margin"), (-1, "Total operating expenses")]),
    (24, "Operating margin", "ratio", ("Operating profit", "Net sales")),
    (25, "", "blank", None),
    (26, "Net finance costs", "data", None),
    (27, "Foreign exchange (gain)/loss", "data", None),
    (28, "Profit before tax", "calc",
     [(1, "Operating profit"), (-1, "Net finance costs"), (-1, "Foreign exchange (gain)/loss")]),
    (29, "Income tax expense", "data", None),
    (30, "Net profit", "calc", [(1, "Profit before tax"), (-1, "Income tax expense")]),
    (31, "Effective tax rate", "ratio", ("Income tax expense", "Profit before tax")),
]

KPI_LABEL = "Operating profit"

DASHBOARD_TILES = ["Net sales", "Operating profit", "Net profit", "Operating margin"]
DASHBOARD_BARS = OPEX
