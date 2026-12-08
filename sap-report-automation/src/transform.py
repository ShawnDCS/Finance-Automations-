"""TRANSFORM layer - clean SAP data and map it to report lines and departments."""
from pathlib import Path

import pandas as pd

from . import report_spec as spec


def load_mapping(path: Path):
    gl = pd.read_excel(path, sheet_name="GL_Mapping")
    gl["GL_From"] = gl["GL_From"].astype(int)
    gl["GL_To"] = gl["GL_To"].astype(int)
    cc = pd.read_excel(path, sheet_name="CostCentre_Mapping", dtype=str)
    return gl, cc


def clean_line_items(df: pd.DataFrame) -> pd.DataFrame:
    """SAP quirks: GL accounts have leading zeros, amounts are unsigned with a S/H flag."""
    df = df.copy()
    df["HKONT"] = df["HKONT"].astype(str).str.strip().astype(int)   # '0000400000' -> 400000
    df["MONAT"] = df["MONAT"].astype(int)
    df["GJAHR"] = df["GJAHR"].astype(int)
    df["KOSTL"] = df["KOSTL"].fillna("").astype(str).str.strip()
    df["DMBTR"] = pd.to_numeric(df["DMBTR"].astype(str).str.replace(",", ""), errors="raise")
    df["SIGNED"] = df["DMBTR"].where(df["SHKZG"] == "S", -df["DMBTR"])   # debit +, credit -
    return df


def clean_balances(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["HKONT"] = df["HKONT"].astype(str).str.strip().astype(int)
    df["MONAT"] = df["MONAT"].astype(int)
    df["BALANCE"] = pd.to_numeric(df["BALANCE"])
    return df


def map_pl(items: pd.DataFrame, gl_map: pd.DataFrame, cc_map: pd.DataFrame,
           pl_range) -> pd.DataFrame:
    """Keep P&L accounts only, attach report line / sign / department.
    Unmapped rows keep NaN so validation can report them (never silently dropped)."""
    lo, hi = pl_range
    pl = items[(items["HKONT"] >= lo) & (items["HKONT"] <= hi)].copy()

    def find_line(gl):
        hit = gl_map[(gl_map["GL_From"] <= gl) & (gl_map["GL_To"] >= gl)]
        if len(hit) == 1:
            return hit.iloc[0]["Report_Line"], int(hit.iloc[0]["Sign"])
        return (None, None) if hit.empty else ("__MULTIPLE__", None)

    lookup = {gl: find_line(gl) for gl in pl["HKONT"].unique()}
    pl["Report line"] = pl["HKONT"].map(lambda g: lookup[g][0])
    pl["Sign"] = pl["HKONT"].map(lambda g: lookup[g][1])
    pl = pl.merge(cc_map[["Cost_Centre", "Department"]], how="left",
                  left_on="KOSTL", right_on="Cost_Centre").drop(columns="Cost_Centre")
    pl["Amount"] = pl["SIGNED"] * pl["Sign"]
    return pl


def build_data_rows(mapped: pd.DataFrame) -> pd.DataFrame:
    """Rows for the template's hidden Data sheet (only fully-mapped rows)."""
    ok = mapped.dropna(subset=["Report line", "Department", "Amount"])
    ok = ok[ok["Report line"] != "__MULTIPLE__"]
    out = (ok.assign(Period=ok["GJAHR"] * 100 + ok["MONAT"])
             .groupby(["Period", "Department", "Report line", "HKONT", "KOSTL"], as_index=False)
             ["Amount"].sum())
    out["Amount"] = out["Amount"].round(2)
    out = out.rename(columns={"HKONT": "GL account", "KOSTL": "Cost centre"})
    return out[spec.DATA_HEADERS].sort_values(["Period", "Department", "Report line"])


def expected_operating_profit(data_rows: pd.DataFrame, period_key: int, fiscal_year: int):
    """Recompute operating profit in Python - compared later with the template's formulas."""
    month = data_rows[data_rows["Period"] == period_key]
    ytd = data_rows[(data_rows["Period"] <= period_key)
                    & (data_rows["Period"] >= fiscal_year * 100 + 1)]
    m = month.groupby("Report line")["Amount"].sum().to_dict()
    y = ytd.groupby("Report line")["Amount"].sum().to_dict()
    return round(spec.operating_profit(m), 2), round(spec.operating_profit(y), 2)
