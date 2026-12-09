"""Builds the DEMO mapping workbook (config/mapping.xlsx).

This is the file finance reviews and signs off: which G/L accounts roll into
which report line, and which cost centres belong to which department.
In real life you build it together with finance from SAP's chart of accounts
(SKA1/SKAT) and cost-centre master (CSKS/CSKT).

Usage:  python tools/make_mapping.py [--scenario basic|pharma]
"""
import argparse
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
OUTS = {"basic": ROOT / "config" / "mapping.xlsx",
        "pharma": ROOT / "config" / "pharma" / "mapping.xlsx",
        "group": ROOT / "config" / "group" / "mapping.xlsx"}

GROUP_GL_MAPPING = [
    (400000, 449999, "Gross sales", -1, "Gross invoiced sales, all channels"),
    (450000, 499999, "Gross-to-net deductions", 1, "Rebates, chargebacks, returns, trade discounts"),
    (500000, 599999, "Cost of goods sold", 1, "Standard cost, PPV, expiry write-offs, inbound freight"),
    (610000, 619999, "Selling & marketing", 1, "Field force, incentives, HCP engagement, samples, promotion"),
    (620000, 629999, "Medical & regulatory affairs", 1, "Medical affairs, registrations, pharmacovigilance"),
    (630000, 639999, "Research & development", 1, "Local clinical trials, investigators, CROs"),
    (640000, 649999, "Distribution & logistics", 1, "3PL, cold chain, outbound freight, supply chain staff"),
    (650000, 659999, "General & administrative", 1, "Finance, HR, IT, legal, rent, insurance"),
    (660000, 669999, "Depreciation & amortisation", 1, "PPE depreciation, software amortisation"),
    (670000, 679999, "Restructuring & one-off items", 1, "Restructuring programmes, impairments"),
    (710000, 719999, "Net finance costs", 1, "Intercompany loan interest less deposit interest"),
    (720000, 729999, "Foreign exchange (gain)/loss", 1, "Revaluation of foreign-currency balances"),
    (800000, 899999, "Income tax expense", 1, "Current income tax"),
]

# Pharma affiliate chart of accounts -> report lines (agreed with finance)
PHARMA_GL_MAPPING = [
    (400000, 449999, "Gross sales", -1, "Gross invoiced sales, all channels"),
    (450000, 499999, "Gross-to-net deductions", 1, "Rebates, chargebacks, returns, trade discounts"),
    (500000, 599999, "Cost of goods sold", 1, "Standard cost, PPV, expiry write-offs, inbound freight"),
    (610000, 619999, "Selling & marketing", 1, "Field force, incentives, HCP engagement, samples, promotion"),
    (620000, 629999, "Medical & regulatory affairs", 1, "Medical affairs, registrations, pharmacovigilance"),
    (630000, 639999, "Research & development", 1, "Local clinical trials, investigators, CROs"),
    (640000, 649999, "Distribution & logistics", 1, "3PL, cold chain, outbound freight, supply chain staff"),
    (650000, 659999, "General & administrative", 1, "Finance, HR, IT, legal, rent, insurance"),
    (660000, 669999, "Depreciation & amortisation", 1, "PPE depreciation, software amortisation"),
]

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


def build(scenario="basic"):
    if scenario in ("pharma", "group"):
        sys.path.insert(0, str(ROOT / "mock_sap"))
        M = __import__("pharma_master" if scenario == "pharma" else "group_master")
        gl_rows = PHARMA_GL_MAPPING if scenario == "pharma" else GROUP_GL_MAPPING
        cc_rows = [(M.cc_code(co, s), d[0], f"{co} {d[1]}")
                   for co in M.COMPANIES for s, d in M.COST_CENTRES.items()]
    else:
        gl_rows, cc_rows = GL_MAPPING, CC_MAPPING
    out = OUTS[scenario]
    wb = Workbook()
    wb.remove(wb.active)
    sheet(wb, "GL_Mapping", ["GL_From", "GL_To", "Report_Line", "Sign", "Notes"],
          gl_rows, [12, 12, 30, 8, 55])
    sheet(wb, "CostCentre_Mapping", ["Cost_Centre", "Department", "Description"],
          cc_rows, [14, 22, 36])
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
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"Mapping written: {out.relative_to(ROOT)} ({len(gl_rows)} GL ranges, {len(cc_rows)} cost centres)")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--scenario", default="basic", choices=list(OUTS))
    build(p.parse_args().scenario)
