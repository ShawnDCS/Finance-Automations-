"""Mock SAP: generates exports that look like what SAP gives you.

Files written to mock_sap/exports/:
  FAGLL03_<year>.csv          G/L line items (like transaction FAGLL03 / FBL3N, or table ACDOCA)
  FAGLB03_<year>.csv          G/L period balances (like transaction FAGLB03) - used as an
                              independent control total for reconciliation
  SKAT.csv                    G/L account texts (chart of accounts)
  CSKS.csv                    Cost-centre master

Column names use SAP technical field names:
  BUKRS company code | GJAHR fiscal year | MONAT period | BELNR document no. | BUZEI line no.
  BUDAT posting date | BLART doc type | HKONT G/L account | KOSTL cost centre
  SHKZG debit/credit (S = debit, H = credit) | DMBTR amount in local currency (always positive)
  WAERS currency | SGTXT line text

Every document balances (debits = credits), exactly like real SAP.

Usage:
  python mock_sap/generate_mock_data.py                    # clean data, Jan..Nov 2026
  python mock_sap/generate_mock_data.py --inject-errors    # adds problems the checks should catch
"""
import argparse
import random
from datetime import date
from pathlib import Path

import pandas as pd

OUT_DIR = Path(__file__).resolve().parent / "exports"

COMPANY = "MY01"
CURRENCY = "MYR"

GL_TEXT = {
    113100: "Bank - Maybank current account",
    140000: "Trade receivables",
    160000: "Accumulated depreciation",
    211000: "Trade payables",
    220000: "Accrued salaries",
    400000: "Sales revenue - domestic",
    410000: "Sales revenue - export",
    500000: "Cost of materials sold",
    510000: "Freight inwards",
    600000: "Salaries and wages",
    601000: "EPF contributions",
    602000: "SOCSO and EIS",
    610000: "Rent - premises",
    620000: "Electricity and water",
    621000: "Internet and telephone",
    630000: "Advertising",
    631000: "Events and promotions",
    640000: "Depreciation expense",
    650000: "Travel",
    651000: "Office supplies",
    652000: "Professional fees",
    # deliberately NOT in mapping.xlsx - only used by --inject-errors
    690000: "Bank charges",
}

COST_CENTRES = {
    "CC1100": "Sales - Central",
    "CC1200": "Sales - Southern",
    "CC2100": "Warehouse & Logistics",
    "CC3100": "HR & Admin",
    "CC3200": "Finance",
}

SEASONALITY = {1: 0.85, 2: 0.80, 3: 1.00, 4: 0.95, 5: 1.00, 6: 1.05,
               7: 1.00, 8: 1.05, 9: 1.00, 10: 1.10, 11: 1.20, 12: 1.30}


class DocWriter:
    def __init__(self, year):
        self.year = year
        self.rows = []
        self.doc_no = 100000000

    def post(self, month, day, doc_type, lines, text):
        """lines = [(gl, cost_centre_or_None, 'S'|'H', amount)] - must balance."""
        debit = round(sum(a for _, _, s, a in lines if s == "S"), 2)
        credit = round(sum(a for _, _, s, a in lines if s == "H"), 2)
        assert abs(debit - credit) < 0.005, f"unbalanced doc {text}: {debit} vs {credit}"
        self._write(month, day, doc_type, lines, text)

    def post_unbalanced(self, month, day, doc_type, lines, text):
        self._write(month, day, doc_type, lines, text)

    def _write(self, month, day, doc_type, lines, text):
        self.doc_no += 1
        for i, (gl, cc, side, amt) in enumerate(lines, start=1):
            self.rows.append({
                "BUKRS": COMPANY, "GJAHR": self.year, "MONAT": f"{month:02d}",
                "BELNR": str(self.doc_no), "BUZEI": f"{i:03d}",
                "BUDAT": date(self.year, month, day).strftime("%d.%m.%Y"),
                "BLART": doc_type, "HKONT": f"{gl:010d}", "KOSTL": cc or "",
                "SHKZG": side, "DMBTR": round(amt, 2), "WAERS": CURRENCY,
                "SGTXT": text,
            })


def r(base, spread=0.08):
    return round(base * random.uniform(1 - spread, 1 + spread), 2)


YEARLY_GROWTH = 1.07


