"""EXTRACT layer - the only part of the pipeline that knows where SAP data comes from.

Every source returns the same standard DataFrames, so transform / validate / write
never change when you move from the mock to real SAP.

Standard line-item columns:
  BUKRS, GJAHR, MONAT, BELNR, BUZEI, BUDAT, HKONT, KOSTL, SHKZG, DMBTR, WAERS, SGTXT
Standard balance columns:
  BUKRS, GJAHR, MONAT, HKONT, BALANCE (signed: debit +, credit -), WAERS

Sources:
  FileExportSource  - reads SAP exports from a folder (the mock, or real exports someone
                      downloads / SAP drops on a share). Works today, on a Mac.
  RfcSource         - pyrfc against ECC / S/4HANA. Skeleton: needs an RFC user from IT.
  ODataSource       - S/4HANA OData / CDS view. Skeleton: needs a published service.
"""
from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

LINE_ITEM_COLUMNS = ["BUKRS", "GJAHR", "MONAT", "BELNR", "BUZEI", "BUDAT", "HKONT",
                     "KOSTL", "SHKZG", "DMBTR", "WAERS", "SGTXT"]
BALANCE_COLUMNS = ["BUKRS", "GJAHR", "MONAT", "HKONT", "BALANCE", "WAERS"]


class SapSource(ABC):
    @abstractmethod
    def get_line_items(self, company_code: str, year: int, period_to: int) -> pd.DataFrame:
        """G/L line items for periods 1..period_to of the fiscal year."""

    @abstractmethod
    def get_balances(self, company_code: str, year: int, period_to: int) -> pd.DataFrame:
        """G/L period balances - an independent control total for reconciliation."""

    @abstractmethod
    def describe(self) -> str:
        ...


def _standardise(df: pd.DataFrame, required: list, column_map: dict, what: str) -> pd.DataFrame:
    df = df.rename(columns=column_map)
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{what}: missing columns {missing}. "
                         f"Add them to source.column_map in settings.json. Got: {list(df.columns)}")
    return df[required].copy()


class FileExportSource(SapSource):
    """Reads CSV/XLSX exports. column_map lets you rename display-language headers
    (e.g. "G/L Account" -> "HKONT") when the export isn't in technical names."""

    def __init__(self, root: Path, cfg: dict):
        self.folder = root / cfg["folder"]
        self.items_pattern = cfg["line_items_file"]
        self.bal_pattern = cfg["balances_file"]
        self.column_map = cfg.get("column_map", {})

    def _read(self, name: str) -> pd.DataFrame:
        # Read each export once per run - a multi-company run filters the same file many times
        if not hasattr(self, "_cache"):
            self._cache = {}
        if name not in self._cache:
            path = self.folder / name
            if not path.exists():
                raise FileNotFoundError(f"SAP export not found: {path}")
            if path.suffix.lower() in (".xlsx", ".xls"):
                self._cache[name] = pd.read_excel(path, dtype=str)
            else:
                self._cache[name] = pd.read_csv(path, dtype=str, keep_default_na=False)
        return self._cache[name]

    def get_line_items(self, company_code, year, period_to):
        df = _standardise(self._read(self.items_pattern.format(year=year)),
                          LINE_ITEM_COLUMNS, self.column_map, "Line items")
        df = df[(df["BUKRS"] == company_code) & (df["GJAHR"].astype(int) == year)
                & (df["MONAT"].astype(int) <= period_to)]
        return df.reset_index(drop=True)

    def get_balances(self, company_code, year, period_to):
        df = _standardise(self._read(self.bal_pattern.format(year=year)),
                          BALANCE_COLUMNS, self.column_map, "Balances")
        df = df[(df["BUKRS"] == company_code) & (df["GJAHR"].astype(int) == year)
                & (df["MONAT"].astype(int) <= period_to)]
        return df.reset_index(drop=True)

    def describe(self):
        return f"File export ({self.folder.relative_to(self.folder.parents[1])})"


