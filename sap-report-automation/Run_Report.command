#!/bin/bash
# Double-click launcher for macOS.
# First run sets up a private Python environment (.venv) in this folder; later runs reuse it.

cd "$(dirname "$0")" || exit 1
echo "=============================================="
echo "  SAP -> Excel report automation"
echo "=============================================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Install it from https://www.python.org/downloads/ and try again."
  read -r -p "Press Enter to close"; exit 2
fi

if [ ! -x .venv/bin/python ]; then
  echo "First run: setting up the Python environment (about a minute)..."
  python3 -m venv .venv || { echo "Could not create .venv"; read -r -p "Press Enter to close"; exit 2; }
fi

# (Re)install packages only when requirements.txt changed
if ! cmp -s requirements.txt .venv/.requirements-installed 2>/dev/null; then
  echo "Installing / updating packages..."
  .venv/bin/python -m pip install -q --upgrade pip
  if .venv/bin/python -m pip install -q -r requirements.txt; then
    cp requirements.txt .venv/.requirements-installed
  else
    echo "Package install failed - check your internet / proxy connection."
    read -r -p "Press Enter to close"; exit 2
  fi
fi

echo
read -r -p "Report period YYYY-MM (leave blank for last month): " PERIOD
echo

if [ -z "$PERIOD" ]; then
  .venv/bin/python run_report.py --open
else
  .venv/bin/python run_report.py --period "$PERIOD" --open
fi
CODE=$?

echo
case $CODE in
  0) echo ">>> DONE. Report saved in the 'output' folder." ;;
  1) echo ">>> CHECKS FAILED. Report NOT delivered - see output/failed and the Checks sheet. See RUNBOOK.md." ;;
  *) echo ">>> ERROR. Nothing was produced - see the message above and the latest file in 'logs'." ;;
esac
read -r -p "Press Enter to close"
exit $CODE
