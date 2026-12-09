"""One-time demo setup: builds the demo template, the mapping file and mock SAP data.

  python setup_demo.py                                   # small demo (1 company, MYR)
  python setup_demo.py --inject-errors                   # small demo with problems the checks should catch
  python setup_demo.py --scenario pharma                 # Meridian Pharma APAC: 6 affiliates, ~400k lines
  python setup_demo.py --scenario pharma --inject-errors
  python setup_demo.py --scenario group                  # Meridian Pharma Group: 10 affiliates, 20 years, ~4.5M lines
"""
import argparse
import subprocess
import sys

p = argparse.ArgumentParser()
p.add_argument("--scenario", default="basic", choices=["basic", "pharma", "group"])
p.add_argument("--inject-errors", action="store_true")
a = p.parse_args()
extra = ["--inject-errors"] if a.inject_errors else []

if a.scenario == "group":
    steps = [["tools/make_template.py", "--spec", "group"],
             ["tools/make_mapping.py", "--scenario", "group"],
             ["mock_sap/generate_group_data.py", *extra]]
    run = "python run_report.py --settings config/group/settings.json --period 2026-11 --company ALL"
elif a.scenario == "pharma":
    steps = [["tools/make_template.py", "--spec", "pharma"],
             ["tools/make_mapping.py", "--scenario", "pharma"],
             ["mock_sap/generate_pharma_data.py", *extra]]
    run = "python run_report.py --settings config/pharma/settings.json --period 2026-11 --company ALL"
else:
    steps = [["tools/make_template.py", "--spec", "basic"],
             ["tools/make_mapping.py", "--scenario", "basic"],
             ["mock_sap/generate_mock_data.py", *extra]]
    run = "python run_report.py --period 2026-11"

for cmd in steps:
    subprocess.run([sys.executable, *cmd], check=True)
print(f"\nReady. Now run:  {run}")
