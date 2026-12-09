"""Adds a Forecast sheet and a Dashboard sheet to a filled report workbook.

Both are generated from the active spec, so they work for every report pack without changing
finance's template. Everything that can be a formula is a formula (linked to P&L Summary), so the
dashboard follows the report. Forecast numbers are the automation's own calculation, shown in blue.
"""
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.text import RichText
from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col

from . import report_spec as spec

FONT = "Arial"
NAVY, BLUE, GREY, RED = "1F3864", "5B9BD5", "A6A6A6", "C00000"
NUM = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
PTS = '+0.0%;-0.0%;"-"'
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

title_font = Font(name=FONT, size=14, bold=True, color=NAVY)
h2 = Font(name=FONT, size=11, bold=True, color=NAVY)
bold = Font(name=FONT, size=10, bold=True)
normal = Font(name=FONT, size=10)
note = Font(name=FONT, size=9, italic=True, color="808080")
inputs = Font(name=FONT, size=10, color="0000FF")       # hardcoded by the automation
link = Font(name=FONT, size=10, color="008000")          # pulled from another sheet
hdr_font = Font(name=FONT, size=10, bold=True, color="FFFFFF")
hdr_fill = PatternFill("solid", fgColor=NAVY)
tile_fill = PatternFill("solid", fgColor="F2F2F2")
top = Border(top=Side(style="thin", color="808080"))


def _label(period: int) -> str:
    return f"{MONTHS[period % 100 - 1]} {str(period // 100)[2:]}"


def _header(ws, row, values, widths=None):
    for i, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=i, value=v)
        c.font, c.fill = hdr_font, hdr_fill
        c.alignment = Alignment(horizontal="left" if i == 1 else "center", wrap_text=True,
                                vertical="center")
    ws.row_dimensions[row].height = 30


