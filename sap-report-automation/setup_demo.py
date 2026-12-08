"""One-time demo setup: builds the demo template, the mapping file and mock SAP data.

  python setup_demo.py                  # clean data
  python setup_demo.py --inject-errors  # data with problems the checks should catch
"""
import subprocess
import sys

args = sys.argv[1:]
for cmd in (["tools/make_template.py"], ["tools/make_mapping.py"],
            ["mock_sap/generate_mock_data.py", *args]):
    subprocess.run([sys.executable, *cmd], check=True)
print("\nReady. Now run:  python run_report.py --period 2026-11")
