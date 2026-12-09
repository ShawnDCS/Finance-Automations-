# SAP → Excel Report Automation — Pilot Blueprint

Pulls G/L data from SAP, maps it to finance's report lines, validates it, and fills the
**finance-approved Excel template**. It never builds a report from scratch.

This pilot runs on a Mac with **mock SAP data**. Moving to real SAP changes **one file**
(`src/sap_source.py`) and one setting (`source.type`).

---

## 1. Quick start

**Easiest:** double-click `Run_Report.command` (Mac) or `Run_Report.bat` (Windows). It sets itself up
on first run. Team instructions are in **[RUNBOOK.md](RUNBOOK.md)**.

**From the terminal (developers):**

```bash
cd sap-report-automation
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python setup_demo.py                       # builds demo template, mapping and mock SAP data
python run_report.py --period 2026-11 --open
```

You get `output/MY01_PL_Report_2026-11.xlsx`.

**See the safety net work:**

```bash
python setup_demo.py --inject-errors       # unmapped GL, unknown cost centre, half-extracted document
python run_report.py --period 2026-11      # → FAIL, report goes to output/failed/, exit code 1
python setup_demo.py                       # back to clean data
```

Optional: `brew install --cask libreoffice` turns on the formula self-check (step 4b). Without it,
that check shows WARN and Excel calculates the file when you open it.

---

### Scenarios

| Scenario | Setup | Run | Scale |
|---|---|---|---|
| **basic** (default) | `python setup_demo.py` | `python run_report.py --period 2026-11` | 1 company (MY01, MYR), 2024-2026 (~2,100 line items) |
| **pharma** | `python setup_demo.py --scenario pharma` | `python run_report.py --settings config/pharma/settings.json --period 2026-11 --company ALL` | Fictional *Meridian Pharma APAC*: 6 affiliates (MY, SG, TH, ID, PH, VN), 6 currencies, 126 cost centres, 2024-2026 (~1.5M line items, ~146 MB) |

| **group** | `python setup_demo.py --scenario group` | `python run_report.py --settings config/group/settings.json --period 2026-11 --company ALL` | Fictional *Meridian Pharma Group*: 10 affiliates (+ AU, JP, CN, IN), 10 currencies, **20 years** (2007 - Nov 2026), full books, P&L to net profit, ~4.5M line items (~420 MB) |

**Group scenario - the full stress test.** The generator (`mock_sap/generate_group_data.py`, ~40 s) writes the
whole set of books: sales, gross-to-net, COGS, inventory purchases, payroll and payment, supplier invoices and
payment runs, customer receipts, rebate settlement, capex, depreciation, restructuring, interest, FX, income tax
and tax payments, opening capital. Plus SAP-style reference files: `T001` (company codes with go-live dates),
`TCURR` (monthly FX to USD), `SKAT`, `CSKS`, `BUDGET_<year>` (plan data for a later budget-vs-actual), and
`EVENTS.csv` - the story built into the numbers (financial crisis 2008-09, patent cliff 2016, oncology launch
2018, COVID 2020, vaccine surge 2021-22, restructurings and an impairment). Affiliates go live over time, and
`--company ALL` only includes those live in the period.

`python tools/stress_test.py --months 2020` runs every year-end 2007-2026 plus every month of 2020 for all live
affiliates and writes `output/group/Stress_Test_Results.xlsx` (results, checks, forecast accuracy by year next to
the business events, every run, full-year trend by affiliate).

Add `--inject-errors` to any setup to see blocked reports. In the pharma run, problems are planted in
MY01 and TH01 only: those two go to `output/pharma/failed/`, and the other four affiliates still deliver.
`--company MY01` runs a single affiliate. A multi-company run ends with a summary table in the log.

### Dashboard and forecast (in every report)

Each report now opens on a **Dashboard** sheet and includes a **Forecast** sheet, both generated from the
report pack's spec, so they work for every pack without changing finance's template.

| Sheet | Contents |
|---|---|
| Dashboard | 4 KPI tiles (month, YTD, full-year outlook, vs prior year) and 4 native Excel charts: top line actual vs forecast, KPI with 80% range, KPI by department, operating expenses by line. All linked by formula to P&L Summary / Forecast |
| Forecast | Full-year outlook per report line (actual YTD + forecast rest of year vs prior year), next 12 months, and the monthly trend table behind the charts. Method and backtest error stated at the top |

**Forecast method** (`src/forecast.py`, no extra libraries): Holt-Winters with 12-month seasonality and damped
trend when 24+ months of history exist; Holt (trend only) for 6-23 months; run-rate below that. Parameters by
grid search on one-step errors; 80% range from the model error; backtest holds out the last 3 months. History =
prior fiscal years read from the same SAP source (`forecast.history_years` in settings, default 2). It's a
**statistical baseline** from actuals only, to sit next to finance's own forecast, not to replace it.
The forecast never blocks a report: problems show as WARN on the Checks sheet.

