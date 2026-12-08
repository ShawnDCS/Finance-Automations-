"""Builds the DEMO mapping workbook (config/mapping.xlsx).

This is the file finance reviews and signs off: which G/L accounts roll into
which report line, and which cost centres belong to which department.
In real life you build it together with finance from SAP's chart of accounts
(SKA1/SKAT) and cost-centre master (CSKS/CSKT).

Usage:  python tools/make_mapping.py
"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "config" / "mapping.xlsx"

# GL_From, GL_To, Report line, Sign, Notes
# Sign: SAP stores credits as negative. Revenue is a credit, so Sign = -1 flips it positive.
GL_MAPPING = [
    (400000, 419999, "Revenue", -1, "Sales revenue (domestic + export)"),
    (500000, 519999, "Cost of sales", 1, "Materials, freight-in"),
    (600000, 609999, "Staff costs", 1, "Salaries, EPF, SOCSO, allowances"),
    (610000, 619999, "Rent", 1, "Office and warehouse rent"),
    (620000, 629999, "Utilities", 1, "Electricity, water, telco"),
    (630000, 639999, "Marketing", 1, "Advertising, events"),
    (640000, 649999, "Depreciation", 1, "Depreciation of PPE"),
    (650000, 659999, "Other operating expenses", 1, "Travel, office supplies, professional fees"),
]

CC_MAPPING = [
    ("CC1100", "Sales", "Sales - Central"),
    ("CC1200", "Sales", "Sales - Southern"),
    ("CC2100", "Operations", "Warehouse & Logistics"),
    ("CC3100", "Admin", "HR & Admin"),
    ("CC3200", "Admin", "Finance"),
]

hdr_font = Font(name="Arial", bold=True, color="FFFFFF")
hdr_fill = PatternFill("solid", fgColor="1F3864")
body = Font(name="Arial", size=10)


def sheet(wb, title, headers, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill = hdr_font, hdr_fill
    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = body
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    ws.freeze_panes = "A2"
    return ws


def build():
    wb = Workbook()
    wb.remove(wb.active)
    sheet(wb, "GL_Mapping", ["GL_From", "GL_To", "Report_Line", "Sign", "Notes"],
          GL_MAPPING, [12, 12, 28, 8, 45])
    sheet(wb, "CostCentre_Mapping", ["Cost_Centre", "Department", "Description"],
          CC_MAPPING, [14, 14, 30])
    rd = wb.create_sheet("README")
    for line in [
        "How to maintain this file",
        "GL_Mapping: every P&L account (range in config/settings.json) must fall in exactly one range.",
        "Sign: -1 for credit-natured lines (revenue) so they show positive; +1 for costs.",
        "CostCentre_Mapping: every cost centre posted on a P&L account needs a department.",
        "Department names must match the column headers on the template's P&L Summary sheet.",
        "Changes to this file should be reviewed and signed off by finance.",
    ]:
        rd.append([line])
    rd["A1"].font = Font(name="Arial", bold=True, size=12)
    rd.column_dimensions["A"].width = 100
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(f"Mapping written: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
