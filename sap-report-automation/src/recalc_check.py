"""Optional post-write check: let LibreOffice calculate the finished workbook and confirm the
template's formulas give the same operating profit as the pipeline computed in Python.

openpyxl cannot calculate formulas. Without LibreOffice this check is skipped (WARN) and
Excel will calculate the file when it is opened. On a Mac: brew install --cask libreoffice
"""
import shutil
import subprocess
import tempfile
from pathlib import Path

from openpyxl import load_workbook

from . import report_spec as spec
from .validate import Check

MAC_PATH = "/Applications/LibreOffice.app/Contents/MacOS/soffice"


def find_soffice():
    for p in (shutil.which("soffice"), shutil.which("libreoffice"), MAC_PATH):
        if p and Path(p).exists():
            return p
    return None


def recalc_check(xlsx: Path, tolerance: float) -> Check:
    name = "Template formulas reproduce pipeline numbers"
    soffice = find_soffice()
    if not soffice:
        return Check(name, "WARN", "Skipped - LibreOffice not installed. Excel will calculate on open; "
                                   "compare Checks!G6 and G9 (should be 0).")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = tmp / "in" / xlsx.name
        src.parent.mkdir()
        shutil.copyfile(xlsx, src)
        try:
            subprocess.run([soffice, "--headless", "--calc", "--convert-to", "xlsx",
                            "--outdir", str(tmp / "out"), str(src)],
                           check=True, capture_output=True, timeout=120,
                           env={"HOME": str(tmp), "PATH": "/usr/bin:/bin:/usr/local/bin"})
        except Exception as e:  # noqa: BLE001
            return Check(name, "WARN", f"Skipped - LibreOffice failed: {e}")
        wb = load_workbook(tmp / "out" / xlsx.name, data_only=True)

    ck = wb["Checks"]
    vals = {k: ck[c].value for k, c in spec.RECON_CELLS.items()}
    errors = [f"{ws.title}!{c.coordinate}={c.value}" for ws in wb.worksheets
              for row in ws.iter_rows() for c in row
              if isinstance(c.value, str) and c.value.startswith("#")]
    if errors:
        return Check(name, "FAIL", f"Formula errors: {errors[:5]}")
    if vals["template_op_month"] is None:
        return Check(name, "WARN", "LibreOffice returned no values")
    dm, dy = vals["diff_month"] or 0, vals["diff_ytd"] or 0
    ok = abs(dm) <= tolerance and abs(dy) <= tolerance
    return Check(name, "PASS" if ok else "FAIL",
                 f"Operating profit month {vals['template_op_month']:,.2f} (diff {dm:,.2f}); "
                 f"YTD {vals['template_op_ytd']:,.2f} (diff {dy:,.2f})")
