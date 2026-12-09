"""Adds a Forecast sheet and a Dashboard sheet to a filled report workbook.

Both are generated from the active spec, so they work for every report pack without changing
finance's template. Everything that can be a formula is a formula (linked to P&L Summary), so the
dashboard follows the report. Forecast numbers are the automation's own calculation, shown in blue.

Layout rules (keep reports easy to read):
  * one font (Arial) everywhere, charts included; titles 14-16, headers 10-11 bold, body 10, notes 9 italic
  * dashboard amounts scaled to k / m / bn so tiles and axes stay short; full precision stays on P&L Summary
  * charts aligned to the tile grid, titles never overlap the plot, quarterly axis labels
  * no placeholder dashes or error triangles: missing comparisons are left blank / "n/a"
"""
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.axis import ChartLines
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.chart.text import RichText
from openpyxl.comments import Comment
from openpyxl.drawing.line import LineProperties
from openpyxl.drawing.text import CharacterProperties, Paragraph, ParagraphProperties
from openpyxl.drawing.text import Font as DFont
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as col

from . import report_spec as spec

FONT = "Arial"
NAVY, BLUE, GREY, INK, MUTED = "1F3864", "5B9BD5", "A6A6A6", "262626", "595959"
NUM = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
PTS = '+0.0%;-0.0%;0.0%'
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

title_font = Font(name=FONT, size=14, bold=True, color=NAVY)
h2 = Font(name=FONT, size=11, bold=True, color=NAVY)
bold = Font(name=FONT, size=10, bold=True, color=INK)
normal = Font(name=FONT, size=10, color=INK)
note = Font(name=FONT, size=9, italic=True, color="808080")
inputs = Font(name=FONT, size=10, color="0000FF")       # calculated by the automation
link = Font(name=FONT, size=10, color="008000")          # linked from another sheet
hdr_font = Font(name=FONT, size=10, bold=True, color="FFFFFF")
hdr_fill = PatternFill("solid", fgColor=NAVY)
tile_fill = PatternFill("solid", fgColor="F3F5F9")
band = Side(style="thin", color="BFBFBF")
top = Border(top=band)


# --------------------------------------------------------------------------- helpers
def _label(period: int) -> str:
    return f"{MONTHS[period % 100 - 1]} {str(period // 100)[2:]}"


def unit_for(value: float):
    """Pick a display unit so dashboard numbers stay short: (suffix, commas, words)."""
    v = abs(value)
    if v >= 1e10:
        return "bn", ",,,", "billions"
    if v >= 1e7:
        return "m", ",,", "millions"
    if v >= 1e4:
        return "k", ",", "thousands"
    return "", "", "units"


def scaled_fmt(unit, decimals=1):
    suffix, commas, _ = unit
    d = "." + "0" * decimals if decimals else ""
    s = f" {suffix}" if suffix else ""
    return f'#,##0{d}{commas}"{s}";(#,##0{d}{commas}"{s}");"-"'


def _header(ws, row, values, first_col=1):
    for i, v in enumerate(values):
        c = ws.cell(row=row, column=first_col + i, value=v)
        c.font, c.fill = hdr_font, hdr_fill
        c.alignment = Alignment(horizontal="left" if i == 0 else "center", vertical="center",
                                wrap_text=True)
    ws.row_dimensions[row].height = 30


def _print_setup(ws, fit_height=0, area=None):
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, fit_height
    if area:
        ws.print_area = area


