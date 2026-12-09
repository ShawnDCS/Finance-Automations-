# Finance Automations

| Automation | What it does | Status |
|---|---|---|
| [sap-report-automation](sap-report-automation/) | Pulls G/L data from SAP, validates it and fills the finance-approved Excel P&L template | Pilot (mock SAP data), v0.6.0: basic, pharma and 20-year group scenarios, dashboard + forecast, stress test, Mac desktop app |

Each automation has its own README (how it works) and RUNBOOK (how to run it and fix failures).

> Never commit real credentials, SAP extracts or generated reports. Each project's `.gitignore` keeps them out.