class RfcSource(SapSource):
    """SKELETON - pyrfc (SAP NetWeaver RFC SDK) against S/4HANA table ACDOCA.

    Needs: SAP NW RFC SDK installed, `pip install pyrfc`, and an RFC user from SAP Basis
    with read authorisation (S_RFC + S_TABU_DIS for ACDOCA). Not runnable on the Mac pilot.

    Notes for the real build:
    - RFC_READ_TABLE is fine for a pilot but has a 512-char row limit and is slow on ACDOCA;
      ask IT for a BAPI, a custom function module or a CDS view instead for production.
    - On ECC (no ACDOCA) read BKPF/BSEG or FAGLFLEXA instead; the field names differ.
    """

    # ACDOCA field -> standard column
    FIELD_MAP = {"RBUKRS": "BUKRS", "GJAHR": "GJAHR", "POPER": "MONAT", "BELNR": "BELNR",
                 "DOCLN": "BUZEI", "BUDAT": "BUDAT", "RACCT": "HKONT", "RCNTR": "KOSTL",
                 "DRCRK": "SHKZG", "HSL": "DMBTR", "RHCUR": "WAERS", "SGTXT": "SGTXT"}

    def __init__(self, conn_params: dict):
        from pyrfc import Connection  # imported lazily so the Mac pilot doesn't need it
        from .credentials import get_secret
        # settings.json holds ashost, sysnr, client, user - never the password
        self.conn = Connection(**conn_params, passwd=get_secret("sap_password"))

    def _read_table(self, table, fields, where):
        res = self.conn.call("RFC_READ_TABLE", QUERY_TABLE=table, DELIMITER="|",
                             FIELDS=[{"FIELDNAME": f} for f in fields],
                             OPTIONS=[{"TEXT": w} for w in where])
        rows = [r["WA"].split("|") for r in res["DATA"]]
        return pd.DataFrame(rows, columns=fields).apply(lambda s: s.str.strip())

    def get_line_items(self, company_code, year, period_to):
        df = self._read_table("ACDOCA", list(self.FIELD_MAP),
                              [f"RLDNR = '0L' AND RBUKRS = '{company_code}' ",
                               f"AND GJAHR = '{year}' AND POPER <= '{period_to:03d}'"])
        df = df.rename(columns=self.FIELD_MAP)
        df["DMBTR"] = df["DMBTR"].astype(float).abs().astype(str)  # HSL is signed in ACDOCA
        df["MONAT"] = df["MONAT"].astype(int).map("{:02d}".format)
        return df[LINE_ITEM_COLUMNS]

    def get_balances(self, company_code, year, period_to):
        raise NotImplementedError(
            "Use BAPI_GL_GETGLACCPERIODBALANCES per account, or table ACDOCT / FAGLFLEXT, "
            "aggregated to BUKRS/GJAHR/MONAT/HKONT.")

    def describe(self):
        return "SAP RFC (ACDOCA)"


class ODataSource(SapSource):
    """SKELETON - S/4HANA OData, e.g. a CDS view such as C_GLLineItems / I_GLAccountLineItem
    published by IT. Use requests + basic auth or OAuth; page with $top/$skip."""

    def __init__(self, base_url: str, auth):
        self.base_url, self.auth = base_url, auth

    def get_line_items(self, company_code, year, period_to):
        raise NotImplementedError("Map the CDS view fields to LINE_ITEM_COLUMNS here.")

    def get_balances(self, company_code, year, period_to):
        raise NotImplementedError

    def describe(self):
        return f"SAP OData: {self.base_url}"


def get_source(root: Path, settings: dict) -> SapSource:
    cfg = settings["source"]
    if cfg["type"] == "file_export":
        return FileExportSource(root, cfg)
    if cfg["type"] == "rfc":
        return RfcSource(cfg["connection"])
    if cfg["type"] == "odata":
        return ODataSource(cfg["base_url"], cfg.get("auth"))
    raise ValueError(f"Unknown source type: {cfg['type']}")
