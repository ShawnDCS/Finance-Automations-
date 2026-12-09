"""Mock SAP at scale: 'Meridian Pharma Group', 10 affiliates, 20 years (2007 - Nov 2026), full books.

Writes to mock_sap/group_exports/:
  FAGLL03_<year>.csv   G/L line items, all company codes (one file per fiscal year, like SAP)
  FAGLB03_<year>.csv   G/L period balances (control totals)
  BUDGET_<year>.csv    plan data by company / period / G/L / cost centre (for budget vs actual later)
  TCURR.csv            monthly average FX rates to USD (approximate)
  T001.csv             company codes: name, country, currency, go-live date
  SKAT.csv, CSKS.csv   account texts, cost centres
  EVENTS.csv           the business story behind the numbers (for reading the forecast results)

The books include sales, gross-to-net, cost of goods, inventory purchases, payroll and its payment,
supplier invoices and payment runs, customer receipts, rebate settlements, capex, depreciation,
restructuring, interest, FX, income tax and tax payments, plus opening share capital. Every document
balances. Fictional company and figures.

Usage:
  python mock_sap/generate_group_data.py                      # 2007 .. Nov 2026 (about 1-2 minutes)
  python mock_sap/generate_group_data.py --inject-errors      # problems in MY01 and JP01, Nov 2026
"""
import argparse
import random
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import group_master as M  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "group_exports"
COLUMNS = ["BUKRS", "GJAHR", "MONAT", "BELNR", "BUZEI", "BUDAT", "BLART", "HKONT", "KOSTL",
           "SHKZG", "DMBTR", "WAERS", "SGTXT"]


def last_day(year, month):
    return 28 if month == 2 else 30


class Ledger:
    """Column-wise line items for one fiscal year; balanced documents; P&L running total per month."""

    def __init__(self, year):
        self.year = year
        self.cols = {c: [] for c in COLUMNS}
        self.doc_no = {}
        self.pl = {}                      # company -> signed P&L total this month (debit +)

    def post(self, co, month, day, doc_type, lines, text, balanced=True):
        lines = [(gl, cc, a) for gl, cc, a in lines if a]
        if not lines:
            return
        if balanced and abs(sum(a for *_, a in lines)) >= 0.005:
            raise ValueError(f"unbalanced document {co} {self.year}-{month:02d}: {text}")
        self.doc_no[co] = self.doc_no.get(co, 1_400_000_000) + 1
        budat = date(self.year, month, min(day, last_day(self.year, month))).strftime("%d.%m.%Y")
        cur = M.COMPANIES[co][1]
        c = self.cols
        for i, (gl, cc, amt) in enumerate(lines, start=1):
            c["BUKRS"].append(co); c["GJAHR"].append(self.year); c["MONAT"].append(f"{month:02d}")
            c["BELNR"].append(str(self.doc_no[co])); c["BUZEI"].append(f"{i:03d}")
            c["BUDAT"].append(budat); c["BLART"].append(doc_type); c["HKONT"].append(f"{gl:010d}")
            c["KOSTL"].append(cc); c["SHKZG"].append("S" if amt >= 0 else "H")
            c["DMBTR"].append(abs(amt)); c["WAERS"].append(cur); c["SGTXT"].append(text)
            if 400000 <= gl <= 799999:
                self.pl[co] = self.pl.get(co, 0.0) + amt

    def frame(self):
        return pd.DataFrame(self.cols)


class CompanyState:
    """Balances carried across months/years so receipts, payments and settlements make sense."""

    def __init__(self):
        self.ar = self.ap = self.rebate = self.tax = self.restr = 0.0
        self.opened = False


