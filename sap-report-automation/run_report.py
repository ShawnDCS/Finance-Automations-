"""Run the SAP -> Excel report pipeline.

  python run_report.py                       # previous month
  python run_report.py --period 2026-11
  python run_report.py --period 2026-11 --open      # open the file when done

Exit code 0 = delivered, 1 = a check failed (report saved to output/failed/), 2 = crashed / bad input.
"""
import argparse
import json
import logging
import re
import sys
import time
import traceback

import pandas as pd
from datetime import date, datetime
from pathlib import Path

from src import report_spec as spec
from src.credentials import has_secret, required_secrets
from src.dashboard import add_dashboard_sheet, add_forecast_sheet, finish_order
from src.deliver import deliver, log_run
from src.forecast import build_forecast
from src.validate import Check
from src.recalc_check import recalc_check
from src.sap_source import get_source
from src.transform import (build_data_rows, clean_balances, clean_line_items,
                           expected_operating_profit, load_mapping, map_pl)
from src.validate import check_template, overall_status, run_data_checks
from src.write_excel import update_after_recalc, write_report

def find_root() -> Path:
    """Project folder = the one holding config/. When packaged (.exe / .app) the bundle sits
    inside or next to that folder, so finance can update templates and mappings without a rebuild."""
    start = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve()
    for folder in [start.parent, *start.parents]:
        if (folder / "config").is_dir():
            return folder
    return start.parent


ROOT = find_root()          # the desktop app may point this at another project folder
LAST_RUN = {"results": [], "crashed": []}
LAST_FORECAST = {}          # company -> forecast metrics of the latest run (for stress tests / app)
__version__ = "0.6.1"
ICON = {"PASS": "OK  ", "WARN": "WARN", "FAIL": "FAIL"}


def rel(path: Path):
    """Path shown relative to the project when inside it, absolute otherwise."""
    try:
        return path.relative_to(ROOT)
    except ValueError:
        return path


def setup_logging(settings, stamp):
    """(Re)attach this run's file + console handlers. Safe to call once per run in one process
    (the desktop app runs many reports without restarting); other handlers are left alone."""
    log_dir = ROOT / settings["log_dir"]
    log_dir.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger("pipeline")
    log.setLevel(logging.INFO)
    log.propagate = False
    for h in [h for h in log.handlers if getattr(h, "_run_handler", False)]:
        log.removeHandler(h)
        h.close()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    handlers = [logging.FileHandler(log_dir / f"run_{stamp}.log")]
    if sys.stdout is not None:            # a windowed app has no console
        handlers.append(logging.StreamHandler(sys.stdout))
    for h in handlers:
        h.setFormatter(fmt)
        h._run_handler = True
        log.addHandler(h)
    return log


def companies_from(settings: dict) -> dict:
    """{'MY01': {'name':…, 'currency':…}, …}; falls back to the single-company keys."""
    comps = settings.get("companies")
    if comps:
        return comps
    return {settings["company_code"]: {"name": settings.get("entity_name", ""),
                                       "currency": settings["currency"]}}


