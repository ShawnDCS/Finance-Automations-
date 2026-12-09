# Finance Automations

| Automation | What it does | Status |
|---|---|---|
| [sap-report-automation](sap-report-automation/) | Pulls G/L data from SAP, validates it and fills the finance-approved Excel P&L template | Pilot (mock SAP data), v0.5.0: basic + pharma scenarios, dashboard + forecast, Mac desktop app |

Each automation has its own README (how it works) and RUNBOOK (how to run it and fix failures).

> Never commit real credentials, SAP extracts or generated reports. Each project's `.gitignore` keeps them out.