def simulate_month(L: Ledger, co: str, st: CompanyState, year: int, m: int):
    entity, cur, country, fx, size, dec, tax_rate, _ = M.COMPANIES[co]
    rnd = lambda x: round(x, dec)  # noqa: E731
    cc = lambda s: M.cc_code(co, s)  # noqa: E731
    g = M.global_index(year, m)
    s = M.SEASONALITY[m]
    L.pl[co] = 0.0
    eod = last_day(year, m)

    if not st.opened:                                         # go-live: share capital + loan
        cap = rnd(60_000_000 * fx * size)
        L.post(co, m, 1, "SA", [(113100, "", cap), (300000, "", -cap)], "Opening share capital")
        loan = rnd(40_000_000 * fx * size)
        L.post(co, m, 1, "SA", [(113100, "", loan), (260000, "", -loan)], "Intercompany loan drawdown")
        st.opened = True

    # ---- sales (summary billing documents) + cost of goods sold
    gross_month = M.GROSS_SALES_MY_2026 * fx * size * g * s
    n_docs = max(40, int(M.SALES_DOCS_PER_MONTH * size ** 0.5 * random.uniform(0.92, 1.08)))
    weights = {b: M.BU_SHARE[b] * M.bu_multiplier(b, year, m) for b in M.BU_CCS}
    wsum = sum(weights.values())
    chans, cw = [gl for gl, _ in M.CHANNELS], [w for _, w in M.CHANNELS]
    gross_by_bu, cogs_total = {b: 0.0 for b in M.BU_CCS}, 0.0
    for bu in M.BU_CCS:
        bu_total = gross_month * weights[bu] / wsum * (wsum / sum(M.BU_SHARE.values()))
        n = max(5, round(n_docs * weights[bu] / wsum))
        parts = [random.lognormvariate(0, 0.6) for _ in range(n)]
        psum = sum(parts)
        for p in parts:
            amt = rnd(bu_total * p / psum)
            if not amt:
                continue
            ch = random.choices(chans, cw)[0]
            day = random.randint(1, eod)
            sales_cc = cc("1150") if ch == 400100 and random.random() < 0.5 else cc(bu)
            L.post(co, m, day, "RV", [(140000, "", amt), (ch, sales_cc, -amt)], "Customer billing")
            cogs_ratio = 0.27 if bu == "1110" else (0.36 if bu == "1140" else 0.32)
            cogs = rnd(amt * random.uniform(cogs_ratio - 0.03, cogs_ratio + 0.03))
            L.post(co, m, day, "WL", [(500100, cc("3120"), cogs), (150000, "", -cogs)], "Goods issue")
            gross_by_bu[bu] += amt
            cogs_total += cogs
            st.ar += amt

    # ---- gross-to-net accruals (price pressure from 2016 adds 1pp of rebates)
    for bu, gsum in gross_by_bu.items():
        for gl, share in M.GTN:
            rate = share + (0.01 if gl == 450100 and year >= 2016 else 0.0)
            a = rnd(gsum * rate * random.uniform(0.85, 1.15))
            L.post(co, m, eod, "SA", [(gl, cc(bu), a), (230000, "", -a)], "Gross-to-net accrual")
            st.rebate += a

    # ---- other cost of goods sold + inventory replenishment
    for gl, ccs, lo, hi, text in ((500200, "3140", -0.006, 0.010, "Purchase price variance"),
                                  (500300, "3130", 0.002, 0.008, "Expired stock write-off"),
                                  (500400, "3110", 0.010, 0.016, "Inbound freight & duties")):
        a = rnd(gross_month * random.uniform(lo, hi))
        credit = 150000 if gl == 500300 else 211000
        L.post(co, m, 25, "SA", [(gl, cc(ccs), a), (credit, "", -a)], text)
        if credit == 211000:
            st.ap += a
    buy = rnd(cogs_total * random.uniform(0.98, 1.06))
    L.post(co, m, 10, "WE", [(150000, "", buy), (211000, "", -buy)], "Goods receipt - finished goods")
    st.ap += buy

    # ---- payroll + payment
    pay = M.AVG_PAY_MYR_2026 * fx / (1 + M.PAY_INFLATION) ** (2026 - year)
    lines, total = [], 0.0
    for suffix, (dept, _, heads) in M.COST_CENTRES.items():
        hc = heads * size ** 0.6 * (0.75 + 0.25 * g)
        sal = rnd(hc * pay * random.uniform(0.98, 1.02))
        on = rnd(sal * M.ONCOST)
        sal_gl, on_gl = M.PAYROLL_GL[dept]
        lines += [(sal_gl, cc(suffix), sal), (on_gl, cc(suffix), on)]
        total += sal + on
        if suffix in M.BU_CCS:
            inc = rnd(sal * (0.35 if m % 3 == 0 else 0.12))
            lines.append((610200, cc(suffix), inc))
            total += inc
    total = rnd(total)
    lines.append((220000, "", -total))
    resid = rnd(sum(a for *_, a in lines))
    if resid:
        gl, c_, a = lines[-1]
        lines[-1] = (gl, c_, rnd(a - resid))
    L.post(co, m, eod, "PY", lines, f"Payroll {year}-{m:02d}")
    L.post(co, m, eod, "ZP", [(220000, "", total), (113100, "", -total)], "Salary payment")

    # ---- supplier invoices
    spend_scale = fx * size ** 0.8 * (0.6 + 0.4 * g)
    for gl, suffixes, base, n in M.AP_SPEND:
        month_total = base * spend_scale * random.uniform(0.85, 1.15)
        k = max(1, round(n * size ** 0.4 * random.uniform(0.9, 1.1)))
        parts = [random.lognormvariate(0, 0.5) for _ in range(k)]
        psum = sum(parts)
        for p in parts:
            a = rnd(month_total * p / psum)
            if a:
                L.post(co, m, random.randint(1, eod), "KR",
                       [(gl, cc(random.choice(suffixes)), a), (211000, "", -a)], M.GL_TEXT[gl])
                st.ap += a

    # ---- one-off charges (restructuring / impairment)
    for y, mm, suffix, gl, base, text in M.ONE_OFFS:
        if (y, mm) == (year, m):
            a = rnd(base * fx * size * random.uniform(0.9, 1.1))
            credit = 240000 if gl == 670100 else 170000
            L.post(co, m, eod, "SA", [(gl, cc(suffix), a), (credit, "", -a)], text)
            if credit == 240000:
                st.restr += a
    if st.restr > 0:                                           # provision used over ~6 months
        use = rnd(st.restr / 6 if st.restr > 1 else st.restr)
        L.post(co, m, 20, "ZP", [(240000, "", use), (113100, "", -use)], "Restructuring payments")
        st.restr -= use

    # ---- depreciation, amortisation, capex
    da_scale = fx * size * (0.55 + 0.45 * g)
    dep = [(660100, cc("3120"), rnd(220_000 * da_scale)), (660100, cc("4150"), rnd(60_000 * da_scale)),
           (660200, cc("4130"), rnd(70_000 * da_scale))]
    dep_ppe = rnd(sum(a for gl, _, a in dep if gl == 660100))
    dep_sw = rnd(sum(a for gl, _, a in dep if gl == 660200))
    L.post(co, m, eod, "AF", dep + [(160000, "", -dep_ppe), (170000, "", -dep_sw)],
           "Depreciation & amortisation run")
    if m % 3 == 0:
        capex = rnd(1_100_000 * da_scale * random.uniform(0.7, 1.4))
        L.post(co, m, 15, "AA", [(120000, "", capex), (113100, "", -capex)], "Capital expenditure")

    # ---- interest + FX
    interest = rnd(40_000_000 * fx * size * 0.045 / 12)
    L.post(co, m, eod, "SA", [(710100, cc("4110"), interest), (113100, "", -interest)],
           "Interest on intercompany loan")
    dep_int = rnd(gross_month * 0.0015)
    L.post(co, m, eod, "SA", [(113100, "", dep_int), (710200, cc("4110"), -dep_int)], "Deposit interest")
    fxr = rnd(gross_month * random.gauss(0, 0.004))
    L.post(co, m, eod, "SA", [(720100, cc("4110"), fxr), (113100, "", -fxr)], "Revaluation of foreign currency payables")

    # ---- cash: customer receipts, rebate settlement, supplier payment run
    receipt = rnd(st.ar * 30 / M.DSO_DAYS[country])
    L.post(co, m, 28, "DZ", [(113100, "", receipt), (140000, "", -receipt)], "Customer receipts")
    st.ar -= receipt
    settle = rnd(st.rebate * 0.5)
    L.post(co, m, 28, "DG", [(230000, "", settle), (140000, "", -settle)], "Rebate credit notes")
    st.rebate -= settle
    st.ar -= settle
    payrun = rnd(st.ap * 30 / 50)
    L.post(co, m, 26, "ZP", [(211000, "", payrun), (113100, "", -payrun)], "Supplier payment run")
    st.ap -= payrun

    # ---- income tax on this month's profit; paid quarterly
    pbt = -L.pl.get(co, 0.0)
    tax = rnd(max(0.0, pbt) * tax_rate)
    L.post(co, m, eod, "SA", [(800100, cc("4110"), tax), (250000, "", -tax)], "Income tax provision")
    st.tax += tax
    if m % 3 == 0 and st.tax > 0:
        paid = rnd(st.tax)
        L.post(co, m, eod, "ZP", [(250000, "", paid), (113100, "", -paid)], "Income tax instalment")
        st.tax -= paid


