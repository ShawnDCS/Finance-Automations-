"""Logic behind the desktop app - no GUI code here, so it can be tested on its own.

  * find report packs (config/**/settings.json)
  * build the run arguments from the form
  * run the pipeline in a background thread, streaming log lines to the window
  * create demo data (mock SAP) without a terminal
"""
import importlib
import json
import logging
import queue
import sys
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import run_report

PREFS_FILE = Path.home() / ".finance_report_automation.json"


@dataclass
class ReportPack:
    label: str
    settings_path: Path        # absolute
    settings: dict

    @property
    def companies(self):
        return list(run_report.companies_from(self.settings))

    @property
    def spec(self):
        return self.settings.get("report_spec", "basic")

    def resolve(self, root: Path, key: str) -> Path:
        value = self.settings["source"]["folder"] if key == "source" else self.settings[key]
        p = Path(value)
        return p if p.is_absolute() else root / p


def find_packs(root: Path) -> list:
    packs = []
    for p in sorted((root / "config").rglob("settings.json")):
        try:
            s = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        name = s.get("group_name") or s.get("entity_name") or s.get("report_name", p.parent.name)
        label = f"{s.get('report_spec', 'basic').title()} - {name}"
        packs.append(ReportPack(label, p, s))
    return packs


def previous_month() -> str:
    t = date.today()
    return f"{t.year - 1}-12" if t.month == 1 else f"{t.year}-{t.month - 1:02d}"


def demo_data_missing(root: Path, pack: ReportPack, year: int) -> bool:
    folder = pack.resolve(root, "source")
    return not (folder / pack.settings["source"]["line_items_file"].format(year=year)).exists()


def load_prefs() -> dict:
    try:
        return json.loads(PREFS_FILE.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def save_prefs(prefs: dict):
    try:
        PREFS_FILE.write_text(json.dumps(prefs, indent=2))
    except OSError:
        pass


class QueueHandler(logging.Handler):
    def __init__(self, q):
        super().__init__()
        self.q = q
        self.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%H:%M:%S"))

    def emit(self, record):
        self.q.put(("log", self.format(record)))


def run_in_background(root: Path, argv: list, q: queue.Queue) -> threading.Thread:
    """Runs run_report.main(argv) in a thread. Puts ('log', line) items while running and
    ('done', exit_code, results, crashed) at the end."""
    def work():
        run_report.ROOT = root
        log = logging.getLogger("pipeline")
        handler = QueueHandler(q)
        log.addHandler(handler)
        try:
            code = run_report.main(argv)
        except SystemExit as e:                 # argparse errors
            code = e.code if isinstance(e.code, int) else 2
        except Exception as e:  # noqa: BLE001
            q.put(("log", f"ERROR: {e}"))
            code = 2
        finally:
            log.removeHandler(handler)
        q.put(("done", code, list(run_report.LAST_RUN["results"]),
               list(run_report.LAST_RUN["crashed"])))
    run_report.LAST_RUN.update(results=[], crashed=[])
    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t


def build_argv(pack: ReportPack, company: str, period: str, source_folder: str,
               output_dir: str, open_after: bool) -> list:
    argv = ["--settings", str(pack.settings_path), "--period", period.strip(),
            "--company", company]
    if source_folder:
        argv += ["--source-folder", source_folder]
    if output_dir:
        argv += ["--output-dir", output_dir]
    if open_after:
        argv.append("--open")
    return argv


def create_demo_data(root: Path, spec: str, inject_errors: bool, q: queue.Queue) -> threading.Thread:
    """Same as `python setup_demo.py [--scenario pharma] [--inject-errors]`, without a terminal."""
    def work():
        import contextlib
        import io
        buf = io.StringIO()
        try:
            for sub in ("tools", "mock_sap"):
                if str(root / sub) not in sys.path:
                    sys.path.insert(0, str(root / sub))
            with contextlib.redirect_stdout(buf):
                importlib.import_module("make_template").build(spec)
                importlib.import_module("make_mapping").build(spec if spec in ("pharma", "group") else "basic")
                if spec == "group":          # 20 years, ~4.5M line items: about 40 seconds
                    importlib.import_module("generate_group_data").generate(inject_errors=inject_errors)
                else:
                    gen = importlib.import_module(
                        "generate_pharma_data" if spec == "pharma" else "generate_mock_data")
                    gen.generate_all(2026, 11, inject_errors)
            for line in buf.getvalue().splitlines():
                q.put(("log", line))
            code = 0
        except Exception as e:  # noqa: BLE001
            q.put(("log", f"ERROR creating demo data: {e}"))
            code = 2
        q.put(("demo_done", code))
    t = threading.Thread(target=work, daemon=True)
    t.start()
    return t