**Layout standard:** one font (Arial) everywhere, dashboard amounts scaled to k/m/bn, charts aligned to the
tile grid, no placeholder dashes or error triangles, every sheet opens at A1 and fits landscape A4 when printed.
Keep to this for any new sheet (see the docstring in `src/dashboard.py`).

Tiles and cost bars per report type: `DASHBOARD_TILES` / `DASHBOARD_BARS` in `src/specs/<name>.py`.

### Desktop app (Mac now, Windows later)

A one-window app for people who don't use the terminal: pick the report type, company (or ALL), period,
SAP data folder and output folder, then **Run report**. Results show PASS/FAILED per company; double-click
a row to open the report. **Create demo data** builds the mock SAP files if they're missing.

| | Command |
|---|---|
| Try it from source | `python app.py` |
| Build the Mac app | `./build_mac.sh` → `Finance Report Automation.app` in this folder |
| Build the Windows app (untested) | `build_windows.bat` |

The app reads report packs, templates and mappings from the **project folder** (the one with `config/`),
so keep the built app inside it, and update templates or mappings without rebuilding. Window toolkit on Mac:
`brew install python-tk@3.14` (the build script tells you if it's missing). Logic lives in `app_core.py`;
`app.py` is only the window.

## 2. Architecture

```
 Trigger ─► 1 EXTRACT ─► 2 TRANSFORM ─► 3 VALIDATE ─► 4 LOAD ─► 4b SELF-CHECK ─► 5 DELIVER + LOG
 (cron /    sap_source   transform.py   validate.py   write_     recalc_check.py   deliver.py
  manual)   .py                                       excel.py
```

| Step | File | What it does |
|---|---|---|
| 1 Extract | `src/sap_source.py` | Gets G/L line items + G/L balances from SAP, then snapshots both to `data/raw/<period>/<run>/` (audit trail) |
| 2 Transform | `src/transform.py` | Strips SAP quirks (leading zeros, S/H debit-credit flag), keeps P&L accounts, maps GL → report line and cost centre → department using `config/mapping.xlsx` |
| 3 Validate | `src/validate.py` | 9 checks (below). Any FAIL blocks delivery |
| 4 Load | `src/write_excel.py` | Copies the template, writes only the hidden **Data** sheet, the Cover inputs and the Checks sheet. All formatting and formulas come from the template |
| 4b Self-check | `src/recalc_check.py` | Calculates the finished file and confirms the template formulas give the same operating profit as Python did independently |
| 5 Deliver | `src/deliver.py` | PASS → `output/`, FAIL → `output/failed/`. Appends to `logs/run_history.jsonl` |
| Layout spec | `src/report_spec.py` + `src/specs/<name>.py` | The template layout per report type (rows, departments, formulas as `calc`/`ratio` rows). Chosen by `report_spec` in settings |

### Project layout
```
config/      settings.json, mapping.xlsx          ← finance signs off mapping.xlsx
templates/   Finance_Monthly_PL_Template_v1.xlsx  ← finance's template, never modified by code
mock_sap/    generate_mock_data.py, exports/      ← stands in for SAP
src/         pipeline code
tools/       builders for the demo template + mapping (not needed once finance gives you theirs)
data/raw/    SAP snapshots per run
output/      reports (output/failed/ for blocked ones)
logs/        run_<timestamp>.log, run_history.jsonl
```

---

## 3. How "follows finance's template" is guaranteed

1. **Template-as-master.** The code copies finance's file and fills blanks. It doesn't style anything.
2. **Data/layout separation.** SAP data goes only to the hidden `Data` sheet. The visible P&L uses
   `SUMIFS` formulas finance can inspect.
3. **Structure check.** Before writing, the template's sheets, headers and row labels are compared
   to `report_spec.py`. If someone edits the template, the run fails loudly instead of writing to the wrong cells.
4. **Mapping in Excel, not code.** `mapping.xlsx` holds GL ranges, signs and cost-centre → department. Finance reviews it.
5. **Numbers checked two ways.** Python recomputes operating profit independently. The `Checks` sheet shows
   pipeline vs. template values and the difference (should be 0).

### Validation checks

| # | Check | Catches |
|---|---|---|
| 1 | Template structure matches spec | Template edited / wrong version |
| 2 | Source data present for period | Empty or wrong-period extract |
| 3 | Single expected currency | Mixed-currency extract |
| 4 | All documents balance | Half-extracted documents |
| 5 | Line items reconcile to G/L balances | Missing / extra postings vs SAP's own totals (FAGLB03) |
| 6 | All P&L accounts mapped | New GL account opened in SAP but not in mapping |
| 7 | All cost centres mapped | New cost centre |
| 8 | Departments match template columns | Mapping uses a department the template doesn't have |
| 9 | Data sheet complete vs SAP | Anything lost between extract and report |
| 10 | Template formulas reproduce pipeline numbers | Broken / edited formulas |

---

## 4. Mock SAP: what it imitates

`mock_sap/generate_mock_data.py` writes files with SAP technical field names:

| File | Real SAP equivalent |
|---|---|
| `FAGLL03_2026.csv` | G/L line items: transaction FAGLL03 / FBL3N, table ACDOCA (S/4) or BSEG (ECC) |
| `FAGLB03_2026.csv` | G/L account balances: transaction FAGLB03 |
| `SKAT.csv` | G/L account texts |
| `CSKS.csv` | Cost-centre master |

Fields: `BUKRS` company code · `GJAHR` year · `MONAT` period · `BELNR` document · `HKONT` G/L account
(10 digits with leading zeros) · `KOSTL` cost centre · `SHKZG` S=debit / H=credit · `DMBTR` amount
(unsigned) · `WAERS` currency.
Every document balances, like real SAP. Company MY01, MYR, 5 cost centres, Jan–Nov 2026.

---

## 5. Going from pilot to real SAP

Pick the extract route that IT allows. Only `src/sap_source.py` + `settings.json` change.

| Route | `source.type` | Needs | Notes |
|---|---|---|---|
| **A. Manual/scheduled export** | `file_export` | Nothing. Someone runs FAGLL03 and saves the file, or SAP schedules a job to a share | Works now. Use `column_map` if headers are in display language, e.g. `{"G/L Account": "HKONT", "Company Code": "BUKRS"}` |
| **B. RFC (pyrfc)** | `rfc` | RFC user from SAP Basis, NW RFC SDK, `pip install pyrfc` | Skeleton `RfcSource` reads ACDOCA. Ask for a BAPI/CDS view for production instead of RFC_READ_TABLE |
| **C. OData (S/4HANA)** | `odata` | IT publishes a G/L line-item CDS view as OData | Skeleton `ODataSource` |
| **D. SAP GUI scripting** | (add class) | GUI scripting enabled on client + server | Last resort: fragile when screens change. Windows only |

### Swapping in finance's real template
1. Put their file in `templates/` and point `settings.json → template` at it.
2. Add a hidden `Data` sheet with the headers in `report_spec.DATA_HEADERS` (or change the spec to fit theirs).
3. Point their report cells at `Data` with `SUMIFS` (see the demo template for the pattern).
4. Update `report_spec.py` (sheet names, header row, row labels, cells) and bump `TEMPLATE_VERSION`.
5. Rebuild `mapping.xlsx` with finance from the real chart of accounts and cost centres.

### Production checklist
- [ ] Service account for SAP (not your personal login); credentials in Keychain / Windows Credential Manager (`keyring`), never in code
- [ ] Runs on a Windows server / VM or a scheduled Power Automate Desktop flow
- [ ] Scheduling: Windows Task Scheduler / cron (e.g. working day 1 after period close, 07:00)
- [ ] Delivery: Outlook (`win32com`) or SharePoint; alert email on FAIL with the Checks sheet
- [ ] Parallel run against the manual report for 1–2 closes, with sign-off from finance
- [ ] Code in Git; template and mapping versioned; change requests via finance
- [ ] Data handling: raw snapshots contain financial data, so keep them on company storage with a retention period

---

## 6. Rollout plan

| Phase | Goal | Done when |
|---|---|---|
| 0 Pilot (this) | Prove the pattern on mock data | Clean run PASSes; injected errors FAIL |
| 1 Real exports | Real FAGLL03 export + finance's template + real mapping | Output matches last month's manual report |
| 2 Direct SAP | RFC/OData extract, scheduled | Runs unattended for one close |
| 3 Parallel run | Automation vs manual for 1–2 closes | Finance signs off |
| 4 Production | Manual process retired | Runbook handed over |

---

## 7. Sharing with the team

| Level | What | Status |
|---|---|---|
| **1 Shared code** | Company Git repo + double-click launchers + `RUNBOOK.md` + `CHANGELOG.md` + keychain credentials | ✅ in this version |
| 2 Packaged `.exe` | PyInstaller one-folder build; `config/`, `templates/`, `output/` stay next to the exe (path handling already in `run_report.py`) | After fine-tuning |
| 3 Central runner | Shared VM + service account + Task Scheduler + SharePoint output + team-mailbox alerts | Production target |

**Putting it in Git (first time):**
```bash
git init && git add . && git commit -m "SAP report automation v0.2.0"
git remote add origin <company repo URL> && git push -u origin main
```
`.gitignore` already keeps `.venv/`, `output/`, `logs/` and `data/raw/` (financial data) out of the repo.

**Credentials:** `python -m src.credentials set sap_password` stores a secret in the macOS Keychain /
Windows Credential Manager; `python -m src.credentials check` shows what's missing. List the secrets
a source needs under `source.secrets` in `settings.json`. Env vars `SAPRPT_<NAME>` override (for servers).

## 8. Extending
- **More reports**: copy `report_spec.py` → `report_spec_<name>.py`, plus a template and mapping. Same pipeline.
- **Budget vs actual**: add a budget source (Excel from finance or SAP plan data, ACDOCP) as more Data rows with a `Version` column.
- **Multiple companies**: loop `company_code` in `run_report.py`; one file per company.
