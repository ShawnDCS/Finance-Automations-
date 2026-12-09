"""Mock SAP at scale: 'Meridian Pharma APAC', 6 affiliates, 6 currencies, ~400k line items.

Writes the same file types as the small demo, to mock_sap/pharma_exports/:
  FAGLL03_<year>.csv   G/L line items for all company codes
  FAGLB03_<year>.csv   G/L period balances (control totals)
  SKAT.csv, CSKS.csv   account texts, cost-centre master

Every document balances. Amounts are in each company's local currency
(IDR and VND without decimals, like SAP).

Usage:
  python mock_sap/generate_pharma_data.py
  python mock_sap/generate_pharma_data.py --inject-errors   # problems in MY01 and TH01 only
"""
import argparse
import math
import random
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pharma_master as M  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "pharma_exports"
COLUMNS = ["BUKRS", "GJAHR", "MONAT", "BELNR", "BUZEI", "BUDAT", "BLART", "HKONT", "KOSTL",
           "SHKZG", "DMBTR", "WAERS", "SGTXT"]


class Ledger:
    """Collects line items as column lists (fast) and enforces balanced documents."""

    def __init__(self):
        self.cols = {c: [] for c in COLUMNS}
        self.doc_no = {}

    def post(self, co, year, month, day, doc_type, lines, text, balanced=True):
        """lines = [(gl, cost_centre_or_'', signed_amount)] with debit +, credit -."""
        if balanced:
            assert abs(sum(a for *_, a in lines)) < 0.005, f"unbalanced: {co} {text}"
        self.doc_no[co] = self.doc_no.get(co, 1_400_000_000) + 1
        budat = date(year, month, day).strftime("%d.%m.%Y")
        cur = M.COMPANIES[co][1]
        c = self.cols
        for i, (gl, cc, amt) in enumerate(lines, start=1):
            c["BUKRS"].append(co); c["GJAHR"].append(year); c["MONAT"].append(f"{month:02d}")
            c["BELNR"].append(str(self.doc_no[co])); c["BUZEI"].append(f"{i:03d}")
            c["BUDAT"].append(budat); c["BLART"].append(doc_type); c["HKONT"].append(f"{gl:010d}")
            c["KOSTL"].append(cc); c["SHKZG"].append("S" if amt >= 0 else "H")
            c["DMBTR"].append(abs(amt)); c["WAERS"].append(cur); c["SGTXT"].append(text)

    def frame(self):
        return pd.DataFrame(self.cols)


def last_day(year, month):
    return 28 if month == 2 else 30


YEARLY_GROWTH = 1.06


