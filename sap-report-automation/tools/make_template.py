"""Builds a DEMO finance template from a spec (src/specs/<name>.py).

In real life finance gives you their template and you skip this script.
It exists only because the pilot has no real template yet.

Usage:  python tools/make_template.py [--spec basic|pharma]
"""
import argparse
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import report_spec as spec  # noqa: E402

FONT = "Arial"
NAVY = "1F3864"
NUM = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'

title_font = Font(name=FONT, size=14, bold=True, color=NAVY)
bold = Font(name=FONT, size=10, bold=True)
normal = Font(name=FONT, size=10)
italic_note = Font(name=FONT, size=9, italic=True, color="808080")
hdr_font = Font(name=FONT, size=10, bold=True, color="FFFFFF")
hdr_fill = PatternFill("solid", fgColor=NAVY)
input_fill = PatternFill("solid", fgColor="FFF2CC")
thin = Side(style="thin", color="808080")
top_border = Border(top=thin)
double_top = Border(top=thin, bottom=Side(style="double", color="808080"))

COVER_LABELS = {
    "company_code": "Company code", "period": "Period (YYYYMM)", "fiscal_year": "Fiscal year",
    "currency": "Currency", "generated_at": "Generated at", "template_version": "Template version",
    "source": "Data source", "validation_status": "Validation status", "entity_name": "Legal entity",
}


def calc_formula(c, expr, rows):
    """[(+1,'A'),(+1,'B'),…] -> =SUM(c1:c2) when contiguous and all +, else =cA-cB+…"""
    refs = [rows[label] for _, label in expr]
    if all(s == 1 for s, _ in expr) and refs == list(range(refs[0], refs[0] + len(refs))):
        return f"=SUM({c}{refs[0]}:{c}{refs[-1]})"
    parts = "".join(("+" if s == 1 else "-") + f"{c}{rows[label]}" for s, label in expr)
    return "=" + parts.lstrip("+")


def build(spec_name: str):
    spec.use(spec_name, extra_dirs=[ROOT / "src" / "specs"])
    out = ROOT / "templates" / spec.TEMPLATE_FILE
    wb = Workbook()

    # ---------------- Cover ----------------
    cv = wb.active
    cv.title = "Cover"
    cv["A1"] = spec.TITLE
    cv["A1"].font = title_font
    cv["A2"] = "Yellow cells are filled by the automation. Do not edit manually."
    cv["A2"].font = italic_note
    for key, cell in spec.COVER_CELLS.items():
        r = int(cell[1:])
        cv[f"A{r}"] = COVER_LABELS[key]
        cv[f"A{r}"].font = bold
        cv[cell].fill = input_fill
        cv[cell].font = normal
        cv[cell].alignment = Alignment(horizontal="left")
    cv[spec.COVER_CELLS["template_version"]] = f"{spec.NAME} {spec.TEMPLATE_VERSION}"
    cv[spec.COVER_CELLS["period"]].number_format = "0"
    cv[spec.COVER_CELLS["fiscal_year"]].number_format = "0"
    cv.column_dimensions["A"].width = 22
    cv.column_dimensions["B"].width = 48

    # ---------------- P&L Summary ----------------
    ps = wb.create_sheet("P&L Summary")
    ps["A1"] = spec.SUMMARY_TITLE
    ps["A1"].font = title_font
    ps["A2"] = '=Cover!B12&"  |  "&Cover!B4&"  |  Period "&Cover!B5&"  |  "&Cover!B7'
    ps["A2"].font = normal
    ps["A3"] = spec.SUMMARY_NOTE
    ps["A3"].font = italic_note

    hr = spec.SUMMARY_HEADER_ROW
    for i, h in enumerate(spec.SUMMARY_HEADERS, start=1):
        c = ps.cell(row=hr, column=i, value=h)
        c.font, c.fill = hdr_font, hdr_fill
        c.alignment = Alignment(horizontal="center" if i > 1 else "left", wrap_text=True)
    ps.row_dimensions[hr].height = 28

    n = len(spec.DEPARTMENTS)
    dept_cols = [col(i) for i in range(2, 2 + n)]
    total_col, ytd_col = col(2 + n), col(3 + n)
    rows = {label: r for r, label, _, _ in spec.REPORT_ROWS if label}

    for r, label, kind, expr in spec.REPORT_ROWS:
        ps[f"A{r}"] = label or None
        ps[f"A{r}"].font = bold if kind in ("calc", "ratio") else normal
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
            elif kind == "calc":
                f = calc_formula(c, expr, rows)
            else:  # ratio
                num, den = rows[expr[0]], rows[expr[1]]
                f = f"=IF({c}{den}=0,0,{c}{num}/{c}{den})"
            cell = ps[f"{c}{r}"]
            cell.value = f
            cell.number_format = PCT if kind == "ratio" else NUM
            cell.font = bold if kind in ("calc", "ratio") else normal
            if kind == "calc":
                cell.border = double_top if label == spec.KPI_LABEL else top_border
    ps.column_dimensions["A"].width = 32
    for c in dept_cols + [total_col, ytd_col]:
        ps.column_dimensions[c].width = 17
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
    kpi = spec.KPI_LABEL
    recon = [
        ("pipeline_op_month", f"{kpi}, month (pipeline)", None),
        ("template_op_month", f"{kpi}, month (template)", f"='P&L Summary'!{total_col}{op}"),
        ("diff_month", "Difference", "=G5-G4"),
        ("pipeline_op_ytd", f"{kpi}, YTD (pipeline)", None),
        ("template_op_ytd", f"{kpi}, YTD (template)", f"='P&L Summary'!{ytd_col}{op}"),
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
                f"Hardcoded by the pipeline: {kpi.lower()} recomputed in Python from the SAP "
                "extract, independently of the template formulas.", "automation")
    for status, fill, font in (("PASS", "C6EFCE", "006100"), ("FAIL", "FFC7CE", "9C0006"),
                               ("WARN", "FFEB9C", "9C5700")):
        ck.conditional_formatting.add("B4:B50", CellIsRule(
            operator="equal", formula=[f'"{status}"'],
            fill=PatternFill("solid", fgColor=fill), font=Font(color=font)))
    for c, w in (("A", 42), ("B", 9), ("C", 70), ("F", 40), ("G", 18)):
        ck.column_dimensions[c].width = w

    # ---------------- Data (hidden) ----------------
    dt = wb.create_sheet("Data")
    for i, h in enumerate(spec.DATA_HEADERS, start=1):
        c = dt.cell(row=1, column=i, value=h)
        c.font, c.fill = hdr_font, hdr_fill
    for i, w in enumerate([10, 22, 30, 18, 12, 12], start=1):
        dt.column_dimensions[col(i)].width = w
    dt.sheet_state = "hidden"

    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = ws.title == "Data"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"Template written: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--spec", default="basic")
    build(p.parse_args().spec)
