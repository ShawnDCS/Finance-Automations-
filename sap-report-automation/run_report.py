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
import traceback
from datetime import date, datetime
from pathlib import Path

from src import report_spec as spec
from src.credentials import has_secret, required_secrets
from src.deliver import deliver, log_run
from src.recalc_check import recalc_check
from src.sap_source import get_source
from src.transform import (build_data_rows, clean_balances, clean_line_items,
                           expected_operating_profit, load_mapping, map_pl)
from src.validate import check_template, overall_status, run_data_checks
from src.write_excel import update_after_recalc, write_report

# When packaged as an .exe (PyInstaller), config/templates/output live next to the .exe,
# not inside the bundle - so finance can update the template and mapping without a rebuild.
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
__version__ = "0.2.0"
ICON = {"PASS": "OK  ", "WARN": "WARN", "FAIL": "FAIL"}


def setup_logging(settings, stamp):
    log_dir = ROOT / settings["log_dir"]
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(log_dir / f"run_{stamp}.log"),
                                  logging.StreamHandler(sys.stdout)])
    return logging.getLogger("pipeline")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", help="YYYY-MM, e.g. 2026-11 (default: previous month)")
    ap.add_argument("--settings", default="config/settings.json")
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--version", action="version", version=f"sap-report-automation {__version__}")
    a = ap.parse_args()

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
    if a.open:
        settings.setdefault("delivery", {})["open_after_run"] = True
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log = setup_logging(settings, stamp)
    cc = settings["company_code"]
    log.info("=== %s %s, period %s (v%s) ===", settings["report_name"], cc, a.period, __version__)

    try:
        # 0. PRE-FLIGHT: credentials present? (fail fast with a clear message)
        missing = [s for s in required_secrets(settings) if not has_secret(s)]
        if missing:
            log.error("Missing credentials %s. Run: python -m src.credentials set %s",
                      missing, missing[0])
            log_run(ROOT, settings, {"period": a.period, "status": "CRASH",
                                     "error": f"missing credentials {missing}"})
            return 2

        # 1. EXTRACT
        source = get_source(ROOT, settings)
        log.info("Extract from: %s", source.describe())
        raw_items = source.get_line_items(cc, year, month)
        raw_bal = source.get_balances(cc, year, month)
        snap = ROOT / settings["raw_dir"] / a.period / stamp      # audit trail of exactly what SAP gave us
        snap.mkdir(parents=True, exist_ok=True)
        raw_items.to_csv(snap / "line_items.csv", index=False)
        raw_bal.to_csv(snap / "balances.csv", index=False)
        log.info("Extracted %d line items, %d balance rows -> %s",
                 len(raw_items), len(raw_bal), snap.relative_to(ROOT))

        # 2. TRANSFORM
        items, bal = clean_line_items(raw_items), clean_balances(raw_bal)
        gl_map, cc_map = load_mapping(ROOT / settings["mapping"])
        mapped = map_pl(items, gl_map, cc_map, settings["pl_gl_range"])
        data_rows = build_data_rows(mapped)
        exp_op = expected_operating_profit(data_rows, year * 100 + month, year)
        log.info("Mapped %d P&L lines into %d Data rows; expected OP month %.2f, YTD %.2f",
                 len(mapped), len(data_rows), *exp_op)

        # 3. VALIDATE (data + template)
        template = ROOT / settings["template"]
        checks = [check_template(template)]
        checks += run_data_checks(items, bal, mapped, data_rows, month, settings)

        # 4. LOAD into template
        out_name = f"{cc}_{settings['report_name']}_{a.period}.xlsx"
        tmp_out = ROOT / settings["output_dir"] / "_work" / out_name
        cover = {"company_code": cc, "period": year * 100 + month, "fiscal_year": year,
                 "currency": settings["currency"],
                 "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                 "template_version": spec.TEMPLATE_VERSION, "source": source.describe(),
                 "validation_status": "PENDING"}
        write_report(template, tmp_out, data_rows, cover, checks, exp_op)

        # 4b. Formula self-check on the finished file
        checks.append(recalc_check(tmp_out, settings["tolerance"]))
        status = overall_status(checks)
        update_after_recalc(tmp_out, checks, status)

        # 5. DELIVER + LOG
        dest = deliver(tmp_out, status, settings, ROOT)
        log.info("Checks:")
        for c in checks:
            log.info("  [%s] %-45s %s", ICON[c.status], c.name, c.detail)
        log.info("RESULT: %s -> %s", status, dest.relative_to(ROOT))
        log_run(ROOT, settings, {"period": a.period, "status": status,
                                 "output": str(dest.relative_to(ROOT)),
                                 "line_items": len(raw_items),
                                 "op_month": exp_op[0], "op_ytd": exp_op[1],
                                 "failed_checks": [c.name for c in checks if c.status == "FAIL"]})
        return 1 if status == "FAIL" else 0

    except Exception as e:  # noqa: BLE001
        log.error("Pipeline crashed: %s\n%s", e, traceback.format_exc())
        log_run(ROOT, settings, {"period": a.period, "status": "CRASH", "error": str(e)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