# --------------------------------------------------------------------------- Forecast sheet
def add_forecast_sheet(wb, f, year: int) -> dict:
    ws = wb.create_sheet("Forecast")
    ws.sheet_view.showGridLines = False
    top_line, kpi = spec.DATA_LINES[0], spec.KPI_LABEL
    n_dept = len(spec.DEPARTMENTS)
    total_col, ytd_col = col(2 + n_dept), col(3 + n_dept)
    has_py = all(line in f.prior_year for line in spec.DATA_LINES)

    ws["A1"] = "Forecast & full-year outlook"
    ws["A1"].font = title_font
    ws["A2"] = ("Statistical baseline from SAP actuals only. It extends past patterns and does not know about "
                "tenders, price changes or launches, so it is a reference point, not finance's official forecast.")
    ws["A2"].font = note
    bt = ", ".join(f"{k} {v:.1f}%" for k, v in f.backtest_mape.items() if v is not None) or "n/a"
    ws["A3"] = (f"Method: {f.method}  |  History: {f.history_months} months  |  "
                f"Backtest error (last 3 months held out): {bt}")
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
            if c == "E" and not has_py:
                continue                                   # no prior year in the data: leave blank
            if kind == "data":
                value, font = {
                    "B": (f"='P&L Summary'!{ytd_col}{r}", link),
                    "C": (round(f.rest_of_year(label), 2), inputs),
                    "D": (f"=B{r}+C{r}", normal),
                    "E": (round(f.prior_year.get(label, 0.0), 2), inputs),
                    "G": (round(f.next_12(label), 2), inputs),
                }[c]
            elif kind == "calc":
                value, font = spec.calc_formula(c, expr, rows), bold
            else:
                num, den = rows[expr[0]], rows[expr[1]]
                value, font = f"=IF({c}{den}=0,0,{c}{num}/{c}{den})", bold
            cell.value, cell.font = value, font
            cell.number_format = PCT if kind == "ratio" else NUM
            if kind == "calc":
                cell.border = top
        fc = ws[f"F{r}"]
        if has_py:
            fc.value = (f'=IF(E{r}="","",D{r}-E{r})' if kind == "ratio"
                        else f'=IF(OR(E{r}="",E{r}=0),"",D{r}/E{r}-1)')
            fc.number_format = PTS
        fc.font = bold if kind != "data" else normal
        if kind == "calc":
            fc.border = top
    first_data = next(r for r, _, k, _ in spec.REPORT_ROWS if k == "data")
    ws[f"C{first_data}"].comment = Comment(
        "Blue = calculated by the automation (forecast, prior-year actual). Green = linked to "
        "P&L Summary. Black = formula on this sheet.", "automation")
    last_row = spec.REPORT_ROWS[-1][0]
    ws[f"A{last_row + 1}"] = ("vs prior year: % change; margin rows show the change in percentage points."
                              if has_py else
                              f"FY{year - 1} data not found in the SAP data folder, so there is no prior-year comparison.")
    ws[f"A{last_row + 1}"].font = note

    # ---- monthly trend (feeds the dashboard line charts)
    t0 = last_row + 4
    ws[f"A{t0 - 1}"] = "Monthly trend: actuals (last 24 months) and forecast (next 12 months)"
    ws[f"A{t0 - 1}"].font = h2
    _header(ws, t0, ["Month", "Type", f"{top_line} actual", f"{top_line} forecast", f"{kpi} actual",
                     f"{kpi} forecast", f"{kpi} low (80%)", f"{kpi} high (80%)"])
    hist = sorted(f.actual[top_line])[-24:]
    fut = sorted(f.forecast[top_line])
    r = t0 + 1
    for p in hist:
        a_top, a_kpi = f.actual[top_line][p], f.actual[kpi][p]
        vals = [_label(p), "Actual", a_top, None, a_kpi, None, None, None]
        if p == hist[-1]:            # forecast lines start from the last actual, so they connect
            vals[3], vals[5], vals[6], vals[7] = a_top, a_kpi, a_kpi, a_kpi
        _trend_row(ws, r, vals)
        r += 1
    for p in fut:
        _trend_row(ws, r, [_label(p), "Forecast", None, f.forecast[top_line][p], None,
                           f.forecast[kpi][p], f.kpi_low[p], f.kpi_high[p]])
        r += 1
    trend_first, trend_last = t0 + 1, r - 1

    # ---- data behind the two bar charts (kept here so the dashboard stays clean)
    d0 = trend_last + 4
    ws[f"A{d0 - 1}"] = "Dashboard chart data (linked to P&L Summary - do not edit)"
    ws[f"A{d0 - 1}"].font = h2
    _header(ws, d0, ["Department", f"{kpi} this month"])
    kr = spec.OPERATING_PROFIT_ROW
    for i in range(n_dept):
        pc = col(2 + i)
        ws[f"A{d0 + 1 + i}"] = f"='P&L Summary'!{pc}{hr}"
        ws[f"B{d0 + 1 + i}"] = f"='P&L Summary'!{pc}{kr}"
        ws[f"A{d0 + 1 + i}"].font = ws[f"B{d0 + 1 + i}"].font = link
        ws[f"B{d0 + 1 + i}"].number_format = NUM
    c0 = d0 + n_dept + 3
    _header(ws, c0, ["Operating expense line", "This month"])
    bars = list(reversed(spec.DASHBOARD_BARS))          # bar charts draw bottom-up
    for i, label in enumerate(bars):
        ws[f"A{c0 + 1 + i}"] = label
        ws[f"B{c0 + 1 + i}"] = f"='P&L Summary'!{total_col}{spec.row_of(label)}"
        ws[f"A{c0 + 1 + i}"].font = normal
        ws[f"B{c0 + 1 + i}"].font = link
        ws[f"B{c0 + 1 + i}"].number_format = NUM

    ws.column_dimensions["A"].width = 34
    for c in "BCDEFGH":
        ws.column_dimensions[c].width = 21
    _print_setup(ws, fit_height=0)
    big = max((abs(v) for v in f.actual[top_line].values()), default=0)
    return {"trend_first": trend_first, "trend_last": trend_last,
            "dept_first": d0 + 1, "dept_last": d0 + n_dept,
            "cost_first": c0 + 1, "cost_last": c0 + len(bars), "unit": unit_for(big)}


