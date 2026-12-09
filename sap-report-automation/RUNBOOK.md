# Runbook: Monthly P&L Report Automation

**Owner:** _[name]_  **Backup owner:** _[name]_  **Finance contact:** _[name]_
**Repository:** _[company Git URL]_  **Current version:** see `CHANGELOG.md`

---

## 1. Run the report (2 minutes)

| Mac | Windows |
|---|---|
| Open **`Finance Report Automation.app`** (or double-click **`Run_Report.command`**) | Double-click **`Run_Report.bat`** |

In the app: choose the report type, company (or ALL) and period, check the SAP data folder, then **Run report**.
Each company shows PASS or FAILED; double-click a row to open its report.

1. Type the period (e.g. `2026-11`) or press Enter for last month.
2. Wait for one of three messages:

| Message | Meaning | Do this |
|---|---|---|
| **DONE** | All checks passed | Report is in `output/`. Send / upload as usual |
| **CHECKS FAILED** | Data problem, report blocked | Open `output/failed/…_FAILED.xlsx` → **Checks** sheet → see section 3 |
| **ERROR** | Program couldn't run | See section 4 |

The very first run on a machine takes about a minute longer while it installs itself.

---

## 2. One-time setup on a new machine

1. Install **Python 3.11+** from python.org. On Windows, tick **"Add python.exe to PATH"**.
2. Get the project: `git clone <repo URL>`, or copy the folder from the shared drive.
3. **Mac only:** if macOS says the launcher "can't be opened", right-click → **Open** → **Open**.
   If it says "permission denied", run once in Terminal: `chmod +x Run_Report.command`
4. **When connected to real SAP:** store the password once (input is hidden):
   `python -m src.credentials set sap_password`, then check with `python -m src.credentials check`
5. Double-click the launcher. Done.

---

## 3. When a check FAILS

| Check | Usual cause | Fix |
|---|---|---|
| Template structure matches spec | Someone edited the template layout | Restore the approved template from `templates/`, or update `src/report_spec.py` + bump version (owner) |
| Source data present for period | Wrong period / export not run yet | Check the period; re-run the SAP export |
| Single expected currency | Extract includes another company code | Check the export filters |
| All documents balance | Export cut off half a document | Re-run the export for the full period |
| Line items reconcile to G/L balances | Line items and balances exported at different times, or postings missing | Export both again, back to back |
| All P&L accounts mapped | **New G/L account opened in SAP** | Ask finance which report line → add to `config/mapping.xlsx` → re-run |
| All cost centres mapped | **New cost centre** | Ask finance which department → add to `mapping.xlsx` → re-run |
| Departments match template columns | Mapping uses a department not on the template | Fix the mapping, or ask the owner to add a column |
| Data sheet complete vs SAP | Follows from an unmapped account or cost centre | Fix the earlier check first |
| Forecast baseline and dashboard (WARN) | Under 24 months of history, or prior-year SAP files missing | Report is still delivered. Add prior years to the SAP data folder for a seasonal forecast |
| Template formulas reproduce pipeline numbers | Formula on the template broken / edited | Owner investigates. Don't send the report |

**Never** fix numbers by hand in the output file. Fix the cause and re-run, so the next month works too.

---

## 4. When it shows ERROR

| Message contains | Fix |
|---|---|
| `Python 3 is not installed` | Section 2, step 1 |
| `Package install failed` | Check internet / company proxy; try again on the office network |
| `Invalid period` | Use `YYYY-MM`, e.g. `2026-11` |
| `SAP export not found` | The export file isn't in the source folder in `config/settings.json` |
| `Missing credential` | `python -m src.credentials set <name>` |
| Anything else | Send the newest file in `logs/` to the owner |

---

## 5. Changing things (who does what)

| Change | Who | How |
|---|---|---|
| New G/L account / cost centre | Finance + owner | Edit `config/mapping.xlsx`, note it in `CHANGELOG.md` |
| Template layout | Finance requests, owner implements | New template file + `report_spec.py` + bump `TEMPLATE_VERSION` + parallel check |
| Code | Owner / backup | Branch → test with `python setup_demo.py --inject-errors` → merge → bump `__version__` in `run_report.py` |

Every change gets a line in `CHANGELOG.md`.

---

## 6. Where things are

| Folder | Contents | Keep? |
|---|---|---|
| `output/` | Delivered reports | Copy to SharePoint; local copy can be cleared |
| `output/failed/` | Blocked reports | Clear after the issue is fixed |
| `data/raw/` | Exact SAP data used per run (audit trail) | Contains financial data. Company storage only, keep per retention policy |
| `logs/` | Run logs + `run_history.jsonl` | Keep 12 months |
