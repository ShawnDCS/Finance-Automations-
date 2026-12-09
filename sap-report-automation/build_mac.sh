#!/bin/bash
# Builds "Finance Report Automation.app" on a Mac (Apple Silicon or Intel).
# Run from this folder:  ./build_mac.sh
# The app is placed in this project folder, next to config/ and templates/ - keep it here,
# because it reads the report packs, templates and mappings from this folder.
set -e
cd "$(dirname "$0")"
APP="Finance Report Automation"

[ -x .venv/bin/python ] || python3 -m venv .venv
source .venv/bin/activate

echo "1/3 Installing build tools..."
pip install -q --upgrade pip
pip install -q -r requirements.txt pyinstaller

if ! python -c "import tkinter" 2>/dev/null; then
  PYV=$(python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
  echo
  echo "Tkinter (the window toolkit) is missing for Python $PYV. Install it once with:"
  echo "    brew install python-tk@$PYV"
  echo "then run ./build_mac.sh again."
  exit 1
fi

echo "2/3 Building the app (1-3 minutes)..."
rm -rf build dist "$APP.app"
# every report type in src/specs is bundled (the app also reads them from this folder at run time)
SPECS=()
for f in src/specs/*.py; do
  n=$(basename "$f" .py); [ "$n" = "__init__" ] || SPECS+=(--hidden-import "src.specs.$n")
done
pyinstaller --noconfirm --clean --log-level WARN --windowed --name "$APP" \
  --osx-bundle-identifier com.financeautomation.reports \
  "${SPECS[@]}" --collect-submodules src \
  app.py

echo "3/3 Tidying up..."
mv "dist/$APP.app" .
rm -rf build dist "$APP.spec"

echo
echo "Built: $(pwd)/$APP.app"
echo "Open it with:  open \"$APP.app\"   (or double-click it in Finder)"
