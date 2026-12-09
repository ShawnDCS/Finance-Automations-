# Changelog

Record every change to code, template or mapping here: what, why, who approved.

## [0.6.1] - 2026-12-09
### Fixed
- Desktop app: "No module named 'src.specs.group'". Report types are now read from the project folder
  (`src/specs/*.py`) at run time, so a new report type works without rebuilding the app; the build scripts
  also bundle every spec automatically. A missing report type now names the available ones.

## [0.6.0] - 2026-12-09
### Added
- Group scenario "Meridian Pharma Group": 10 affiliates, 10 currencies, 20 years (2007 - Nov 2026), ~4.5M
  line items of full books (cash, AR/AP settlement, inventory, capex, restructuring, interest, FX, tax), plus
  T001, TCURR, SKAT, CSKS, BUDGET and EVENTS files (`mock_sap/generate_group_data.py`, `group_master.py`)
- `group` spec: P&L to net profit (finance costs, FX, profit before tax, tax, effective tax rate); template,
  mapping (13 GL ranges, 210 cost centres), settings with 3 years of forecast history
- Company go-live dates (`go_live` in settings): `--company ALL` only runs affiliates live in the period;
  `--company MY01,JP01` lists
- `tools/stress_test.py`: runs many periods x companies and writes a formatted Stress_Test_Results.xlsx
- Per-company run metrics (timing, checks, forecast accuracy, YTD values) for the stress test and app

## [0.5.1] - 2026-12-09
### Changed - report layout and readability
- Dashboard: amounts auto-scaled to k / m / bn (tiles and axes), Arial in charts, 11pt chart titles that no
  longer overlap the plot, light gridlines, quarterly time labels, charts aligned to the KPI tile grid,
  bar-chart axis at the bottom, tiles framed with a larger "This month" figure, opens at 90% zoom
- Chart data moved from the Dashboard to labelled tables at the bottom of the Forecast sheet (no more ####)
- Forecast: no freeze-pane line through the title, month labels instead of period numbers, blank (not "-")
  where there is no prior year, no Excel error triangles
- Checks: status centred and bold, wider wrapped detail column, rows sized to their text
- Every sheet opens at cell A1; reports open on the Dashboard

## [0.5.0] - 2026-12-09
### Added
- Forecast engine (`src/forecast.py`): Holt-Winters / Holt / run-rate by history length, 80% range,
  3-month backtest; full-year outlook + rolling next 12 months; prior years read from the SAP source
- Forecast sheet and Dashboard sheet (KPI tiles + 4 native Excel charts) added to every report from the spec
  (`src/dashboard.py`); reports open on the Dashboard
- New check "Forecast baseline and dashboard" (PASS, or WARN when under 24 months of history / skipped)
- Mock SAP generators write 3 fiscal years (2024-2026) with growth; 2026 figures unchanged
- `DASHBOARD_TILES` / `DASHBOARD_BARS` per spec; shared `calc_formula`, `row_of`, `kind_of` in report_spec
### Changed
- The finished workbook is saved from the same in-memory object after the self-check (re-opening with
  openpyxl would drop charts)

## [0.4.0] - 2026-12-09
### Added
- Desktop app (`app.py`, Tkinter) with report-type, company, period, data-folder and output-folder pickers,
  a results table, live log, "Create demo data" button and remembered preferences
- `app_core.py`: GUI-free logic (pack discovery, background runs, demo data) - tested headless
- `build_mac.sh` (PyInstaller .app) and `build_windows.bat` (untested)
- `run_report.py`: `--source-folder` and `--output-dir` overrides; callable as `main(argv)`;
  safe logging for many runs in one process; project folder found by searching upwards for `config/`

## [0.3.0] - 2026-12-08
### Added
- Pluggable report specs (`src/specs/basic.py`, `src/specs/pharma.py`); `report_spec` in settings picks one.
  Formula rows are declared as `calc` / `ratio` and the template builder, validation and Python KPI all use them
- Pharma scenario: fictional Meridian Pharma APAC, 6 affiliates, 6 currencies, 126 cost centres, ~485k line items
  (`setup_demo.py --scenario pharma`), pharma P&L template (gross-to-net, functional opex, EBIT), pharma mapping
- Multi-company runs: `--company <code>|ALL`, per-company currency check, entity name on the Cover sheet,
  summary table, one company crashing does not stop the others
- Template check now also verifies the template's spec name and version (Cover!B9)
### Changed
- SAP exports are read once per run (cached) instead of once per company
- Raw snapshots stored per company: `data/raw/<period>/<run>/<company>/`

## [0.2.0] - 2026-12-08
### Added
- Double-click launchers `Run_Report.command` (Mac) and `Run_Report.bat` (Windows), with self-setup on first run
- `src/credentials.py`: secrets from env vars or the OS keychain; pre-flight credential check
- `RUNBOOK.md` for the team
- `--period` optional (defaults to previous month) with input validation; `--version`
- `.exe`-ready path handling (config/templates/output sit next to the executable)
- Open the finished report on Windows as well as Mac

## [0.1.0] - 2026-12-08
### Added
- Pilot pipeline: extract → transform → validate → fill template → self-check → deliver
- Mock SAP generator (FAGLL03 line items, FAGLB03 balances), demo template v1, demo mapping
- 10 validation checks; failed reports routed to `output/failed/`

### Template / mapping versions
| Date | Item | Version | Change | Approved by |
|---|---|---|---|---|
| 2026-12-08 | Template | v1 | Demo template | n/a (demo) |
| 2026-12-08 | Mapping | demo | Demo GL ranges and cost centres | n/a (demo) |
