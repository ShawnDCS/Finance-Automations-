"""Builds the DEMO finance template.

In real life finance gives you their template and you skip this script.
It exists only because the pilot has no real template yet.

Usage:  python tools/make_template.py
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import report_spec as spec  # noqa: E402

OUT = ROOT / "templates" / f"Finance_Monthly_PL_Template_{spec.TEMPLATE_VERSION}.xlsx"

FONT = "Arial"
NAVY = "1F3864"
NUM = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'

title_font = Font(name=FONT, size=14, bold=True, color=NAVY)
bold = Font(name=FONT, size=10, bold=True)
normal = Font(name=FONT, size=10)
hdr_font = Font(name=FONT, size=10, bold=True, color="FFFFFF")
hdr_fill = PatternFill("solid", fgColor=NAVY)
input_fill = PatternFill("solid", fgColor="FFF2CC")
thin = Side(style="thin", color="808080")
top_border = Border(top=thin)
double_top = Border(top=thin, bottom=Side(style="double", color="808080"))


def col(i):  # 1 -> A
    return chr(64 + i)


def build():
    wb = Workbook()

    # ---------------- Cover ----------------
    cv = wb.active
    cv.title = "Cover"
    cv["A1"] = "Monthly P&L Report"
    cv["A1"].font = title_font
    cv["A2"] = "Yellow cells are filled by the automation. Do not edit manually."
    cv["A2"].font = Font(name=FONT, size=9, italic=True, color="808080")
    labels = {
        "company_code": "Company code", "period": "Period (YYYYMM)",
        "fiscal_year": "Fiscal year", "currency": "Currency",
        "generated_at": "Generated at", "template_version": "Template version",
        "source": "Data source", "validation_status": "Validation status",
    }
    for key, cell in spec.COVER_CELLS.items():
        r = int(cell[1:])
        cv[f"A{r}"] = labels[key]
        cv[f"A{r}"].font = bold
        cv[cell].fill = input_fill
        cv[cell].font = normal
        cv[cell].alignment = Alignment(horizontal="left")
    cv[spec.COVER_CELLS["template_version"]] = spec.TEMPLATE_VERSION
    cv[spec.COVER_CELLS["period"]].number_format = "0"
    cv[spec.COVER_CELLS["fiscal_year"]].number_format = "0"
    cv.column_dimensions["A"].width = 22
    cv.column_dimensions["B"].width = 42

    # ---------------- P&L Summary ----------------
    ps = wb.create_sheet("P&L Summary")
    ps["A1"] = "Profit & Loss by Department"
    ps["A1"].font = title_font
    ps["A2"] = '="Company "&Cover!B4&"  |  Period "&Cover!B5&"  |  "&Cover!B7'
    ps["A2"].font = normal
    ps["A3"] = "Revenue shown positive, costs shown positive. Operating profit = Revenue - Cost of sales - Operating expenses."
    ps["A3"].font = Font(name=FONT, size=9, italic=True, color="808080")

    hr = spec.SUMMARY_HEADER_ROW
    for i, h in enumerate(spec.SUMMARY_HEADERS, start=1):
        c = ps.cell(row=hr, column=i, value=h)
        c.font, c.fill = hdr_font, hdr_fill
        c.alignment = Alignment(horizontal="center" if i > 1 else "left")

    dept_cols = [col(i) for i in range(2, 2 + len(spec.DEPARTMENTS))]   # B..D
    total_col = col(2 + len(spec.DEPARTMENTS))                           # E
    ytd_col = col(3 + len(spec.DEPARTMENTS))                             # F
    rows = {label: r for r, label, _ in spec.REPORT_ROWS if label}

    for r, label, kind in spec.REPORT_ROWS:
        ps[f"A{r}"] = label or None
        ps[f"A{r}"].font = bold if kind == "formula" else normal
        if kind == "blank":
            continue
        for c in dept_cols + [total_col, ytd_col]:
            if kind == "data":
                if c in dept_cols:
                    f = (f"=SUMIFS(Data!$D:$D,Data!$A:$A,Cover!$B$5,"
                         f"Data!$B:$B,{c}${hr},Data!$C:$C,$A{r})")
                elif c == total_col:
                    f = f"=SUM({dept_cols[0]}{r}:{dept_cols[-1]}{r})"
                else:  # YTD: all periods of the fiscal year up to the report period
                    f = (f'=SUMIFS(Data!$D:$D,Data!$A:$A,"<="&Cover!$B$5,'
                         f'Data!$A:$A,">="&(Cover!$B$6*100+1),Data!$C:$C,$A{r})')
            else:
                if label == "Gross profit":
                    f = f"={c}{rows['Revenue']}-{c}{rows['Cost of sales']}"
                elif label == "Total operating expenses":
                    f = f"=SUM({c}{rows['Staff costs']}:{c}{rows['Other operating expenses']})"
                elif label == "Operating profit":
                    f = f"={c}{rows['Gross profit']}-{c}{rows['Total operating expenses']}"
                elif label == "Operating margin":
                    f = f'=IF({c}{rows["Revenue"]}=0,0,{c}{rows["Operating profit"]}/{c}{rows["Revenue"]})'
            cell = ps[f"{c}{r}"]
            cell.value = f
            cell.number_format = PCT if label == "Operating margin" else NUM
            cell.font = bold if kind == "formula" else normal
            if label in ("Gross profit", "Total operating expenses"):
                cell.border = top_border
            if label == "Operating profit":
                cell.border = double_top
    ps.column_dimensions["A"].width = 30
    for c in dept_cols + [total_col, ytd_col]:
        ps.column_dimensions[c].width = 16
    ps.freeze_panes = f"B{hr + 1}"

    # ---------------- Checks ----------------
    ck = wb.create_sheet("Checks")
    ck["A1"] = "Validation checks (written by the automation)"
    ck["A1"].font = title_font
    for i, h in enumerate(["Check", "Status", "Detail"], start=1):
        c = ck.cell(row=spec.CHECKS_HEADER_ROW, column=i, value=h)
        c.font, c.fill = hdr_font, hdr_fill
    ck["F3"], ck["G3"] = "Formula self-check", "Value"
    for c in ("F3", "G3"):
        ck[c].font, ck[c].fill = hdr_font, hdr_fill
    op = spec.OPERATING_PROFIT_ROW
    recon = [
        ("pipeline_op_month", "Operating profit, month (pipeline)", None),
        ("template_op_month", "Operating profit, month (template)", f"='P&L Summary'!{total_col}{op}"),
        ("diff_month", "Difference", "=G5-G4"),
        ("pipeline_op_ytd", "Operating profit, YTD (pipeline)", None),
        ("template_op_ytd", "Operating profit, YTD (template)", f"='P&L Summary'!{ytd_col}{op}"),
        ("diff_ytd", "Difference", "=G8-G7"),
    ]
    for key, label, formula in recon:
        cell = spec.RECON_CELLS[key]
        r = int(cell[1:])
        ck[f"F{r}"] = label
        ck[f"F{r}"].font = bold if label == "Difference" else normal
        ck[cell].number_format = NUM
        if formula:
            ck[cell] = formula
        else:
            ck[cell].fill = input_fill
            ck[cell].font = Font(name=FONT, size=10, color="0000FF")
            ck[cell].comment = Comment(
                "Hardcoded by the pipeline: operating profit recomputed in Python "
                "from the SAP extract, independently of the template formulas.", "automation")
    ck.conditional_formatting.add(
        "B4:B50", CellIsRule(operator="equal", formula=['"PASS"'],
                             fill=PatternFill("solid", fgColor="C6EFCE"), font=Font(color="006100")))
    ck.conditional_formatting.add(
        "B4:B50", CellIsRule(operator="equal", formula=['"FAIL"'],
                             fill=PatternFill("solid", fgColor="FFC7CE"), font=Font(color="9C0006")))
    ck.conditional_formatting.add(
        "B4:B50", CellIsRule(operator="equal", formula=['"WARN"'],
                             fill=PatternFill("solid", fgColor="FFEB9C"), font=Font(color="9C5700")))
    ck.column_dimensions["A"].width = 42
    ck.column_dimensions["B"].width = 9
    ck.column_dimensions["C"].width = 70
    ck.column_dimensions["F"].width = 36
    ck.column_dimensions["G"].width = 16

    # ---------------- Data (hidden) ----------------
    dt = wb.create_sheet("Data")
    for i, h in enumerate(spec.DATA_HEADERS, start=1):
        c = dt.cell(row=1, column=i, value=h)
        c.font, c.fill = hdr_font, hdr_fill
    for i, w in enumerate([10, 14, 28, 16, 12, 12], start=1):
        dt.column_dimensions[col(i)].width = w
    dt.sheet_state = "hidden"

    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False if ws.title != "Data" else True
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(f"Template written: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    build()
