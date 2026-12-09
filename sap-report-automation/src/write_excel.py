"""LOAD layer - copy the finance template and fill only its input areas.
Formatting, formulas and layout all come from the template; this code never styles the report."""
import shutil
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font

from . import report_spec as spec

FONT = Font(name="Arial", size=10)


def write_report(template: Path, out_path: Path, data_rows, cover: dict, checks,
                 expected_op: tuple):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(template, out_path)          # template itself is never modified
    wb = load_workbook(out_path)

    # Data sheet: clear old rows, append new
    ws = wb["Data"]
    if ws.max_row > 1:
        ws.delete_rows(2, ws.max_row - 1)
    for row in data_rows.itertuples(index=False):
        ws.append([int(row[0]), row[1], row[2], float(row[3]), int(row[4]), row[5]])
    for r in ws.iter_rows(min_row=2, min_col=4, max_col=4):
        r[0].number_format = "#,##0.00"

    # Cover inputs
    cv = wb["Cover"]
    for key, cell in spec.COVER_CELLS.items():
        if key in cover:
            cv[cell] = cover[key]

    # Pipeline's own operating-profit numbers, for the formula self-check
    ck = wb["Checks"]
    ck[spec.RECON_CELLS["pipeline_op_month"]] = expected_op[0]
    ck[spec.RECON_CELLS["pipeline_op_ytd"]] = expected_op[1]
    write_checks(ck, checks)

    wb.calculation.fullCalcOnLoad = True         # Excel recalculates when the file is opened
    return wb                                    # caller adds Forecast/Dashboard, then saves


def write_checks(ws, checks):
    for r in range(spec.CHECKS_FIRST_ROW, spec.CHECKS_FIRST_ROW + 40):
        for c in range(1, 4):
            ws.cell(row=r, column=c).value = None
    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 80
    for i, chk in enumerate(checks):
        r = spec.CHECKS_FIRST_ROW + i
        for c, v in enumerate([chk.name, chk.status, chk.detail], start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = Font(name="Arial", size=10, bold=(c == 2))
            cell.alignment = Alignment(wrap_text=(c == 3), vertical="top",
                                       horizontal="center" if c == 2 else "left")
        ws.row_dimensions[r].height = 15 * max(1, -(-len(chk.detail) // 88))


def update_after_recalc(wb, out_path: Path, checks, status: str):
    """Writes the final checks into the SAME workbook object and saves again.
    (Re-opening the file with openpyxl would silently drop the dashboard charts.)"""
    write_checks(wb["Checks"], checks)
    wb["Cover"][spec.COVER_CELLS["validation_status"]] = status
    wb.calculation.fullCalcOnLoad = True
    wb.save(out_path)
