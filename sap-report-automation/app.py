"""Finance Report Automation - desktop app (Tkinter).

Run from source:      python app.py
Build the Mac app:    ./build_mac.sh   ->  "Finance Report Automation.app"
Build a Windows exe:  build_windows.bat (later)

All logic lives in app_core.py / run_report.py; this file is only the window.
"""
import queue
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import app_core as core
import run_report
from src.deliver import open_file

APP_NAME = "Finance Report Automation"
STATUS_TEXT = {"PASS": "PASS", "WARN": "PASS (warning)", "FAIL": "FAILED - see Checks sheet"}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME}  v{run_report.__version__}")
        self.geometry("980x720")
        self.minsize(820, 560)
        self.q = queue.Queue()
        self.busy = False
        self.prefs = core.load_prefs()
        self.packs = []
        self.results = []

        self.root_var = tk.StringVar(value=self.prefs.get("project_folder", str(run_report.ROOT)))
        self.pack_var = tk.StringVar()
        self.company_var = tk.StringVar()
        self.period_var = tk.StringVar(value=core.previous_month())
        self.source_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.open_var = tk.BooleanVar(value=self.prefs.get("open_after", False))
        self.errors_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Ready.")

        self._build()
        self.load_packs(select=self.prefs.get("pack"))
        self.after(100, self.poll)

    # ------------------------------------------------------------------ layout
    def _build(self):
        pad = {"padx": 8, "pady": 4}
        form = ttk.LabelFrame(self, text="Report")
        form.pack(fill="x", padx=12, pady=(12, 6))
        form.columnconfigure(1, weight=1)

        def row(r, label, widget, button=None):
            ttk.Label(form, text=label).grid(row=r, column=0, sticky="w", **pad)
            widget.grid(row=r, column=1, sticky="ew", **pad)
            if button:
                button.grid(row=r, column=2, sticky="w", **pad)

        row(0, "Project folder", ttk.Entry(form, textvariable=self.root_var),
            ttk.Button(form, text="Browse…", command=self.pick_root))
        self.pack_box = ttk.Combobox(form, textvariable=self.pack_var, state="readonly")
        self.pack_box.bind("<<ComboboxSelected>>", lambda e: self.on_pack())
        row(1, "Report type", self.pack_box)
        self.company_box = ttk.Combobox(form, textvariable=self.company_var, state="readonly", width=12)
        row(2, "Company", self.company_box)
        row(3, "Period (YYYY-MM)", ttk.Entry(form, textvariable=self.period_var, width=12))
        row(4, "SAP data folder", ttk.Entry(form, textvariable=self.source_var),
            ttk.Button(form, text="Browse…", command=lambda: self.pick_dir(self.source_var)))
        row(5, "Save reports to", ttk.Entry(form, textvariable=self.output_var),
            ttk.Button(form, text="Browse…", command=lambda: self.pick_dir(self.output_var)))
        for r in (2, 3):     # keep short fields short
            form.grid_slaves(row=r, column=1)[0].grid_configure(sticky="w")

        actions = ttk.Frame(self)
        actions.pack(fill="x", padx=12, pady=6)
        self.run_btn = ttk.Button(actions, text="Run report", command=self.run)
        self.run_btn.pack(side="left")
        ttk.Checkbutton(actions, text="Open reports when done", variable=self.open_var).pack(side="left", padx=12)
        ttk.Button(actions, text="Open output folder", command=self.open_output).pack(side="left")
        demo = ttk.Frame(actions)
        demo.pack(side="right")
        self.demo_btn = ttk.Button(demo, text="Create demo data", command=self.make_demo)
        self.demo_btn.pack(side="right")
        ttk.Checkbutton(demo, text="with planted errors", variable=self.errors_var).pack(side="right", padx=6)

        res = ttk.LabelFrame(self, text="Results (double-click to open)")
        res.pack(fill="x", padx=12, pady=6)
        cols = ("company", "currency", "status", "kpi", "file")
        self.tree = ttk.Treeview(res, columns=cols, show="headings", height=6)
        for c, text, w, anchor in (("company", "Company", 80, "w"), ("currency", "Cur", 50, "w"),
                                   ("status", "Result", 190, "w"), ("kpi", "Operating profit (month)", 190, "e"),
                                   ("file", "File", 380, "w")):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=w, anchor=anchor, stretch=(c == "file"))
        self.tree.tag_configure("FAIL", foreground="#B00020")
        self.tree.tag_configure("PASS", foreground="#1B5E20")
        self.tree.tag_configure("WARN", foreground="#8A5A00")
        self.tree.bind("<Double-1>", self.open_selected)
        self.tree.pack(fill="x", padx=6, pady=6)

        logf = ttk.LabelFrame(self, text="Log")
        logf.pack(fill="both", expand=True, padx=12, pady=(6, 6))
        self.log = ScrolledText(logf, height=12, font=("Menlo", 11), state="disabled", wrap="none")
        self.log.pack(fill="both", expand=True, padx=6, pady=6)

        ttk.Label(self, textvariable=self.status_var, anchor="w").pack(fill="x", padx=14, pady=(0, 10))

    # ------------------------------------------------------------------ helpers
    def root(self) -> Path:
        return Path(self.root_var.get()).expanduser()

    def pack(self):
        return next((p for p in self.packs if p.label == self.pack_var.get()), None)

    def write_log(self, line):
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def set_busy(self, busy, text):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.run_btn.configure(state=state)
        self.demo_btn.configure(state=state)
        self.status_var.set(text)
        self.configure(cursor="watch" if busy else "")

    def load_packs(self, select=None):
        root = self.root()
        self.packs = core.find_packs(root) if (root / "config").is_dir() else []
        self.pack_box["values"] = [p.label for p in self.packs]
        if not self.packs:
            self.status_var.set("No report packs found - choose the project folder (the one with config/ inside).")
            return
        labels = [p.label for p in self.packs]
        self.pack_var.set(select if select in labels else labels[0])
        self.on_pack()

    def on_pack(self):
        pack, root = self.pack(), self.root()
        if not pack:
            return
        comps = pack.companies + (["ALL"] if len(pack.companies) > 1 else [])
        self.company_box["values"] = comps
        saved = self.prefs.get("company")
        self.company_var.set(saved if saved in comps else ("ALL" if "ALL" in comps else comps[0]))
        self.source_var.set(str(pack.resolve(root, "source")))
        self.output_var.set(str(pack.resolve(root, "output_dir")))

    def pick_root(self):
        d = filedialog.askdirectory(title="Choose the project folder (contains config/)",
                                    initialdir=self.root_var.get())
        if d:
            self.root_var.set(d)
            self.load_packs()

    def pick_dir(self, var):
        d = filedialog.askdirectory(initialdir=var.get() or str(self.root()))
        if d:
            var.set(d)

    def open_output(self):
        p = Path(self.output_var.get())
        p.mkdir(parents=True, exist_ok=True)
        open_file(p)

    def open_selected(self, _event=None):
        sel = self.tree.selection()
        if sel:
            path = self.tree.item(sel[0], "values")[-1]
            if Path(path).exists():
                open_file(Path(path))

    # ------------------------------------------------------------------ actions
    def run(self):
        pack, root = self.pack(), self.root()
        period = self.period_var.get().strip()
        if not pack:
            return messagebox.showwarning(APP_NAME, "Choose a report type first.")
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", period):
            return messagebox.showwarning(APP_NAME, "Period must be YYYY-MM, for example 2026-11.")
        year = int(period[:4])
        data_file = Path(self.source_var.get()) / pack.settings["source"]["line_items_file"].format(year=year)
        if not data_file.exists():
            if messagebox.askyesno(APP_NAME, f"No SAP data found:\n{data_file}\n\n"
                                   "Create demo data now? (about 5 seconds)"):
                self.make_demo(then_run=True)
            return
        self.prefs.update(project_folder=str(root), pack=pack.label, company=self.company_var.get(),
                          open_after=self.open_var.get())
        core.save_prefs(self.prefs)
        self.tree.delete(*self.tree.get_children())
        self.write_log(f"\n----- Running {pack.label} | {self.company_var.get()} | {period} -----")
        argv = core.build_argv(pack, self.company_var.get(), period, self.source_var.get(),
                               self.output_var.get(), self.open_var.get())
        self.set_busy(True, "Running… (the formula self-check takes a few seconds per company)")
        core.run_in_background(root, argv, self.q)

    def make_demo(self, then_run=False):
        pack = self.pack()
        if not pack:
            return
        self._run_after_demo = then_run
        self.write_log(f"\n----- Creating demo data ({pack.spec}"
                       f"{', with planted errors' if self.errors_var.get() else ''}) -----")
        self.set_busy(True, "Creating demo data…")
        core.create_demo_data(self.root(), pack.spec, self.errors_var.get(), self.q)

    def poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "log":
                    self.write_log(item[1])
                elif kind == "demo_done":
                    self.set_busy(False, "Demo data ready." if item[1] == 0 else "Demo data failed - see log.")
                    self.load_packs(select=self.pack_var.get())
                    if item[1] == 0 and getattr(self, "_run_after_demo", False):
                        self._run_after_demo = False
                        self.run()
                elif kind == "done":
                    self.show_results(*item[1:])
        except queue.Empty:
            pass
        self.after(100, self.poll)

    def show_results(self, code, results, crashed):
        for r in results:
            self.tree.insert("", "end", tags=(r["status"],), values=(
                r["company"], r["currency"], STATUS_TEXT.get(r["status"], r["status"]),
                f"{r['kpi_month']:,.0f}", str(r["path"])))
        for cc in crashed:
            self.tree.insert("", "end", tags=("FAIL",), values=(cc, "", "ERROR - see log", "", ""))
        n_ok = sum(r["status"] != "FAIL" for r in results)
        n_fail = len(results) - n_ok + len(crashed)
        msg = {0: f"Done: {n_ok} report(s) delivered.",
               1: f"{n_fail} report(s) held back by checks, {n_ok} delivered. Open the failed file's Checks sheet.",
               }.get(code, f"Error - {n_fail} company run(s) did not complete. See the log.")
        self.set_busy(False, msg)


if __name__ == "__main__":
    App().mainloop()