def run_company(cc, comp, year, month, period, settings, source, stamp, log):
    """Run the full pipeline for one company code. Returns a summary dict."""
    t_start = time.perf_counter()
    LAST_FORECAST.pop(cc, None)
    currency = comp["currency"]
    log.info("--- %s %s (%s) ---", cc, comp.get("name", ""), currency)

    # 1. EXTRACT
    raw_items = source.get_line_items(cc, year, month)
    raw_bal = source.get_balances(cc, year, month)
    snap = ROOT / settings["raw_dir"] / period / stamp / cc   # audit trail of exactly what SAP gave us
    snap.mkdir(parents=True, exist_ok=True)
    raw_items.to_csv(snap / "line_items.csv", index=False)
    raw_bal.to_csv(snap / "balances.csv", index=False)
    log.info("Extracted %d line items, %d balance rows -> %s",
             len(raw_items), len(raw_bal), rel(snap))

    # 2. TRANSFORM
    items, bal = clean_line_items(raw_items), clean_balances(raw_bal)
    gl_map, cc_map = load_mapping(ROOT / settings["mapping"])
    mapped = map_pl(items, gl_map, cc_map, settings["pl_gl_range"])
    data_rows = build_data_rows(mapped)
    exp_op = expected_operating_profit(data_rows, year * 100 + month, year)
    month_vals = spec.evaluate(data_rows[data_rows["Period"] == year * 100 + month]
                               .groupby("Report line")["Amount"].sum().to_dict())
    log.info("Mapped %d P&L lines into %d Data rows; expected %s month %.2f, YTD %.2f",
             len(mapped), len(data_rows), spec.KPI_LABEL, *exp_op)

    # 3. VALIDATE (data + template)
    template = ROOT / settings["template"]
    checks = [check_template(template)]
    checks += run_data_checks(items, bal, mapped, data_rows, month, settings, currency)

    # 4. LOAD into template
    out_name = f"{cc}_{settings['report_name']}_{period}.xlsx"
    tmp_out = ROOT / settings["output_dir"] / "_work" / out_name
    cover = {"company_code": cc, "period": year * 100 + month, "fiscal_year": year,
             "currency": currency, "entity_name": comp.get("name", ""),
             "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
             "source": source.describe(), "validation_status": "PENDING"}
    wb = write_report(template, tmp_out, data_rows, cover, checks, exp_op)

    # 4a. Forecast + dashboard (never blocks the report: problems show as WARN)
    fc_cfg = settings.get("forecast", {})
    if fc_cfg.get("enabled", True):
        checks.append(add_forecast_and_dashboard(wb, cc, year, month, data_rows, settings,
                                                 source, gl_map, cc_map, fc_cfg, log, currency))
    finish_order(wb)
    wb.save(tmp_out)

    # 4b. Formula self-check on the finished file
    checks.append(recalc_check(tmp_out, settings["tolerance"]))
    status = overall_status(checks)
    update_after_recalc(wb, tmp_out, checks, status)

    # 5. DELIVER + LOG
    dest = deliver(tmp_out, status, settings, ROOT)
    for c in checks:
        log.info("  [%s] %-45s %s", ICON[c.status], c.name, c.detail)
    log.info("RESULT %s: %s -> %s", cc, status, rel(dest))
    log_run(ROOT, settings, {"period": period, "company": cc, "status": status,
                             "output": str(rel(dest)),
                             "line_items": len(raw_items),
                             "kpi_month": exp_op[0], "kpi_ytd": exp_op[1],
                             "failed_checks": [c.name for c in checks if c.status == "FAIL"]})
    first_line = spec.DATA_LINES[0]
    ytd_vals = spec.evaluate(data_rows[data_rows["Period"] <= year * 100 + month]
                             .groupby("Report line")["Amount"].sum().to_dict())
    return {"company": cc, "currency": currency, "lines": len(raw_items),
            "top_line": month_vals.get(first_line, 0.0),
            "kpi_month": exp_op[0], "kpi_ytd": exp_op[1], "status": status,
            "month_vals": month_vals, "ytd_vals": ytd_vals,
            "checks": {c.name: c.status for c in checks},
            "forecast": LAST_FORECAST.get(cc, {}),
            "seconds": round(time.perf_counter() - t_start, 2),
            "file": rel(dest), "path": dest}


