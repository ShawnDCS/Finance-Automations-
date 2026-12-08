# Changelog

Record every change to code, template or mapping here: what, why, who approved.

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
