"""DELIVER layer - place the file and keep a run history.

Pilot (Mac): saves to output/ and optionally opens it.
Production options (swap in later):
  - Windows + Outlook: win32com.client.Dispatch("Outlook.Application") -> mail.Attachments.Add(...)
  - SharePoint / OneDrive: save into the synced folder, or Office365-REST-Python-Client
  - Power Automate: drop the file in a watched folder and let a flow email / post it to Teams
"""
import json
import platform
import shutil
import subprocess
from datetime import datetime
from pathlib import Path


def deliver(path: Path, status: str, settings: dict, root: Path) -> Path:
    out_dir = root / settings["output_dir"]
    if status == "FAIL":
        dest = out_dir / "failed" / path.name.replace(".xlsx", "_FAILED.xlsx")
    else:
        dest = out_dir / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), dest)

    d = settings.get("delivery", {})
    if status != "FAIL" and d.get("email_to"):
        print(f"  [email] would send {dest.name} to {d['email_to']} (not enabled in pilot)")
    if d.get("open_after_run"):
        open_file(dest)
    return dest


def open_file(path: Path):
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["open", str(path)], check=False)
        elif system == "Windows":
            import os
            os.startfile(str(path))  # noqa: S606 - opens in Excel
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except Exception:  # noqa: BLE001 - opening the file is a convenience, never fail the run
        pass


def log_run(root: Path, settings: dict, record: dict):
    log_dir = root / settings["log_dir"]
    log_dir.mkdir(parents=True, exist_ok=True)
    record = {"run_at": datetime.now().isoformat(timespec="seconds"), **record}
    with open(log_dir / "run_history.jsonl", "a") as f:
        f.write(json.dumps(record) + "\n")