def add_forecast_and_dashboard(wb, cc, year, month, data_rows, settings, source,
                               gl_map, cc_map, fc_cfg, log, currency="") -> Check:
    """Loads prior years from SAP for history, builds the forecast, adds both sheets."""
    name = "Forecast baseline and dashboard"
    try:
        frames, loaded = [data_rows], []
        for y in range(year - int(fc_cfg.get("history_years", 2)), year):
            try:
                hist = clean_line_items(source.get_line_items(cc, y, 12))
            except FileNotFoundError:
                continue
            if len(hist):
                frames.append(build_data_rows(map_pl(hist, gl_map, cc_map, settings["pl_gl_range"])))
                loaded.append(str(y))
        f = build_forecast(pd.concat(frames, ignore_index=True), year * 100 + month)
        LAST_FORECAST[cc] = {"months": f.history_months, "method": f.method,
                             "bt_top": f.backtest_mape.get(spec.DATA_LINES[0]),
                             "bt_kpi": f.backtest_mape.get(spec.KPI_LABEL)}
        refs = add_forecast_sheet(wb, f, year)
        add_dashboard_sheet(wb, refs, year, currency)
        bt = ", ".join(f"{k} {v:.1f}%" for k, v in f.backtest_mape.items() if v is not None)
        detail = (f"{f.history_months} months of history (prior years: {', '.join(loaded) or 'none'}); "
                  f"{f.method}; backtest error {bt or 'n/a'}")
        log.info("Forecast: %s", detail)
        return Check(name, "PASS" if f.history_months >= 24 else "WARN",
                     detail if f.history_months >= 24 else
                     detail + " - under 24 months, so seasonality is not modelled yet")
    except Exception as e:  # noqa: BLE001 - the report itself is still valid
        log.warning("Forecast/dashboard skipped: %s", e)
        return Check(name, "WARN", f"Skipped: {e}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", help="YYYY-MM, e.g. 2026-11 (default: previous month)")
    ap.add_argument("--settings", default="config/settings.json")
    ap.add_argument("--company", help="Company code, or ALL (default: settings company_code)")
    ap.add_argument("--source-folder", help="Folder holding the SAP exports (overrides settings)")
    ap.add_argument("--output-dir", help="Where reports are saved (overrides settings)")
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--version", action="version", version=f"sap-report-automation {__version__}")
    a = ap.parse_args(argv)

    if not a.period:
        t = date.today()
        a.period = f"{t.year - 1}-12" if t.month == 1 else f"{t.year}-{t.month - 1:02d}"
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", a.period.strip()):
        print(f"Invalid period '{a.period}'. Use YYYY-MM, for example 2026-11.")
        return 2
    a.period = a.period.strip()
    year, month = (int(x) for x in a.period.split("-"))
    settings_path = ROOT / a.settings
    if not settings_path.exists():
        print(f"Settings file not found: {settings_path}")
        return 2
    settings = json.loads(settings_path.read_text())
    spec.use(settings.get("report_spec", "basic"), extra_dirs=[ROOT / "src" / "specs"])
    if a.source_folder:
        settings["source"]["folder"] = a.source_folder      # absolute paths win over ROOT
    if a.output_dir:
        settings["output_dir"] = a.output_dir
    if a.open:
        settings.setdefault("delivery", {})["open_after_run"] = True

    comps = companies_from(settings)
    wanted = (a.company or settings.get("company_code") or next(iter(comps))).upper()
    if wanted == "ALL":                       # only companies already live in that period
        targets = [cc for cc, c in comps.items() if c.get("go_live", "0000-00") <= a.period]
    else:
        targets = [w.strip() for w in wanted.split(",") if w.strip()]
        unknown = [t for t in targets if t not in comps]
        if unknown:
            print(f"Unknown company {unknown}. Known: {', '.join(comps)} or ALL")
            return 2

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log = setup_logging(settings, stamp)
    log.info("=== %s [%s spec], period %s, companies %s (v%s) ===", settings["report_name"],
             spec.NAME, a.period, ",".join(targets), __version__)

    # 0. PRE-FLIGHT: credentials present? (fail fast with a clear message)
    missing = [s for s in required_secrets(settings) if not has_secret(s)]
    if missing:
        log.error("Missing credentials %s. Run: python -m src.credentials set %s",
                  missing, missing[0])
        log_run(ROOT, settings, {"period": a.period, "status": "CRASH",
                                 "error": f"missing credentials {missing}"})
        return 2

    source = get_source(ROOT, settings)
    log.info("Extract from: %s", source.describe())
    results, crashed = [], []
    for cc in targets:
        try:
            results.append(run_company(cc, comps[cc], year, month, a.period, settings,
                                       source, stamp, log))
        except Exception as e:  # noqa: BLE001 - one company failing must not stop the others
            log.error("Pipeline crashed for %s: %s\n%s", cc, e, traceback.format_exc())
            log_run(ROOT, settings, {"period": a.period, "company": cc, "status": "CRASH",
                                     "error": str(e)})
            crashed.append(cc)

    LAST_RUN.update(results=results, crashed=crashed)   # read by the desktop app
    if len(targets) > 1:
        log.info("=== SUMMARY %s ===", a.period)
        log.info("  %-6s %-4s %9s %20s %20s %20s  %s", "Co.", "Cur", "Lines",
                 f"{spec.DATA_LINES[0]} (m)", f"{spec.KPI_LABEL} (m)", f"{spec.KPI_LABEL} YTD",
                 "Status")
        for r in results:
            log.info("  %-6s %-4s %9s %20s %20s %20s  %s", r["company"], r["currency"],
                     f"{r['lines']:,}", f"{r['top_line']:,.0f}", f"{r['kpi_month']:,.0f}",
                     f"{r['kpi_ytd']:,.0f}", r["status"])
        for cc in crashed:
            log.info("  %-6s CRASHED - see log above", cc)

    if crashed:
        return 2
    return 1 if any(r["status"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
