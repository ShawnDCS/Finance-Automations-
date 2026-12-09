"""Stress test: run the pipeline across many periods and companies, then write a results workbook.

  python tools/stress_test.py                                   # group scenario, every year-end 2007-2026
  python tools/stress_test.py --months 2020                     # ...plus every month of 2020 (COVID year)
  python tools/stress_test.py --settings config/pharma/settings.json --first 2024

Each period runs `run_report --company ALL` (only affiliates live in that period), with every check,
the formula self-check, forecast and dashboard - exactly what a user gets. Output:
  output/<scenario>/Stress_Test_Results.xlsx
"""
import argparse
import contextlib
import io
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import pandas as pd  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.chart import LineChart, Reference  # noqa: E402
from openpyxl.chart.axis import ChartLines  # noqa: E402
from openpyxl.chart.shapes import GraphicalProperties  # noqa: E402
from openpyxl.drawing.line import LineProperties  # noqa: E402
from openpyxl.drawing.text import ParagraphProperties  # noqa: E402
from openpyxl.formatting.rule import CellIsRule  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.utils import get_column_letter as col  # noqa: E402

import run_report  # noqa: E402
from src import report_spec as spec  # noqa: E402
from src.dashboard import _cp, _text  # noqa: E402

FONT, NAVY = "Arial", "1F3864"
T = Font(name=FONT, size=16, bold=True, color=NAVY)
H2 = Font(name=FONT, size=12, bold=True, color=NAVY)
B = Font(name=FONT, size=10, bold=True, color="262626")
N = Font(name=FONT, size=10, color="262626")
NOTE = Font(name=FONT, size=9, italic=True, color="808080")
HF = Font(name=FONT, size=10, bold=True, color="FFFFFF")
HFILL = PatternFill("solid", fgColor=NAVY)
ZEBRA = PatternFill("solid", fgColor="F5F7FA")
LINE = Border(bottom=Side(style="thin", color="D9D9D9"))
NUM, PCT1, SEC = '#,##0;(#,##0);"-"', '0.0"%"', '0.0" s"'


def periods_for(first, last, last_month, months_years):
    ps = [f"{y}-12" for y in range(first, last)] + [f"{last}-{last_month:02d}"]
    for y in months_years:
        ps += [f"{y}-{m:02d}" for m in range(1, 13) if f"{y}-{m:02d}" not in ps]
    return sorted(set(ps))


def run_all(settings_path, periods):
    rows, t_all = [], time.perf_counter()
    for i, p in enumerate(periods, start=1):
        t0 = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            code = run_report.main(["--settings", str(settings_path), "--period", p, "--company", "ALL"])
        res = run_report.LAST_RUN
        for r in res["results"]:
            fc = r.get("forecast", {})
            rows.append({
                "Period": p, "Company": r["company"], "Currency": r["currency"], "Status": r["status"],
                "SAP line items (YTD)": r["lines"],
                spec.DATA_LINES[0] + " (month)": r["top_line"],
                "Operating profit (month)": r["kpi_month"],
                "Operating profit (YTD)": r["kpi_ytd"],
                "Net profit (YTD)": r["ytd_vals"].get("Net profit"),
                "History (months)": fc.get("months"),
                "Forecast method": fc.get("method", "").split(",")[0],
                "Backtest error sales %": fc.get("bt_top"),
                "Backtest error op. profit %": fc.get("bt_kpi"),
                "Seconds": r["seconds"],
                "Not passed": "; ".join(f"{k} ({v})" for k, v in r["checks"].items() if v != "PASS"),
            })
        for cc in res["crashed"]:
            rows.append({"Period": p, "Company": cc, "Status": "CRASH", "Not passed": "pipeline error - see log"})
        done = len(res["results"])
        print(f"[{i:>2}/{len(periods)}] {p}: {done} reports, exit {code}, "
              f"{time.perf_counter() - t0:5.1f}s  (total {time.perf_counter() - t_all:6.0f}s)", flush=True)
    return pd.DataFrame(rows), time.perf_counter() - t_all


