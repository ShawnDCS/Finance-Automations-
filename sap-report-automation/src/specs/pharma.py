"""Spec: pharma affiliate P&L (gross-to-net, functional cost lines, EBIT)."""

NAME = "pharma"
TEMPLATE_VERSION = "v1"
TEMPLATE_FILE = "Pharma_Affiliate_PL_Template_v1.xlsx"
TITLE = "Affiliate Monthly P&L"
SUMMARY_TITLE = "Affiliate P&L by Function"
SUMMARY_NOTE = ("Local currency. Net sales = Gross sales - Gross-to-net deductions (rebates, "
                "chargebacks, returns, discounts). EBIT = Gross margin - Operating expenses.")

DEPARTMENTS = ["Commercial", "Medical & Regulatory", "Supply Chain", "G&A"]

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
    (20, "Total operating expenses", "calc",
     [(1, "Selling & marketing"), (1, "Medical & regulatory affairs"),
      (1, "Research & development"), (1, "Distribution & logistics"),
      (1, "General & administrative"), (1, "Depreciation & amortisation")]),
    (21, "", "blank", None),
    (22, "Operating profit", "calc", [(1, "Gross margin"), (-1, "Total operating expenses")]),
    (23, "Operating margin", "ratio", ("Operating profit", "Net sales")),
]

KPI_LABEL = "Operating profit"

# Dashboard: KPI tiles (any report rows) and the cost lines in the bar chart
DASHBOARD_TILES = ["Net sales", "Operating profit", "Gross margin %", "Operating margin"]
DASHBOARD_BARS = ["Selling & marketing", "Medical & regulatory affairs", "Research & development",
                  "Distribution & logistics", "General & administrative", "Depreciation & amortisation"]
