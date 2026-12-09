"""FORECAST - a statistical baseline per report line, built from SAP actuals only.

Method per monthly series (picked by how much history exists):
  >= 24 months : Holt-Winters, additive seasonality (12 months), damped trend
  6-23 months  : Holt, damped trend (no seasonality)
  < 6 months   : run-rate (average of the last 3 months)
Smoothing parameters are chosen by a small grid search on one-step-ahead errors.
Range = 80% band from the model's one-step error, widening with the horizon.
Backtest = refit without the last 3 actual months and compare (MAPE).

This is a BASELINE that extends past patterns. It knows nothing about tenders, price changes,
launches or one-offs - it is a reference point next to finance's own forecast, not a replacement.
No extra libraries: plain Python + pandas, so it works the same inside the packaged app.
"""
import math
from dataclasses import dataclass, field

import pandas as pd

from . import report_spec as spec

SEASON = 12
Z80 = 1.2816
GRID_ALPHA = (0.1, 0.2, 0.35, 0.5, 0.7)
GRID_BETA = (0.01, 0.05, 0.15)
GRID_GAMMA = (0.05, 0.15, 0.3)
PHI = 0.95                      # trend damping


def _period_add(period: int, months: int) -> int:
    y, m = divmod(period, 100)
    idx = y * 12 + (m - 1) + months
    return (idx // 12) * 100 + idx % 12 + 1


def _hw(y, alpha, beta, gamma, seasonal):
    """Run the filter. Returns (one-step errors after warm-up, level, trend, seasonals)."""
    n = len(y)
    if seasonal:
        level = sum(y[:SEASON]) / SEASON
        trend = (sum(y[SEASON:2 * SEASON]) - sum(y[:SEASON])) / SEASON ** 2
        seas = [v - level for v in y[:SEASON]]
        start = SEASON
    else:
        level, trend, seas, start = y[0], (y[1] - y[0]) if n > 1 else 0.0, [0.0] * SEASON, 1
    errors = []
    for t in range(start, n):
        s = seas[t % SEASON] if seasonal else 0.0
        fc = level + PHI * trend + s
        errors.append(y[t] - fc)
        new_level = alpha * (y[t] - s) + (1 - alpha) * (level + PHI * trend)
        trend = beta * (new_level - level) + (1 - beta) * PHI * trend
        if seasonal:
            seas[t % SEASON] = gamma * (y[t] - new_level) + (1 - gamma) * s
        level = new_level
    return errors, level, trend, seas


def _fit_predict(y, horizon):
    """Fit the best model for the series and forecast `horizon` steps. Returns (points, rmse, method)."""
    n = len(y)
    if n < 6:
        rr = sum(y[-3:]) / len(y[-3:]) if n else 0.0
        resid = [v - rr for v in y[-3:]] if n else [0.0]
        rmse = math.sqrt(sum(r * r for r in resid) / len(resid))
        return [rr] * horizon, rmse, "Run-rate (avg last 3 months)"
    seasonal = n >= 2 * SEASON
    best = None
    for a in GRID_ALPHA:
        for b in GRID_BETA:
            for g in (GRID_GAMMA if seasonal else (0.0,)):
                errs, level, trend, seas = _hw(y, a, b, g, seasonal)
                sse = sum(e * e for e in errs)
                if best is None or sse < best[0]:
                    best = (sse, errs, level, trend, seas)
    _, errs, level, trend, seas = best
    pts, damp = [], 0.0
    for h in range(1, horizon + 1):
        damp += PHI ** h
        pts.append(level + damp * trend + (seas[(n + h - 1) % SEASON] if seasonal else 0.0))
    rmse = math.sqrt(sum(e * e for e in errs) / max(1, len(errs)))
    method = "Holt-Winters, seasonal + damped trend" if seasonal else "Holt, damped trend (no seasonality yet)"
    return pts, rmse, method


@dataclass
class ForecastResult:
    report_period: int                 # YYYYMM of the report
    history_months: int
    method: str
    actual: dict                       # line -> {period: value}   (data lines + calc/ratio rows)
    forecast: dict                     # line -> {period: value}   next 12 months
    kpi_low: dict = field(default_factory=dict)    # period -> value
    kpi_high: dict = field(default_factory=dict)
    backtest_mape: dict = field(default_factory=dict)   # label -> % (None if too short)
    prior_year: dict = field(default_factory=dict)      # line -> full prior-year value

    def rest_of_year(self, line):
        y = self.report_period // 100
        return sum(v for p, v in self.forecast.get(line, {}).items() if p // 100 == y)

    def next_12(self, line):
        return sum(self.forecast.get(line, {}).values())


def monthly_actuals(data_rows: pd.DataFrame) -> pd.DataFrame:
    """Data-sheet rows (any number of years) -> table: rows = period, columns = data lines."""
    t = data_rows.pivot_table(index="Period", columns="Report line", values="Amount",
                              aggfunc="sum", fill_value=0.0)
    for line in spec.DATA_LINES:
        if line not in t.columns:
            t[line] = 0.0
    first, last = int(t.index.min()), int(t.index.max())
    periods, p = [], first
    while p <= last:                   # fill gaps so every month exists
        periods.append(p)
        p = _period_add(p, 1)
    return t.reindex(periods, fill_value=0.0)[spec.DATA_LINES]


def build_forecast(history_rows: pd.DataFrame, report_period: int, horizon: int = 12) -> ForecastResult:
    """history_rows = Data-sheet style rows for prior years + the current year up to report_period."""
    act = monthly_actuals(history_rows)
    act = act[act.index <= report_period]
    periods = list(act.index)
    future = [_period_add(report_period, h) for h in range(1, horizon + 1)]

    actual = {line: dict(zip(periods, act[line].tolist())) for line in spec.DATA_LINES}
    forecast, method = {}, None
    for line in spec.DATA_LINES:
        pts, _, method = _fit_predict(act[line].tolist(), horizon)
        forecast[line] = dict(zip(future, pts))

    # calc / ratio rows from the data lines, month by month (same arithmetic as the template)
    def fill_derived(store, plist):
        for p in plist:
            vals = spec.evaluate({line: store[line][p] for line in spec.DATA_LINES})
            for _, label, kind, _ in spec.REPORT_ROWS:
                if kind in ("calc", "ratio"):
                    store.setdefault(label, {})[p] = vals[label]
    fill_derived(actual, periods)
    fill_derived(forecast, future)

    # KPI range: width from a model fitted to the KPI series itself
    kpi_hist = [actual[spec.KPI_LABEL][p] for p in periods]
    _, kpi_rmse, _ = _fit_predict(kpi_hist, horizon)
    res = ForecastResult(report_period, len(periods), method, actual, forecast)
    for h, p in enumerate(future, start=1):
        band = Z80 * kpi_rmse * math.sqrt(h)
        res.kpi_low[p] = forecast[spec.KPI_LABEL][p] - band
        res.kpi_high[p] = forecast[spec.KPI_LABEL][p] + band

    # prior full year, per line
    py = report_period // 100 - 1
    for line in actual:
        vals = [v for p, v in actual[line].items() if p // 100 == py]
        if len(vals) == 12 and line in spec.DATA_LINES + [r[1] for r in spec.REPORT_ROWS if r[2] == "calc"]:
            res.prior_year[line] = sum(vals)
    if all(line in res.prior_year for line in spec.DATA_LINES):
        py_vals = spec.evaluate({line: res.prior_year[line] for line in spec.DATA_LINES})
        for _, label, kind, _ in spec.REPORT_ROWS:
            if kind == "ratio":
                res.prior_year[label] = py_vals[label]

    # backtest: hold out the last 3 months
    top, kpi = spec.DATA_LINES[0], spec.KPI_LABEL
    if len(periods) >= 9:
        train, test = act.iloc[:-3], act.iloc[-3:]
        bt = {line: _fit_predict(train[line].tolist(), 3)[0] for line in spec.DATA_LINES}
        for label in (top, kpi):
            errs = []
            for i, p in enumerate(test.index):
                pred = spec.evaluate({line: bt[line][i] for line in spec.DATA_LINES})[label]
                real = spec.evaluate({line: test.loc[p, line] for line in spec.DATA_LINES})[label]
                if real:
                    errs.append(abs(pred - real) / abs(real))
            res.backtest_mape[label] = 100 * sum(errs) / len(errs) if errs else None
    return res