# --------------------------------------------------------------------------- workbook
def _table(ws, r0, c0, df, formats=None, widths=None, zebra=True):
    formats = formats or {}
    for j, h in enumerate(df.columns):
        c = ws.cell(row=r0, column=c0 + j, value=h)
        c.font, c.fill = HF, HFILL
        c.alignment = Alignment(horizontal="left" if j == 0 else "center", vertical="center", wrap_text=True)
    ws.row_dimensions[r0].height = 32
    for i, rec in enumerate(df.itertuples(index=False), start=1):
        for j, v in enumerate(rec):
            if isinstance(v, float) and pd.isna(v):
                v = None
            c = ws.cell(row=r0 + i, column=c0 + j, value=v)
            c.font, c.border = N, LINE
            name = df.columns[j]
            if name in formats:
                c.number_format = formats[name]
            if zebra and i % 2 == 0:
                c.fill = ZEBRA
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                c.alignment = Alignment(horizontal="right")
    for j, w in enumerate(widths or []):
        ws.column_dimensions[col(c0 + j)].width = w
    return r0 + len(df)


def _status_colours(ws, rng):
    for status, fill, font in (("PASS", "C6EFCE", "006100"), ("WARN", "FFEB9C", "9C5700"),
                               ("FAIL", "FFC7CE", "9C0006"), ("CRASH", "FFC7CE", "9C0006")):
        ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=[f'"{status}"'],
                                                      fill=PatternFill("solid", fgColor=fill),
                                                      font=Font(name=FONT, bold=True, color=font)))