def generate(year, last_month, inject_errors, growth=1.0):
    random.seed(42 + (year - 2026))          # 2026 keeps the original demo numbers
    w = DocWriter(year)
    for m in range(1, last_month + 1):
        s = SEASONALITY[m] * growth
        # --- Sales invoices (DR receivables / CR revenue) ---
        for cc, base in (("CC1100", 950_000), ("CC1200", 650_000)):
            for gl, share in ((400000, 0.75), (410000, 0.25)):
                amt = r(base * s * share)
                w.post(m, 15, "DR", [(140000, None, "S", amt), (gl, cc, "H", amt)],
                       f"Customer invoices {cc}")
                # --- cost of sales follows revenue (DR COGS / CR payables) ---
                cogs = round(amt * random.uniform(0.50, 0.56), 2)
                w.post(m, 16, "WE", [(500000, cc, "S", cogs), (211000, None, "H", cogs)],
                       "Goods issue / COGS")
        freight = r(28_000 * s)
        w.post(m, 18, "KR", [(510000, "CC2100", "S", freight), (211000, None, "H", freight)],
               "Inbound freight")

        # --- Payroll (one document, several cost centres) ---
        payroll = {"CC1100": 95_000, "CC1200": 70_000, "CC2100": 88_000,
                   "CC3100": 52_000, "CC3200": 61_000}
        lines, total = [], 0.0
        for cc, base in payroll.items():
            sal = r(base, 0.02)
            epf = round(sal * 0.13, 2)
            socso = round(sal * 0.0175, 2)
            lines += [(600000, cc, "S", sal), (601000, cc, "S", epf), (602000, cc, "S", socso)]
            total += sal + epf + socso
        lines.append((220000, None, "H", round(total, 2)))
        w.post(m, 28, "SA", lines, f"Payroll {year}-{m:02d}")

        # --- Rent, utilities, marketing, other (DR expense / CR bank) ---
        fixed = [
            (610000, "CC2100", 38_000, 0.0, "Warehouse rent"),
            (610000, "CC3100", 24_000, 0.0, "Office rent"),
            (620000, "CC2100", 9_500, 0.12, "TNB / water - warehouse"),
            (620000, "CC3100", 3_200, 0.12, "TNB / water - office"),
            (621000, "CC3100", 2_800, 0.05, "Unifi / Maxis"),
            (630000, "CC1100", 22_000 * s, 0.25, "Digital ads"),
            (631000, "CC1200", 9_000 * s, 0.40, "Roadshow / events"),
            (650000, "CC1100", 6_500, 0.30, "Sales travel"),
            (650000, "CC1200", 5_200, 0.30, "Sales travel"),
            (651000, "CC3100", 1_900, 0.20, "Office supplies"),
            (652000, "CC3200", 7_500, 0.35, "Audit / tax fees"),
        ]
        for gl, cc, base, spread, text in fixed:
            amt = r(base, spread) if spread else round(base, 2)
            w.post(m, 25, "KR", [(gl, cc, "S", amt), (113100, None, "H", amt)], text)

        # --- Depreciation (DR expense / CR accumulated depreciation) ---
        dep = [("CC2100", 18_500), ("CC3100", 4_200), ("CC3200", 1_800)]
        lines = [(640000, cc, "S", a) for cc, a in dep]
        lines.append((160000, None, "H", sum(a for _, a in dep)))
        w.post(m, 30 if m != 2 else 28, "AF", lines, "Monthly depreciation run")

    items = pd.DataFrame(w.rows)

    # Balances are computed from the CLEAN data, so injected errors show up as recon breaks
    signed = items["DMBTR"].where(items["SHKZG"] == "S", -items["DMBTR"])
    balances = (items.assign(BALANCE=signed)
                .groupby(["BUKRS", "GJAHR", "MONAT", "HKONT"], as_index=False)["BALANCE"].sum())
    balances["BALANCE"] = balances["BALANCE"].round(2)
    balances["WAERS"] = CURRENCY

    if inject_errors:
        m = last_month
        # 1) posting to a P&L account that is missing from mapping.xlsx
        w2 = DocWriter(year)
        w2.doc_no = w.doc_no + 1000
        w2.post(m, 27, "KR", [(690000, "CC3200", "S", 1_250.00), (113100, None, "H", 1_250.00)],
                "Bank charges (unmapped GL)")
        # 2) a cost centre that has no department in mapping.xlsx
        w2.post(m, 27, "KR", [(650000, "CC9900", "S", 3_400.00), (113100, None, "H", 3_400.00)],
                "Travel - new cost centre not in mapping")
        # 3) a half-extracted document (one line missing -> unbalanced, recon break)
        w2.post_unbalanced(m, 27, "KR", [(630000, "CC1100", "S", 5_000.00)],
                           "Ads - credit line missing from extract")
        items = pd.concat([items, pd.DataFrame(w2.rows)], ignore_index=True)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    items.to_csv(OUT_DIR / f"FAGLL03_{year}.csv", index=False)
    balances.to_csv(OUT_DIR / f"FAGLB03_{year}.csv", index=False)
    pd.DataFrame([{"SAKNR": f"{k:010d}", "TXT50": v} for k, v in GL_TEXT.items()]) \
        .to_csv(OUT_DIR / "SKAT.csv", index=False)
    pd.DataFrame([{"KOSTL": k, "KTEXT": v} for k, v in COST_CENTRES.items()]) \
        .to_csv(OUT_DIR / "CSKS.csv", index=False)
    print(f"Mock SAP exports written to {OUT_DIR}  "
          f"({len(items):,} line items, periods 01-{last_month:02d}/{year}"
          f"{', WITH injected errors' if inject_errors else ''})")


def generate_all(year, last_month, inject_errors, history_years=2):
    """Full prior years for forecasting history, then the current year to last_month."""
    for y in range(year - history_years, year):
        generate(y, 12, False, growth=YEARLY_GROWTH ** (y - year))
    generate(year, last_month, inject_errors)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--last-month", type=int, default=11)
    p.add_argument("--inject-errors", action="store_true")
    p.add_argument("--history-years", type=int, default=2, help="full prior years to generate")
    a = p.parse_args()
    generate_all(a.year, a.last_month, a.inject_errors, a.history_years)