# --------------------------------------------------------------------------- Forecast sheet
def add_forecast_sheet(wb, f, year: int) -> dict:
    ws = wb.create_sheet("Forecast")
    ws.sheet_view.showGridLines = False
    top_line, kpi = spec.DATA_LINES[0], spec.KPI_LABEL
    n_dept = len(spec.DEPARTMENTS)
    ytd_col = col(3 + n_dept)                       # YTD column on P&L Summary

    ws["A1"] = "Forecast & full-year outlook"
    ws["A1"].font = title_font
    ws["A2"] = ("Statistical baseline from SAP actuals only - it extends past patterns and does not know "
                "about tenders, price changes or launches. Not finance's official forecast.")
    ws["A2"].font = note
    bt = f.backtest_mape
    bt_txt = ", ".join(f"{k} {v:.1f}%" for k, v in bt.items() if v is not None) or "n/a"
    ws["A3"] = (f"Method: {f.method}. History: {f.history_months} months. "
                f"Backtest error (last 3 months held out, MAPE): {bt_txt}.")
    ws["A3"].font = note

    # ---- full-year outlook: same row numbers as P&L Summary, so links are row-for-row
    hr = spec.SUMMARY_HEADER_ROW
    _header(ws, hr, ["Report line", f"Actual YTD {year}", "Forecast rest of year",
                     f"Full-year outlook {year}", f"Actual FY{year - 1}", "vs prior year",
                     "Next 12 months"])
    rows = {label: r for r, label, _, _ in spec.REPORT_ROWS if label}
    for r, label, kind, expr in spec.REPORT_ROWS:
        if kind == "blank":
            continue
        ws[f"A{r}"] = label
        ws[f"A{r}"].font = bold if kind != "data" else normal
        for c in "BCDEG":
            cell = ws[f"{c}{r}"]
            if kind == "data":
                if c == "B":
                    cell.value, cell.font = f"='P&L Summary'!{ytd_col}{r}", link
                elif c == "C":
                    cell.value, cell.font = round(f.rest_of_year(label), 2), inputs
                elif c == "D":
                    cell.value, cell.font = f"=B{r}+C{r}", normal
                elif c == "E":
                    py = f.prior_year.get(label)
                    cell.value, cell.font = (round(py, 2) if py is not None else None), inputs
                else:  # G
                    cell.value, cell.font = round(f.next_12(label), 2), inputs
            elif kind == "calc":
                cell.value, cell.font = spec.calc_formula(c, expr, rows), bold
            else:  # ratio
                num, den = rows[expr[0]], rows[expr[1]]
                cell.value, cell.font = f"=IF({c}{den}=0,0,{c}{num}/{c}{den})", bold
            cell.number_format = PCT if kind == "ratio" else NUM
            if kind == "calc":
                cell.border = top
        fcell = ws[f"F{r}"]
        if kind == "ratio":
            fcell.value, fcell.number_format = f"=D{r}-E{r}", PTS      # change in % points
        else:
            fcell.value, fcell.number_format = f"=IF(E{r}=0,0,D{r}/E{r}-1)", PTS
        fcell.font = bold if kind != "data" else normal
    first_data = next(r for r, _, k, _ in spec.REPORT_ROWS if k == "data")
    ws[f"C{first_data}"].comment = Comment(
        "Blue = calculated by the automation (forecast or prior-year actual from SAP). "
        "Green = linked to P&L Summary. Black = formula on this sheet.", "automation")
    last_row = spec.REPORT_ROWS[-1][0]
    ws[f"A{last_row + 1}"] = "vs prior year: % change; for margin rows, change in percentage points."
    ws[f"A{last_row + 1}"].font = note

    # ---- monthly trend table (feeds the dashboard charts)
    t0 = last_row + 4
    ws[f"A{t0 - 1}"] = "Monthly trend: actuals (last 24 months) and forecast (next 12 months)"
    ws[f"A{t0 - 1}"].font = h2
    _header(ws, t0, ["Period", "Month", "Type", f"{top_line} actual", f"{top_line} forecast",
                     f"{kpi} actual", f"{kpi} forecast", f"{kpi} low (80%)", f"{kpi} high (80%)"])
    hist = sorted(f.actual[top_line])[-24:]
    fut = sorted(f.forecast[top_line])
    r = t0 + 1
    for p in hist:
        a_top, a_kpi = f.actual[top_line][p], f.actual[kpi][p]
        vals = [p, _label(p), "Actual", a_top, None, a_kpi, None, None, None]
        if p == hist[-1]:            # forecast lines start from the last actual, so they connect
            vals[4], vals[6], vals[7], vals[8] = a_top, a_kpi, a_kpi, a_kpi
        _write_row(ws, r, vals)
        r += 1
    for p in fut:
        _write_row(ws, r, [p, _label(p), "Forecast", None, f.forecast[top_line][p], None,
                           f.forecast[kpi][p], f.kpi_low[p], f.kpi_high[p]])
        r += 1
    trend_last = r - 1

    ws.column_dimensions["A"].width = 32
    for c in "BCDEFGHI":
        ws.column_dimensions[c].width = 19
    ws.freeze_panes = f"B{hr + 1}"
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    return {"trend_first": t0 + 1, "trend_last": trend_last, "trend_header": t0}


def _write_row(ws, r, vals):
    for i, v in enumerate(vals, start=1):
        cell = ws.cell(row=r, column=i, value=round(v, 2) if isinstance(v, float) else v)
        if i == 1:
            cell.number_format = "0"
        elif i >= 4:
            cell.number_format = NUM
            cell.font = inputs
        if i <= 3:
            cell.font = normal


# --------------------------------------------------------------------------- Dashboard sheet
def _small_text(size_pt, bold_=False):
    cp = CharacterProperties(sz=int(size_pt * 100), b=bold_)
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])