def write_workbook(df, seconds, settings, periods, out_path, events):
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2
    group = settings.get("group_name", settings["report_name"])
    ws["B1"], ws["B1"].font = f"Stress test - {group}", T
    ws["B2"] = (f"{len(periods)} report periods from {periods[0]} to {periods[-1]}, every live affiliate, full pipeline "
                f"(10 checks, formula self-check, forecast, dashboard). Run {datetime.now():%Y-%m-%d %H:%M}.")
    ws["B2"].font = NOTE
    ws.row_dimensions[1].height = 24

    n = len(df)
    st = df["Status"].value_counts()
    metrics = pd.DataFrame([
        ("Reports produced", n),
        ("Passed", int(st.get("PASS", 0))),
        ("Passed with warnings", int(st.get("WARN", 0))),
        ("Failed (blocked by checks)", int(st.get("FAIL", 0))),
        ("Crashed", int(st.get("CRASH", 0))),
        ("Affiliates covered", df["Company"].nunique()),
        ("SAP line items read (year-to-date per report)", int(df["SAP line items (YTD)"].fillna(0).sum())),
        ("Total run time (minutes)", round(seconds / 60, 1)),
        ("Average seconds per report", round(df["Seconds"].mean(), 1)),
        ("Slowest report (seconds)", round(df["Seconds"].max(), 1)),
    ], columns=["Result", "Value"])
    ws["B4"], ws["B4"].font = "Results", H2
    end = _table(ws, 5, 2, metrics, {"Value": '#,##0.##'}, [46, 16], zebra=False)
    for r in range(6, end + 1):
        ws.cell(row=r, column=3).number_format = '#,##0.0' if "time" in str(ws.cell(row=r, column=2).value).lower() \
            or "seconds" in str(ws.cell(row=r, column=2).value).lower() else '#,##0'

    # checks breakdown
    checks = {}
    for text in df["Not passed"].fillna(""):
        for part in filter(None, text.split("; ")):
            name, status = part.rsplit(" (", 1)
            checks.setdefault(name, {"WARN": 0, "FAIL": 0})[status.rstrip(")")] = \
                checks.setdefault(name, {"WARN": 0, "FAIL": 0}).get(status.rstrip(")"), 0) + 1
    ws["E4"], ws["E4"].font = "Checks that did not pass", H2
    if checks:
        cdf = pd.DataFrame([(k, v.get("WARN", 0), v.get("FAIL", 0)) for k, v in checks.items()],
                           columns=["Check", "Warnings", "Failures"])
    else:
        cdf = pd.DataFrame([("None - every check passed in every report", 0, 0)],
                           columns=["Check", "Warnings", "Failures"])
    _table(ws, 5, 5, cdf, {}, [46, 12, 12], zebra=False)
    ws.column_dimensions["D"].width = 3
    ws.column_dimensions["B"].width = 46
    ws["E" + str(7 + len(cdf))] = ("Warnings are expected in an affiliate's first two years: under 24 months of history, "
                                   "the forecast cannot model seasonality yet.")
    ws["E" + str(7 + len(cdf))].font = NOTE

    ws.sheet_view.zoomScale = 90

    # ---- forecast accuracy by year (year-end reports only)
    wf = wb.create_sheet("Forecast accuracy")
    wf.sheet_view.showGridLines = False
    wf.column_dimensions["A"].width = 2
    wf["B1"], wf["B1"].font = "Forecast accuracy by year", T
    wf["B2"] = ("Year-end reports, average across affiliates. Backtest error = how far the forecast was off when the "
                "last 3 actual months were hidden and predicted (lower is better).")
    wf["B2"].font = NOTE
    ye = df[df["Period"].str.endswith("-12") | (df["Period"] == periods[-1])].copy()
    ye["Year"] = ye["Period"].str[:4].astype(int)
    acc = (ye.groupby("Year").agg(**{"Affiliates": ("Company", "count"),
                                     "Avg history (months)": ("History (months)", "mean"),
                                     "Backtest error sales %": ("Backtest error sales %", "mean"),
                                     "Backtest error op. profit %": ("Backtest error op. profit %", "mean")})
           .reset_index())
    acc["What happened that year"] = acc["Year"].map(
        lambda y: "; ".join(e for w, e in events if str(y) in w) or "")
    end2 = _table(wf, 4, 2, acc, {"Avg history (months)": "0", "Backtest error sales %": PCT1,
                                  "Backtest error op. profit %": PCT1}, [8, 11, 13, 14, 15, 95])
    for r in range(5, end2 + 1):
        wf.cell(row=r, column=7).alignment = Alignment(wrap_text=True, vertical="top")
        wf.cell(row=r, column=2).alignment = Alignment(horizontal="left")
    wf[f"B{end2 + 1}"] = ("Shocks the model cannot know about (crisis, patent cliff, COVID) push the error up - "
                          "that is expected, and why the forecast is labelled a baseline next to finance's own view.")
    wf[f"B{end2 + 1}"].font = NOTE
    ch = LineChart()
    ch.title = "Backtest error by year (%)"
    ch.title.overlay = False
    for para in ch.title.tx.rich.p:
        para.pPr = ParagraphProperties(defRPr=_cp(11, True, "262626"))
        for run in para.r or []:
            run.rPr = _cp(11, True, "262626")
    ch.add_data(Reference(wf, min_col=5, max_col=6, min_row=4, max_row=end2), titles_from_data=True)
    ch.set_categories(Reference(wf, min_col=2, min_row=5, max_row=end2))
    ch.width, ch.height = 26, 9
    ch.roundedCorners = False
    ch.legend.position, ch.legend.overlay = "b", False
    ch.x_axis.delete = ch.y_axis.delete = False
    ch.x_axis.txPr, ch.y_axis.txPr, ch.legend.txPr = _text(9), _text(9), _text(9)
    ch.y_axis.number_format = '0"%"'
    ch.y_axis.majorGridlines = ChartLines(spPr=GraphicalProperties(ln=LineProperties(solidFill="E3E3E3")))
    for srs, colour in zip(ch.series, ("5B9BD5", "1F3864")):
        srs.smooth = False
        srs.marker.symbol = "circle"
        srs.marker.size = 5
        srs.graphicalProperties.line.solidFill = colour
        srs.marker.graphicalProperties.solidFill = colour
        srs.marker.graphicalProperties.line.solidFill = colour
    wf.add_chart(ch, f"B{end2 + 3}")

    # ---- all runs
    wr = wb.create_sheet("All runs")
    wr.sheet_view.showGridLines = False
    wr["A1"], wr["A1"].font = "Every report produced", T
    wr["A2"], wr["A2"].font = "Amounts in each affiliate's local currency. Filter with the arrows in the header row.", NOTE
    fmts = {c: NUM for c in df.columns if df[c].dtype.kind in "fi"}
    fmts.update({"Backtest error sales %": PCT1, "Backtest error op. profit %": PCT1, "Seconds": SEC,
                 "History (months)": "0"})
    last = _table(wr, 4, 1, df, fmts, [10, 10, 9, 9, 13, 20, 20, 20, 20, 10, 22, 12, 12, 9, 70])
    wr.auto_filter.ref = f"A4:{col(len(df.columns))}{last}"
    wr.freeze_panes = "C5"
    _status_colours(wr, f"D5:D{last}")
    for r in range(5, last + 1):
        wr.cell(row=r, column=15).alignment = Alignment(wrap_text=True, vertical="top")
        wr.cell(row=r, column=4).alignment = Alignment(horizontal="center")

    # ---- year-end trend by company
    wt = wb.create_sheet("Year-end trend")
    wt.sheet_view.showGridLines = False
    wt["A1"], wt["A1"].font = "Full-year results by affiliate (local currency)", T
    wt["A2"] = "Year-end reports (latest year: year to date). Blank = affiliate not yet live."
    wt["A2"].font = NOTE
    for k, (metric, title) in enumerate((("Operating profit (YTD)", "Operating profit"),
                                         ("Net profit (YTD)", "Net profit"))):
        piv = ye.pivot_table(index="Year", columns="Company", values=metric, aggfunc="sum")
        piv = piv[[c for c in settings.get("companies", {}) if c in piv.columns]].reset_index()
        cur = {c: settings["companies"][c]["currency"] for c in piv.columns if c != "Year"}
        piv.columns = ["Year"] + [f"{c} ({cur[c]})" for c in piv.columns[1:]]
        r0 = 4 + k * (len(piv) + 5)
        wt[f"A{r0 - 1}"], wt[f"A{r0 - 1}"].font = title, H2
        _table(wt, r0, 1, piv, {c: NUM for c in piv.columns[1:]}, [8] + [19] * (len(piv.columns) - 1))
        for r in range(r0 + 1, r0 + 1 + len(piv)):
            wt.cell(row=r, column=1).alignment = Alignment(horizontal="left")
    wt.freeze_panes = "B4"

    # ---- events
    we = wb.create_sheet("Business events")
    we.sheet_view.showGridLines = False
    we["A1"], we["A1"].font = "The story inside the mock data", T
    we["A2"], we["A2"].font = "Fictional events used to test how the checks and forecast behave around shocks.", NOTE
    _table(we, 4, 1, pd.DataFrame(events, columns=["When", "Event"]), {}, [24, 100])

    for sheet in wb.worksheets:
        sheet.page_setup.orientation = "landscape"
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        for sel in sheet.sheet_view.selection:
            sel.activeCell, sel.sqref = "A1", "A1"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--settings", default="config/group/settings.json")
    ap.add_argument("--first", type=int, default=2007)
    ap.add_argument("--last", type=int, default=2026)
    ap.add_argument("--last-month", type=int, default=11)
    ap.add_argument("--months", type=int, nargs="*", default=[], help="years to run every month of")
    a = ap.parse_args()
    settings_path = (ROOT / a.settings).resolve()
    settings = json.loads(settings_path.read_text())
    spec.use(settings.get("report_spec", "basic"))
    periods = periods_for(a.first, a.last, a.last_month, a.months)
    print(f"Stress test: {len(periods)} periods, {settings_path.relative_to(ROOT)}", flush=True)
    df, seconds = run_all(settings_path, periods)
    events = []
    ev_file = ROOT / settings["source"]["folder"] / "EVENTS.csv"
    if ev_file.exists():
        events = [tuple(x) for x in pd.read_csv(ev_file).itertuples(index=False)]
    out = ROOT / settings["output_dir"] / "Stress_Test_Results.xlsx"
    write_workbook(df, seconds, settings, periods, out, events)
    st = df["Status"].value_counts().to_dict()
    print(f"\nDone: {len(df)} reports in {seconds / 60:.1f} min - {st}\nResults: {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