def _trend_row(ws, r, vals):
    for i, v in enumerate(vals, start=1):
        cell = ws.cell(row=r, column=i, value=round(v, 2) if isinstance(v, float) else v)
        if i >= 3:
            cell.number_format = NUM
            cell.font = inputs
        else:
            cell.font = normal


# --------------------------------------------------------------------------- charts
def _cp(size, bold_=False, color=MUTED):
    return CharacterProperties(latin=DFont(typeface=FONT), sz=int(size * 100), b=bold_,
                               solidFill=color)


def _text(size, bold_=False, color=MUTED):
    cp = _cp(size, bold_, color)
    return RichText(p=[Paragraph(pPr=ParagraphProperties(defRPr=cp), endParaRPr=cp)])


def _style_chart(ch, title, y_fmt, width_cm, height_cm, legend=True):
    ch.title = title
    ch.title.overlay = False
    for para in ch.title.tx.rich.p:
        para.pPr = ParagraphProperties(defRPr=_cp(11, True, INK))
        for run in para.r or []:
            run.rPr = _cp(11, True, INK)
    ch.style = 2
    ch.roundedCorners = False
    ch.width, ch.height = width_cm, height_cm
    if legend:
        ch.legend.position = "b"
        ch.legend.overlay = False
        ch.legend.txPr = _text(9)
    else:
        ch.legend = None
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    ch.x_axis.txPr = _text(9)
    ch.y_axis.txPr = _text(9)
    ch.y_axis.number_format = y_fmt
    ch.y_axis.majorGridlines = ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill="E3E3E3")))
    ch.x_axis.majorTickMark = "none"
    ch.y_axis.majorTickMark = "none"
    return ch


def _line(series, colour, dash=False, width=25400):
    series.smooth = False
    series.marker.symbol = "none"
    series.graphicalProperties.line.solidFill = colour
    series.graphicalProperties.line.width = width
    if dash:
        series.graphicalProperties.line.dashStyle = "dash"