def _style_chart(ch, title, y_fmt=NUM):
    ch.title = title
    for para in ch.title.tx.rich.p:                       # 11pt bold title instead of Excel's 18pt
        para.pPr = ParagraphProperties(defRPr=CharacterProperties(sz=1100, b=True))
        for run in para.r or []:
            run.rPr = CharacterProperties(sz=1100, b=True)
    ch.style = 2
    ch.roundedCorners = False
    ch.height, ch.width = 7.6, 16.5
    ch.legend.position = "b"
    ch.legend.overlay = False
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ch.y_axis.number_format = y_fmt
    ch.x_axis.txPr = _small_text(8)
    ch.y_axis.txPr = _small_text(8)
    ch.legend.txPr = _small_text(9)
    return ch


def _line(series, colour, dash=False, width=22000):
    series.smooth = False
    series.marker.symbol = "none"
    series.graphicalProperties.line.solidFill = colour
    series.graphicalProperties.line.width = width
    if dash:
        series.graphicalProperties.line.dashStyle = "dash"


def add_dashboard_sheet(wb, refs: dict, year: int):
    ws = wb.create_sheet("Dashboard")
    ws.sheet_view.showGridLines = False
    n_dept = len(spec.DEPARTMENTS)
    total_col, ytd_col = col(2 + n_dept), col(3 + n_dept)
    top_line, kpi = spec.DATA_LINES[0], spec.KPI_LABEL

    ws["B1"] = "Dashboard"
    ws["B1"].font = title_font
    ws["B2"] = "='P&L Summary'!A2"
    ws["B2"].font = normal
    ws["B3"] = "Every figure links to P&L Summary or Forecast. Forecast = statistical baseline, see Forecast sheet."
    ws["B3"].font = note
    ws.column_dimensions["A"].width = 2

    # ---- KPI tiles: 3 columns each + 1 spacer
    for i, label in enumerate(spec.DASHBOARD_TILES[:4]):
        c0 = 2 + i * 4
        cL, cV1, cV2 = col(c0), col(c0 + 1), col(c0 + 2)
        r = spec.row_of(label)
        fmt = PCT if spec.kind_of(label) == "ratio" else NUM
        ws.merge_cells(f"{cL}5:{cV2}5")
        ws[f"{cL}5"] = label
        ws[f"{cL}5"].font, ws[f"{cL}5"].fill = hdr_font, hdr_fill
        ws[f"{cL}5"].alignment = Alignment(horizontal="center")
        lines = [("Month", f"='P&L Summary'!{total_col}{r}", fmt, 14),
                 ("YTD", f"='P&L Summary'!{ytd_col}{r}", fmt, 11),
                 (f"FY{str(year)[2:]} outlook", f"=Forecast!D{r}", fmt, 11),
                 ("vs prior yr", f"=Forecast!F{r}", PTS, 11)]
        for j, (lab, formula, nf, size) in enumerate(lines):
            rr = 6 + j
            ws.merge_cells(f"{cV1}{rr}:{cV2}{rr}")
            ws[f"{cL}{rr}"] = lab
            ws[f"{cL}{rr}"].font = Font(name=FONT, size=9, color="595959")
            v = ws[f"{cV1}{rr}"]
            v.value, v.number_format = formula, nf
            v.font = Font(name=FONT, size=size, bold=(j == 0), color="1F1F1F")
            v.alignment = Alignment(horizontal="right")
            for c in (cL, cV1, cV2):
                ws[f"{c}{rr}"].fill = tile_fill
        ws.row_dimensions[6].height = 22
    for c in range(2, 2 + 16):
        ws.column_dimensions[col(c)].width = 3.5 if (c - 2) % 4 == 3 else 12.5

    # ---- chart data helpers (visible, below the charts: Excel skips hidden cells in charts)
    h0 = 48
    ws[f"B{h0 - 1}"] = "Chart data (linked to P&L Summary - do not edit)"
    ws[f"B{h0 - 1}"].font = note
    ws[f"B{h0}"], ws[f"C{h0}"] = "Department", f"{kpi} (month)"
    ws[f"F{h0}"], ws[f"G{h0}"] = "Cost line", "Month"
    for c in ("B", "C", "F", "G"):
        ws[f"{c}{h0}"].font = bold
    kr = spec.OPERATING_PROFIT_ROW
    for i in range(n_dept):
        pc = col(2 + i)
        ws[f"B{h0 + 1 + i}"] = f"='P&L Summary'!{pc}{spec.SUMMARY_HEADER_ROW}"
        ws[f"C{h0 + 1 + i}"] = f"='P&L Summary'!{pc}{kr}"
        ws[f"C{h0 + 1 + i}"].number_format = NUM
    for i, label in enumerate(spec.DASHBOARD_BARS):
        ws[f"F{h0 + 1 + i}"] = label
        ws[f"G{h0 + 1 + i}"] = f"='P&L Summary'!{total_col}{spec.row_of(label)}"
        ws[f"G{h0 + 1 + i}"].number_format = NUM

    fc = wb["Forecast"]
    t1, tN = refs["trend_first"], refs["trend_last"]
    cats = Reference(fc, min_col=2, min_row=t1, max_row=tN)

    ch1 = _style_chart(LineChart(), f"{top_line}: actual and forecast")
    ch1.add_data(Reference(fc, min_col=4, max_col=5, min_row=t1 - 1, max_row=tN), titles_from_data=True)
    ch1.set_categories(cats)
    _line(ch1.series[0], NAVY)
    _line(ch1.series[1], BLUE, dash=True)
    ch1.display_blanks = "gap"
    ws.add_chart(ch1, "B11")

    ch2 = _style_chart(LineChart(), f"{kpi}: actual, forecast and 80% range")
    ch2.add_data(Reference(fc, min_col=6, max_col=9, min_row=t1 - 1, max_row=tN), titles_from_data=True)
    ch2.set_categories(cats)
    _line(ch2.series[0], NAVY)
    _line(ch2.series[1], BLUE, dash=True)
    _line(ch2.series[2], GREY, dash=True, width=12700)
    _line(ch2.series[3], GREY, dash=True, width=12700)
    ch2.display_blanks = "gap"
    ws.add_chart(ch2, "J11")

    ch3 = _style_chart(BarChart(), f"{kpi} by department (month)")
    ch3.type = "col"
    ch3.add_data(Reference(ws, min_col=3, min_row=h0, max_row=h0 + n_dept), titles_from_data=True)
    ch3.set_categories(Reference(ws, min_col=2, min_row=h0 + 1, max_row=h0 + n_dept))
    ch3.series[0].graphicalProperties.solidFill = NAVY
    ch3.series[0].invertIfNegative = False
    ch3.legend = None
    ch3.x_axis.tickLblPos = "low"                 # labels below the chart, clear of negative bars
    ws.add_chart(ch3, "B29")

    ch4 = _style_chart(BarChart(), "Operating expenses by line (month)")
    ch4.type = "bar"
    nb = len(spec.DASHBOARD_BARS)
    ch4.add_data(Reference(ws, min_col=7, min_row=h0, max_row=h0 + nb), titles_from_data=True)
    ch4.set_categories(Reference(ws, min_col=6, min_row=h0 + 1, max_row=h0 + nb))
    ch4.series[0].graphicalProperties.solidFill = BLUE
    ch4.x_axis.scaling.orientation = "maxMin"      # first line at the top
    ch4.legend = None
    ch4.x_axis.tickLblPos = "low"
    ws.add_chart(ch4, "J29")
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 1
    ws.print_area = "A1:R46"
    return ws


def finish_order(wb):
    """Cover, Dashboard, P&L Summary, Forecast, Checks, Data - and open on the Dashboard."""
    order = ["Cover", "Dashboard", "P&L Summary", "Forecast", "Checks", "Data"]
    wb._sheets = [wb[n] for n in order if n in wb.sheetnames] + \
                 [s for s in wb.worksheets if s.title not in order]
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = False
    if "Dashboard" in wb.sheetnames:
        wb.active = wb.sheetnames.index("Dashboard")
        wb["Dashboard"].sheet_view.tabSelected = True
