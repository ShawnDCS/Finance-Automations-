"""VALIDATE layer - every check returns PASS / WARN / FAIL with a human-readable detail.
Any FAIL stops delivery: the report goes to output/failed/ for investigation instead."""
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from . import report_spec as spec


@dataclass
class Check:
    name: str
    status: str   # PASS | WARN | FAIL
    detail: str


def _fmt(x):
    return f"{x:,.2f}"


def check_template(template_path: Path) -> Check:
    """Is the template still the layout the code was built for?"""
    name = f"Template structure matches spec {spec.NAME} {spec.TEMPLATE_VERSION}"
    try:
        wb = load_workbook(template_path)
    except Exception as e:  # noqa: BLE001
        return Check(name, "FAIL", f"Cannot open template: {e}")
    problems = []
    missing = [s for s in spec.SHEETS if s not in wb.sheetnames]
    if missing:
        problems.append(f"missing sheets {missing}")
    else:
        ps = wb["P&L Summary"]
        hdr = [ps.cell(row=spec.SUMMARY_HEADER_ROW, column=i + 1).value
               for i in range(len(spec.SUMMARY_HEADERS))]
        if hdr != spec.SUMMARY_HEADERS:
            problems.append(f"P&L headers {hdr} != {spec.SUMMARY_HEADERS}")
        for r, label, _, _ in spec.REPORT_ROWS:
            if (ps[f"A{r}"].value or "") != label:
                problems.append(f"row {r} is '{ps[f'A{r}'].value}', expected '{label}'")
        stamped = wb["Cover"][spec.COVER_CELLS["template_version"]].value
        if stamped != f"{spec.NAME} {spec.TEMPLATE_VERSION}":
            problems.append(f"template is '{stamped}', settings expect '{spec.NAME} {spec.TEMPLATE_VERSION}'")
        dh = [wb["Data"].cell(row=1, column=i + 1).value for i in range(len(spec.DATA_HEADERS))]
        if dh != spec.DATA_HEADERS:
            problems.append(f"Data headers {dh} != {spec.DATA_HEADERS}")
    if problems:
        return Check(name, "FAIL", "; ".join(problems[:5]))
    return Check(name, "PASS", f"{len(spec.SHEETS)} sheets, headers and {len(spec.REPORT_ROWS)} rows as expected")


def run_data_checks(items, balances, mapped, data_rows, period, settings, currency) -> list:
    tol = settings["tolerance"]
    checks = []

    # 1. Data present for the report period
    n = int((items["MONAT"] == period).sum())
    checks.append(Check("Source data present for period", "PASS" if n else "FAIL",
                        f"{n:,} line items in period {period:02d}; {len(items):,} YTD"))

    # 2. Single currency
    cur = sorted(items["WAERS"].unique())
    ok = cur == [currency]
    checks.append(Check("Single expected currency", "PASS" if ok else "FAIL",
                        f"Found {cur}, expected {currency}"))

    # 3. Every document balances (catches half-extracted documents)
    by_doc = items.groupby("BELNR")["SIGNED"].sum().round(2)
    bad = by_doc[by_doc.abs() > tol]
    checks.append(Check("All documents balance (debit = credit)", "FAIL" if len(bad) else "PASS",
                        f"{len(bad)} unbalanced: {', '.join(bad.index[:5])}" if len(bad)
                        else f"{len(by_doc):,} documents balanced"))

    # 4. Line items reconcile to SAP G/L balances, per account per period
    li = items.groupby(["MONAT", "HKONT"])["SIGNED"].sum().round(2)
    bl = balances.groupby(["MONAT", "HKONT"])["BALANCE"].sum().round(2)
    diff = li.subtract(bl, fill_value=0).round(2)
    breaks = diff[diff.abs() > tol]
    if len(breaks):
        sample = "; ".join(f"P{m:02d} GL {g}: {_fmt(v)}" for (m, g), v in breaks.head(5).items())
        checks.append(Check("Line items reconcile to G/L balances", "FAIL",
                            f"{len(breaks)} breaks - {sample}"))
    else:
        checks.append(Check("Line items reconcile to G/L balances", "PASS",
                            f"{len(li)} account-periods tie to FAGLB03 balances"))

    # 5. Every P&L GL is mapped to exactly one report line
    unm = mapped[mapped["Report line"].isna()]
    multi = mapped[mapped["Report line"] == "__MULTIPLE__"]
    if len(unm) or len(multi):
        d = []
        if len(unm):
            d.append(f"unmapped GLs {sorted(unm['HKONT'].unique().tolist())} "
                     f"(value {_fmt(unm['SIGNED'].sum())})")
        if len(multi):
            d.append(f"GLs in overlapping ranges {sorted(multi['HKONT'].unique().tolist())}")
        checks.append(Check("All P&L accounts mapped", "FAIL", "; ".join(d)))
    else:
        checks.append(Check("All P&L accounts mapped", "PASS",
                            f"{mapped['HKONT'].nunique()} P&L accounts mapped"))

    # 6. Every cost centre on a P&L line has a department
    nodept = mapped[mapped["Department"].isna()]
    if len(nodept):
        ccs = sorted(set(nodept["KOSTL"].replace("", "<blank>")))
        checks.append(Check("All cost centres mapped to a department", "FAIL",
                            f"{ccs} (value {_fmt(nodept['SIGNED'].sum())})"))
    else:
        checks.append(Check("All cost centres mapped to a department", "PASS",
                            f"{mapped['KOSTL'].nunique()} cost centres mapped"))

    # 7. Departments match the template's columns
    extra = sorted(set(data_rows["Department"]) - set(spec.DEPARTMENTS))
    checks.append(Check("Departments match template columns", "FAIL" if extra else "PASS",
                        f"Not on template: {extra}" if extra else ", ".join(spec.DEPARTMENTS)))

    # 8. Nothing lost between SAP and the Data sheet
    src_total = round((mapped["SIGNED"] * mapped["Sign"].fillna(0)).sum(), 2)
    data_total = round(data_rows["Amount"].sum(), 2)
    ok = abs(src_total - data_total) <= tol and len(unm) == 0 and len(nodept) == 0
    checks.append(Check("Data sheet complete vs SAP P&L extract", "PASS" if ok else "FAIL",
                        f"Sum of Data sheet amounts {_fmt(data_total)} vs SAP P&L extract "
                        f"{_fmt(src_total)} (difference {_fmt(src_total - data_total)})"))
    return checks


def overall_status(checks) -> str:
    s = {c.status for c in checks}
    return "FAIL" if "FAIL" in s else ("WARN" if "WARN" in s else "PASS")