# --------------------------------------------------------------------------- Dashboard sheet
TILE_W, GAP_W = 13.0, 2.5            # column widths: 3 per tile + 1 gap column


def add_dashboard_sheet(wb, refs: dict, year: int, currency: str = ""):
    ws = wb.create_sheet("Dashboard")
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 90
    n_dept = len(spec.DEPARTMENTS)
    total_col, ytd_col = col(2 + n_dept), col(3 + n_dept)
    top_line, kpi = spec.DATA_LINES[0], spec.KPI_LABEL
    unit = refs["unit"]
    money, axis_fmt = scaled_fmt(unit, 1), scaled_fmt(unit, 0)
    unit_words = f"{currency} {unit[2]}".strip() if unit[0] else currency

    ws.column_dimensions["A"].width = 2
    for c in range(2, 18):
        ws.column_dimensions[col(c)].width = GAP_W if (c - 2) % 4 == 3 else TILE_W

    ws["B1"] = "Dashboard"
    ws["B1"].font = Font(name=FONT, size=16, bold=True, color=NAVY)
    ws.row_dimensions[1].height = 24
    ws["B2"] = "='P&L Summary'!A2"
    ws["B2"].font = Font(name=FONT, size=11, color=INK)
    ws["B3"] = (f"Amounts in {unit_words} ({unit[0] or 'units'}). Every figure is linked to P&L Summary or "
                "Forecast; the forecast is a statistical baseline (see Forecast sheet).")
    ws["B3"].font = note

    # ---- KPI tiles
    for i, label in enumerate(spec.DASHBOARD_TILES[:4]):
        c0 = 2 + i * 4
        cL, cV1, cV2 = col(c0), col(c0 + 1), col(c0 + 2)
        r = spec.row_of(label)
        is_ratio = spec.kind_of(label) == "ratio"
        ws.merge_cells(f"{cL}5:{cV2}5")
        head = ws[f"{cL}5"]
        head.value = label
        head.font, head.fill = Font(name=FONT, size=11, bold=True, color="FFFFFF"), hdr_fill
        head.alignment = Alignment(horizontal="center", vertical="center")
        lines = [("This month", f"='P&L Summary'!{total_col}{r}", 18),
                 ("Year to date", f"='P&L Summary'!{ytd_col}{r}", 11),
                 (f"FY{year} outlook", f"=Forecast!D{r}", 11),
                 ("vs prior year", f'=IF(Forecast!F{r}="","n/a",Forecast!F{r})', 11)]
        for j, (lab, formula, size) in enumerate(lines):
            rr = 6 + j
            ws.merge_cells(f"{cV1}{rr}:{cV2}{rr}")
            ws[f"{cL}{rr}"] = lab
            ws[f"{cL}{rr}"].font = Font(name=FONT, size=9, color=MUTED)
            ws[f"{cL}{rr}"].alignment = Alignment(vertical="center", indent=1)
            v = ws[f"{cV1}{rr}"]
            v.value = formula
            v.number_format = PTS if j == 3 else (PCT if is_ratio else money)
            v.font = Font(name=FONT, size=size, bold=(j == 0), color=NAVY if j == 0 else INK)
            v.alignment = Alignment(horizontal="right", vertical="center", indent=1)
            for c in (cL, cV1, cV2):
                ws[f"{c}{rr}"].fill = tile_fill
        for rr in range(6, 10):                       # thin frame around each tile body
            ws[f"{cL}{rr}"].border = Border(left=band, bottom=band if rr == 9 else None)
            ws[f"{cV2}{rr}"].border = Border(right=band, bottom=band if rr == 9 else None)
            if rr == 9:
                ws[f"{cV1}{rr}"].border = Border(bottom=band)
    ws.row_dimensions[5].height = 22
    ws.row_dimensions[6].height = 32
    for rr in (7, 8, 9):
        ws.row_dimensions[rr].height = 17

    # ---- charts: two per row, each spanning two tiles (B:H and J:P)
    width_cm = round((6 * TILE_W + GAP_W) * 0.2, 1)
    height_cm = 7.8
    fc = wb["Forecast"]
    t1, tN = refs["trend_first"], refs["trend_last"]
    cats = Reference(fc, min_col=1, min_row=t1, max_row=tN)

    ch1 = _style_chart(LineChart(), f"{top_line}: actual and forecast", axis_fmt, width_cm, height_cm)
    ch1.add_data(Reference(fc, min_col=3, max_col=4, min_row=t1 - 1, max_row=tN), titles_from_data=True)
    ch1.set_categories(cats)
    _line(ch1.series[0], NAVY)
    _line(ch1.series[1], BLUE, dash=True)
    ch1.display_blanks = "gap"
    ch1.x_axis.tickLblSkip = ch1.x_axis.tickMarkSkip = 3
    ws.add_chart(ch1, "B11")

    ch2 = _style_chart(LineChart(), f"{kpi}: actual, forecast and 80% range", axis_fmt, width_cm, height_cm)
    ch2.add_data(Reference(fc, min_col=5, max_col=8, min_row=t1 - 1, max_row=tN), titles_from_data=True)
    ch2.set_categories(cats)
    _line(ch2.series[0], NAVY)
    _line(ch2.series[1], BLUE, dash=True)
    _line(ch2.series[2], GREY, dash=True, width=12700)
    _line(ch2.series[3], GREY, dash=True, width=12700)
    ch2.display_blanks = "gap"
    ch2.x_axis.tickLblSkip = ch2.x_axis.tickMarkSkip = 3
    ws.add_chart(ch2, "J11")

    ch3 = _style_chart(BarChart(), f"{kpi} by department, this month", axis_fmt, width_cm, height_cm,
                       legend=False)
    ch3.type = "col"
    ch3.gapWidth = 80
    ch3.add_data(Reference(fc, min_col=2, min_row=refs["dept_first"], max_row=refs["dept_last"]))
    ch3.set_categories(Reference(fc, min_col=1, min_row=refs["dept_first"], max_row=refs["dept_last"]))
    ch3.series[0].graphicalProperties.solidFill = NAVY
    ch3.series[0].invertIfNegative = False
    ch3.x_axis.tickLblPos = "low"                 # labels under the chart, clear of negative bars
    ws.add_chart(ch3, "B28")

    ch4 = _style_chart(BarChart(), "Operating expenses by line, this month", axis_fmt, width_cm, height_cm,
                       legend=False)
    ch4.type = "bar"
    ch4.gapWidth = 60
    ch4.add_data(Reference(fc, min_col=2, min_row=refs["cost_first"], max_row=refs["cost_last"]))
    ch4.set_categories(Reference(fc, min_col=1, min_row=refs["cost_first"], max_row=refs["cost_last"]))
    ch4.series[0].graphicalProperties.solidFill = BLUE
    ws.add_chart(ch4, "J28")

    _print_setup(ws, fit_height=1, area="A1:Q44")
    return ws


def finish_order(wb):
    """Cover, Dashboard, P&L Summary, Forecast, Checks, Data - and open on the Dashboard at A1."""
    order = ["Cover", "Dashboard", "P&L Summary", "Forecast", "Checks", "Data"]
    wb._sheets = [wb[n] for n in order if n in wb.sheetnames] + \
                 [s for s in wb.worksheets if s.title not in order]
    for ws in wb.worksheets:
        ws.sheet_view.tabSelected = False
        for sel in ws.sheet_view.selection:
            sel.activeCell, sel.sqref = "A1", "A1"
    if "Dashboard" in wb.sheetnames:
        wb.active = wb.sheetnames.index("Dashboard")
        wb["Dashboard"].sheet_view.tabSelected = True