def generate(year, last_month, inject_errors, growth=1.0):
    t0 = time.time()
    random.seed(year)                        # 2026 keeps the original demo numbers
    L = Ledger()
    for co, (entity, cur, fx, size, dec) in M.COMPANIES.items():
        rnd = lambda x: round(x, dec)  # noqa: E731
        scale = fx * size
        cc = lambda s: M.cc_code(co, s)  # noqa: E731
        for m in range(1, last_month + 1):
            s = M.SEASONALITY[m] * growth
            # ---- Sales invoices + cost of goods sold ----
            gross_month = M.GROSS_SALES_MY_MONTH * scale * s
            n_inv = int(M.INVOICES_PER_MONTH * size * random.uniform(0.92, 1.08))
            weights = [random.lognormvariate(0, 0.7) for _ in range(n_inv)]
            wsum = sum(weights)
            bus, bw = list(M.BU_SHARE), list(M.BU_SHARE.values())
            chans, cw = [g for g, _ in M.CHANNELS], [w for _, w in M.CHANNELS]
            gross_by_bu = {b: 0.0 for b in bus}
            for w in weights:
                bu = random.choices(bus, bw)[0]
                ch = random.choices(chans, cw)[0]
                amt = rnd(gross_month * w / wsum)
                if amt == 0:
                    continue
                day = random.randint(1, last_day(year, m))
                sales_cc = cc("1150") if ch == 400100 and random.random() < 0.5 else cc(bu)
                L.post(co, year, m, day, "RV", [(140000, "", amt), (ch, sales_cc, -amt)],
                       "Customer invoice")
                cogs = rnd(amt * random.uniform(0.30, 0.38))
                L.post(co, year, m, day, "WL", [(500100, cc("3120"), cogs), (150000, "", -cogs)],
                       "Goods issue - standard cost")
                gross_by_bu[bu] += amt
            # ---- Gross-to-net accruals (per BU, per type) ----
            for bu, g in gross_by_bu.items():
                for gl, share in M.GTN:
                    a = rnd(g * share * random.uniform(0.85, 1.15))
                    L.post(co, year, m, last_day(year, m), "SA",
                           [(gl, cc(bu), a), (230000, "", -a)], "Gross-to-net accrual")
            # ---- Other cost of goods sold ----
            ppv = rnd(gross_month * random.uniform(-0.006, 0.010))
            L.post(co, year, m, 25, "SA", [(500200, cc("3140"), ppv), (211000, "", -ppv)],
                   "Purchase price variance")
            expiry = rnd(gross_month * random.uniform(0.002, 0.008))
            L.post(co, year, m, 26, "SA", [(500300, cc("3130"), expiry), (150000, "", -expiry)],
                   "Expired stock write-off")
            freight = rnd(gross_month * random.uniform(0.010, 0.016))
            L.post(co, year, m, 20, "KR", [(500400, cc("3110"), freight), (211000, "", -freight)],
                   "Inbound freight & import duties")
            # ---- Payroll (one document, all cost centres) ----
            lines, total = [], 0.0
            for suffix, (dept, _, heads) in M.COST_CENTRES.items():
                sal_gl, oncost_gl = M.PAYROLL_GL[dept]
                sal = rnd(heads * M.AVG_MONTHLY_PAY_MYR * scale / size * growth ** 0.5 * random.uniform(0.97, 1.03))
                on = rnd(sal * M.EMPLOYER_ONCOST)
                lines += [(sal_gl, cc(suffix), sal), (oncost_gl, cc(suffix), on)]
                total += sal + on
                if suffix in M.BU_CCS:
                    inc = rnd(sal * (0.35 if m % 3 == 0 else 0.12))
                    lines.append((610200, cc(suffix), inc))
                    total += inc
            lines.append((220000, "", -rnd(total)))
            if abs(sum(a for *_, a in lines)) >= 0.005:     # rounding residue onto the last line
                gl, c_, a = lines[-1]
                lines[-1] = (gl, c_, rnd(a - sum(x for *_, x in lines)))
            L.post(co, year, m, last_day(year, m), "PY", lines, f"Payroll {year}-{m:02d}")
            # ---- Supplier invoices ----
            for gl, suffixes, base, n in M.AP_SPEND:
                month_total = base * scale * growth ** 0.7 * random.uniform(0.85, 1.15)
                parts = [random.lognormvariate(0, 0.5) for _ in range(max(1, round(n * size * random.uniform(0.9, 1.1))))]
                psum = sum(parts)
                for p in parts:
                    a = rnd(month_total * p / psum)
                    if a:
                        L.post(co, year, m, random.randint(1, last_day(year, m)), "KR",
                               [(gl, cc(random.choice(suffixes)), a), (211000, "", -a)],
                               M.GL_TEXT[gl])
            # ---- Depreciation & amortisation ----
            dep = [(660100, cc("3120"), rnd(220_000 * scale)), (660100, cc("4150"), rnd(60_000 * scale)),
                   (660200, cc("4130"), rnd(70_000 * scale))]
            dep_total = sum(a for *_, a in dep)
            dep_ppe = sum(a for g, _, a in dep if g == 660100)
            L.post(co, year, m, last_day(year, m), "AF",
                   dep + [(160000, "", -rnd(dep_ppe)), (170000, "", -rnd(dep_total - dep_ppe))],
                   "Depreciation & amortisation run")

    items = L.frame()
    # Balances from the CLEAN items -> injected errors show up as reconciliation breaks
    signed = items["DMBTR"].where(items["SHKZG"] == "S", -items["DMBTR"])
    bal = (items.assign(BALANCE=signed)
           .groupby(["BUKRS", "GJAHR", "MONAT", "HKONT", "WAERS"], as_index=False)["BALANCE"].sum())
    bal["BALANCE"] = bal["BALANCE"].round(2)
    bal = bal[["BUKRS", "GJAHR", "MONAT", "HKONT", "BALANCE", "WAERS"]]

    if inject_errors:
        m = last_month
        # MY01: a P&L account missing from mapping.xlsx, and a brand-new cost centre
        L2 = Ledger(); L2.doc_no = dict(L.doc_no)
        L2.post("MY01", year, m, 27, "SA", [(690100, "MY4110", 48_250.00), (113100, "", -48_250.00)],
                "FX loss on USD payables (unmapped GL)")
        L2.post("MY01", year, m, 27, "KR", [(610700, "MY1190", 15_400.00), (211000, "", -15_400.00)],
                "Rare diseases BU travel - new cost centre")
        # TH01: a half-extracted document (credit line missing)
        L2.post("TH01", year, m, 27, "KR", [(640200, "TH3120", 182_000.00)],
                "Cold-chain invoice - credit line missing", balanced=False)
        items = pd.concat([items, L2.frame()], ignore_index=True)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    items.to_csv(OUT_DIR / f"FAGLL03_{year}.csv", index=False)
    bal.to_csv(OUT_DIR / f"FAGLB03_{year}.csv", index=False)
    pd.DataFrame([{"SAKNR": f"{k:010d}", "TXT50": v} for k, v in M.GL_TEXT.items()]) \
        .to_csv(OUT_DIR / "SKAT.csv", index=False)
    pd.DataFrame([{"BUKRS": co, "KOSTL": M.cc_code(co, s), "KTEXT": d[1], "FUNCTION": d[0]}
                  for co in M.COMPANIES for s, d in M.COST_CENTRES.items()]) \
        .to_csv(OUT_DIR / "CSKS.csv", index=False)
    mb = (OUT_DIR / f"FAGLL03_{year}.csv").stat().st_size / 1e6
    print(f"Meridian Pharma APAC mock SAP written to {OUT_DIR}")
    print(f"  {len(items):,} line items ({mb:.0f} MB), {len(items[['BUKRS', 'BELNR']].drop_duplicates()):,} documents, "
          f"{len(M.COMPANIES)} companies, periods 01-{last_month:02d}/{year}"
          f"{', WITH injected errors (MY01, TH01)' if inject_errors else ''}  [{time.time() - t0:.0f}s]")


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