def build_budget(items: pd.DataFrame, year: int, prev_actual: pd.DataFrame | None):
    """Plan per company / month / P&L account / cost centre: prior-year actual x growth target."""
    pl = items[(items["HKONT"].astype(int) >= 400000) & (items["HKONT"].astype(int) <= 799999)]
    base = prev_actual if prev_actual is not None else pl
    signed = base["DMBTR"].where(base["SHKZG"] == "S", -base["DMBTR"])
    b = (base.assign(AMOUNT=signed).groupby(["BUKRS", "MONAT", "HKONT", "KOSTL", "WAERS"], as_index=False)
         ["AMOUNT"].sum())
    growth = 1.06 if prev_actual is not None else 1.0
    b["AMOUNT"] = (b["AMOUNT"] * growth * [random.uniform(0.96, 1.06) for _ in range(len(b))]).round(2)
    b.insert(1, "GJAHR", year)
    b.insert(0, "RVERS", "BUD")                 # plan version, as in SAP plan data
    return b


def generate(first=M.FIRST_YEAR, last=M.LAST_YEAR, last_month=11, inject_errors=False):
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    states = {co: CompanyState() for co in M.COMPANIES}
    total, prev_pl = 0, None
    for year in range(first, last + 1):
        random.seed(1000 + year)
        L = Ledger(year)
        months = range(1, (last_month if year == last else 12) + 1)
        for m in months:
            for co, meta in M.COMPANIES.items():
                if (year, m) >= meta[7]:
                    simulate_month(L, co, states[co], year, m)
        items = L.frame()
        signed = items["DMBTR"].where(items["SHKZG"] == "S", -items["DMBTR"])
        bal = (items.assign(BALANCE=signed)
               .groupby(["BUKRS", "GJAHR", "MONAT", "HKONT", "WAERS"], as_index=False)["BALANCE"].sum())
        bal["BALANCE"] = bal["BALANCE"].round(2)
        if inject_errors and year == last:
            m = last_month
            L2 = Ledger(year)
            L2.doc_no = dict(L.doc_no)
            L2.post("MY01", m, 27, "SA", [(690100, "MY4110", 52_000.0), (113100, "", -52_000.0)],
                    "Misc expense (unmapped GL)")
            L2.post("JP01", m, 27, "KR", [(610700, "JP1190", 2_400_000.0), (211000, "", -2_400_000.0)],
                    "Travel - new cost centre not in mapping")
            L2.post("JP01", m, 27, "KR", [(640200, "JP3120", 8_800_000.0)],
                    "Cold-chain invoice - credit line missing", balanced=False)
            items = pd.concat([items, L2.frame()], ignore_index=True)
        items.to_csv(OUT_DIR / f"FAGLL03_{year}.csv", index=False)
        bal[["BUKRS", "GJAHR", "MONAT", "HKONT", "BALANCE", "WAERS"]].to_csv(OUT_DIR / f"FAGLB03_{year}.csv",
                                                                             index=False)
        pl = items[(items["HKONT"].astype(int) >= 400000) & (items["HKONT"].astype(int) <= 799999)]
        build_budget(items, year, prev_pl).to_csv(OUT_DIR / f"BUDGET_{year}.csv", index=False)
        prev_pl = pl
        total += len(items)
        print(f"  {year}: {len(items):>9,} line items, {items['BUKRS'].nunique():>2} companies  "
              f"[{time.time() - t0:.0f}s]")

    # ---- reference data
    rows = []
    for cur, rate in M.USD_RATE.items():
        r = rate
        rng = random.Random(sum(map(ord, cur)))
        series = []
        for year in range(M.LAST_YEAR, M.FIRST_YEAR - 1, -1):
            for m in range(12, 0, -1):
                series.append((year, m, round(r, 6)))
                r *= 1 + rng.gauss(0, 0.012)
        rows += [{"KURST": "M", "FCURR": cur, "TCURR": "USD", "GJAHR": y, "MONAT": f"{m:02d}",
                  "UKURS": v} for y, m, v in reversed(series)]
    pd.DataFrame(rows).to_csv(OUT_DIR / "TCURR.csv", index=False)
    pd.DataFrame([{"BUKRS": co, "BUTXT": v[0], "LAND1": v[2], "WAERS": v[1],
                   "GO_LIVE": f"{v[7][0]}-{v[7][1]:02d}"} for co, v in M.COMPANIES.items()]) \
        .to_csv(OUT_DIR / "T001.csv", index=False)
    pd.DataFrame([{"SAKNR": f"{k:010d}", "TXT50": v} for k, v in M.GL_TEXT.items()]) \
        .to_csv(OUT_DIR / "SKAT.csv", index=False)
    pd.DataFrame([{"BUKRS": co, "KOSTL": M.cc_code(co, s), "KTEXT": d[1], "FUNCTION": d[0]}
                  for co in M.COMPANIES for s, d in M.COST_CENTRES.items()]) \
        .to_csv(OUT_DIR / "CSKS.csv", index=False)
    pd.DataFrame(M.EVENTS, columns=["WHEN", "EVENT"]).to_csv(OUT_DIR / "EVENTS.csv", index=False)
    size_mb = sum(p.stat().st_size for p in OUT_DIR.glob("*.csv")) / 1e6
    print(f"Meridian Pharma Group mock SAP written to {OUT_DIR}")
    print(f"  {total:,} line items, {first}-01 to {last}-{last_month:02d}, {len(M.COMPANIES)} companies, "
          f"{size_mb:,.0f} MB{', WITH injected errors (MY01, JP01)' if inject_errors else ''}  "
          f"[{time.time() - t0:.0f}s]")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--first-year", type=int, default=M.FIRST_YEAR)
    p.add_argument("--last-year", type=int, default=M.LAST_YEAR)
    p.add_argument("--last-month", type=int, default=11)
    p.add_argument("--inject-errors", action="store_true")
    a = p.parse_args()
    generate(a.first_year, a.last_year, a.last_month, a.inject_errors)
