"""One-shot Holdout evaluator (2024-01-01 -> 2026-12-24 UTC) for Frozen v2.0.

Safety gate:
- Refuses to load Holdout data or execute unless ``--confirm-unlock-holdout`` is
  explicitly passed on the CLI (exits with code 2).
- Does NOT modify ``src/data_utils.py``, ``src/backtest.py``, ``src/risk_manager.py``,
  or ``src/strategy_trend_v2.py``.
- Follows ``docs/01-hypotheses/08-v2-freeze-and-holdout-criteria.md`` verbatim
  (pre-Holdout freeze commit ``4b57366``).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    from .backtest import (
        BacktestConfig,
        H1_MULTIYEAR_PATH,
        RESULTS_DIR,
        run_backtest,
        sanitize_spread_causal,
    )
    from .data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from .evaluate_v2_is import (
        DEFAULT_MAX_SPREAD_ATR_RATIO,
        DEFAULT_SLIPPAGE_POINTS,
        SLIPPAGE_STRESS_LEVELS,
        _session_daily_equity,
        _year_daily_metrics,
    )
    from .evaluate_v2_phase3c import (
        CLEAN_EQUITY,
        CLEAN_RISK_PCT,
        _capital_table,
        _enrich_daily_metrics,
        _replay_combined_daily,
        _session_date,
        _weighted_trade_metrics,
    )
    from .regime_v2 import build_pooled_v2_dataset
    from .risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig, calculate_lot_size
    from .strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )
except ImportError:
    from backtest import (
        BacktestConfig,
        H1_MULTIYEAR_PATH,
        RESULTS_DIR,
        run_backtest,
        sanitize_spread_causal,
    )
    from data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from evaluate_v2_is import (
        DEFAULT_MAX_SPREAD_ATR_RATIO,
        DEFAULT_SLIPPAGE_POINTS,
        SLIPPAGE_STRESS_LEVELS,
        _session_daily_equity,
        _year_daily_metrics,
    )
    from evaluate_v2_phase3c import (
        CLEAN_EQUITY,
        CLEAN_RISK_PCT,
        _capital_table,
        _enrich_daily_metrics,
        _replay_combined_daily,
        _session_date,
        _weighted_trade_metrics,
    )
    from regime_v2 import build_pooled_v2_dataset
    from risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig, calculate_lot_size
    from strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PRE_HOLDOUT_FREEZE_COMMIT = "4b57366"
HOLDOUT_BOUNDARY_UTC = pd.Timestamp("2024-01-01T00:00:00+00:00")
EMBARGO_BARS_H1 = 48
SMALL_EQUITY = 10_000.0
H2_2026_START = pd.Timestamp("2026-07-01T00:00:00+00:00")
H2_2026_END = pd.Timestamp("2026-12-24T23:59:59+00:00")


def _load_full_h1_multiyear(path: Path = H1_MULTIYEAR_PATH) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Dataset multi-tahun H1 tidak ditemukan: {path}")
    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)


def _asym_weights(df_trades: pd.DataFrame) -> np.ndarray:
    return np.where(df_trades["direction"].to_numpy(dtype=int) == 1, 1.0, 0.5).astype(float)


def _subwindow_daily_metrics(
    daily_eq: pd.Series,
    start_ts: pd.Timestamp,
    end_ts: pd.Timestamp,
) -> dict[str, float]:
    sub = daily_eq.loc[(daily_eq.index >= start_ts) & (daily_eq.index <= end_ts)]
    if len(sub) < 2:
        return {"return_pct": 0.0, "sharpe_daily_252": 0.0, "max_dd_pct": 0.0}
    ret = (float(sub.iloc[-1]) / float(sub.iloc[0])) - 1.0
    rets = sub.pct_change().dropna()
    std = float(rets.std(ddof=1)) if len(rets) > 1 else 0.0
    shp = (float(rets.mean()) / std) * math.sqrt(252.0) if std > 0 else 0.0
    dd = abs(float(((sub - sub.cummax()) / sub.cummax()).min()))
    return {
        "return_pct": round(ret * 100.0, 2),
        "sharpe_daily_252": round(shp, 3),
        "max_dd_pct": round(dd * 100.0, 2),
    }


def _skip_min_lot_by_year(
    df: pd.DataFrame,
    sig_df: pd.DataFrame,
    res: dict[str, Any],
    cfg: BacktestConfig,
) -> dict[str, int]:
    """Reconstruct exact per-year ``skipped_min_lot`` counts without altering ``backtest.py``."""
    spreads = sanitize_spread_causal(df["spread"], cfg.spread_fallback_points).to_numpy(dtype=float)
    sig_arr = sig_df["signal"].to_numpy(dtype=int)
    sl_arr = sig_df["sl_distance"].to_numpy(dtype=float)
    atr_arr = sig_df["atr14"].to_numpy(dtype=float) if "atr14" in sig_df.columns else None
    times = pd.to_datetime(df["time"], utc=True)
    eq = res["equity_curve"].to_numpy(dtype=float)

    # Mark bars occupied by an active trade or exit bar (single-position blocking rule).
    occupied = np.zeros(len(df), dtype=bool)
    time_to_idx = {ts: idx for idx, ts in enumerate(times)}
    for t in res["trades"]:
        i_in = time_to_idx.get(pd.Timestamp(t.entry_time))
        i_out = time_to_idx.get(pd.Timestamp(t.exit_time))
        if i_in is not None and i_out is not None:
            occupied[i_in : i_out + 1] = True

    counts: dict[str, int] = {}
    for i in range(1, len(df)):
        if occupied[i]:
            continue
        prev_sig = int(sig_arr[i - 1])
        if prev_sig == 0:
            continue
        bar_time = times.iloc[i]
        bar_hour = int(bar_time.hour)
        if bar_hour in cfg.blocked_hours_utc or bar_hour not in cfg.allowed_hours_utc:
            continue
        if cfg.max_spread_atr_ratio is not None and atr_arr is not None:
            prev_atr = float(atr_arr[i - 1])
            if (not math.isfinite(prev_atr) or prev_atr <= 0) or (
                (spreads[i] * EXNESS_XAUUSDM_SPEC.point) / prev_atr > cfg.max_spread_atr_ratio
            ):
                continue
        sl_dist = float(sl_arr[i - 1])
        eq_prev = float(eq[i - 1])
        if (not math.isfinite(sl_dist) or sl_dist <= 0) or (
            calculate_lot_size(eq_prev, sl_dist, EXNESS_XAUUSDM_SPEC, cfg.risk.risk_per_trade_pct) <= 0.0
        ):
            y_key = str(int(bar_time.year))
            counts[y_key] = counts.get(y_key, 0) + 1
    return counts


def _direction_summary(pool: pd.DataFrame, weights: np.ndarray) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for label, d_val in (("long", 1), ("short", -1)):
        mask = pool["direction"].to_numpy(dtype=int) == d_val
        sub = pool.loc[mask]
        w_sub = weights[mask]
        tm = _weighted_trade_metrics(sub, w_sub)
        if len(sub):
            r_raw = sub["r_multiple"].to_numpy(dtype=float)
            tm["expectancy_r_raw"] = round(float(r_raw.mean()), 3)
            tm["max_r_raw"] = round(float(r_raw.max()), 3)
            tm["worst_r_raw"] = round(float(r_raw.min()), 3)
        out[label] = tm
    return out


def _tail_and_hold_stats(trades_df: pd.DataFrame) -> dict[str, Any]:
    if trades_df.empty:
        return {
            "median_r_raw": 0.0,
            "p90_r_raw": 0.0,
            "max_r_raw": 0.0,
            "worst_r_raw": 0.0,
            "avg_hold_days": 0.0,
            "exit_reasons": {},
            "sl_gap_count": 0,
            "trail_gap_count": 0,
            "tp_gap_count": 0,
        }
    r_arr = trades_df["r_multiple"].to_numpy(dtype=float)
    hold_days = (
        pd.to_datetime(trades_df["exit_time"], utc=True) - pd.to_datetime(trades_df["entry_time"], utc=True)
    ).dt.total_seconds() / 86_400.0
    reasons = trades_df["exit_reason"].value_counts().to_dict()
    reasons = {str(k): int(v) for k, v in reasons.items()}
    return {
        "median_r_raw": round(float(np.median(r_arr)), 3),
        "p90_r_raw": round(float(np.percentile(r_arr, 90)), 3),
        "max_r_raw": round(float(r_arr.max()), 3),
        "worst_r_raw": round(float(r_arr.min()), 3),
        "avg_hold_days": round(float(hold_days.mean()), 2),
        "exit_reasons": reasons,
        "sl_gap_count": int(reasons.get("SL_GAP", 0)),
        "trail_gap_count": int(reasons.get("TRAIL_GAP", 0)),
        "tp_gap_count": int(reasons.get("TP_GAP", 0)),
    }


def _run_holdout_profile(
    df_h4_ho: pd.DataFrame,
    sig_h4_ho: pd.DataFrame,
    df_d1_ho: pd.DataFrame,
    sig_d1_ho: pd.DataFrame,
    initial_equity: float,
    risk_pct: float,
    slippage_points: float,
) -> dict[str, Any]:
    h4_params = H4ChandelierParams()
    cfg_a = BacktestConfig(
        initial_equity=initial_equity,
        extra_cost_points=0,
        risk=RiskConfig(risk_per_trade_pct=risk_pct, max_daily_loss_pct=0.020, max_spread_points=100_000),
        allowed_hours_utc=h4_params.allowed_hours_utc,
        blocked_hours_utc=h4_params.blocked_hours_utc,
        friday_flat_enabled=False,
        slippage_points=slippage_points,
        commission_per_lot=0.0,
        max_spread_atr_ratio=DEFAULT_MAX_SPREAD_ATR_RATIO,
        trailing_atr_mult=h4_params.trailing_atr_mult,
    )
    cfg_b = BacktestConfig(
        initial_equity=initial_equity,
        extra_cost_points=0,
        risk=RiskConfig(risk_per_trade_pct=risk_pct, max_daily_loss_pct=0.020, max_spread_points=100_000),
        allowed_hours_utc=tuple(range(24)),
        blocked_hours_utc=(),
        friday_flat_enabled=False,
        slippage_points=slippage_points,
        commission_per_lot=0.0,
        max_spread_atr_ratio=DEFAULT_MAX_SPREAD_ATR_RATIO,
        trailing_atr_mult=None,
    )

    ra = run_backtest(df_h4_ho, sig_h4_ho, EXNESS_XAUUSDM_SPEC, cfg_a)
    rb = run_backtest(df_d1_ho, sig_d1_ho, EXNESS_XAUUSDM_SPEC, cfg_b)

    da = _session_daily_equity(ra["equity_curve"], ra["times"], DEFAULT_D1_SESSION_OFFSET_HOURS)
    db = pd.Series(rb["equity_curve"].to_numpy(dtype=float), index=pd.DatetimeIndex(rb["times"]))
    dbh = pd.Series(rb["buy_and_hold_curve"].to_numpy(dtype=float), index=pd.DatetimeIndex(rb["times"]))
    aligned = pd.DataFrame({"a": da, "b": db, "bh": dbh}).dropna()
    session_index = pd.DatetimeIndex(aligned.index)

    ret_a = aligned["a"].pct_change().dropna()
    ret_b = aligned["b"].pct_change().dropna()
    mtm_comb = pd.Series(
        [initial_equity] + list(initial_equity * (1.0 + 0.5 * ret_a + 0.5 * ret_b).cumprod()),
        index=session_index,
    )

    pool = build_pooled_v2_dataset(
        df_h4_ho,
        df_d1_ho,
        ra,
        rb,
        spec=EXNESS_XAUUSDM_SPEC,
        initial_equity=initial_equity,
    )
    w_sym = np.ones(len(pool), dtype=float)
    w_asy = _asym_weights(pool)

    eq_a_sym, eq_b_sym, eq_comb_sym = _replay_combined_daily(pool, w_sym, session_index, initial_equity)
    eq_a_asy, eq_b_asy, eq_comb_asy = _replay_combined_daily(pool, w_asy, session_index, initial_equity)

    mtm_sym_dm = _enrich_daily_metrics(mtm_comb)
    rep_sym_dm = _enrich_daily_metrics(eq_comb_sym)
    rep_asy_dm = _enrich_daily_metrics(eq_comb_asy)

    h4_skip_yr = _skip_min_lot_by_year(df_h4_ho, sig_h4_ho, ra, cfg_a)
    d1_skip_yr = _skip_min_lot_by_year(df_d1_ho, sig_d1_ho, rb, cfg_b)

    h4_mask = (pool["sleeve"] == "h4").to_numpy()
    d1_mask = (pool["sleeve"] == "d1").to_numpy()

    return {
        "initial_equity": initial_equity,
        "risk_per_trade_pct": risk_pct,
        "slippage_points_per_side": slippage_points,
        "daily_correlation_h4_d1": round(float(ret_a.corr(ret_b)), 4),
        "replay_vs_mtm_sym_check": {
            "mtm_sym_return_pct": mtm_sym_dm["total_return_pct"],
            "replay_sym_return_pct": rep_sym_dm["total_return_pct"],
            "diff_pct_pts": round(rep_sym_dm["total_return_pct"] - mtm_sym_dm["total_return_pct"], 2),
        },
        "frozen_v2_asym_50_50": {
            "daily_metrics": rep_asy_dm,
            "trades": _weighted_trade_metrics(pool, w_asy),
            "tail_and_hold": _tail_and_hold_stats(pool),
            "direction": _direction_summary(pool, w_asy),
            "daily_breaker_trips_total": int(
                ra["metrics"]["daily_breaker_trips"] + rb["metrics"]["daily_breaker_trips"]
            ),
            "skipped_min_lot_total": int(ra["metrics"]["skipped_min_lot"] + rb["metrics"]["skipped_min_lot"]),
        },
        "symmetric_50_50_replay": {
            "daily_metrics": rep_sym_dm,
            "trades": _weighted_trade_metrics(pool, w_sym),
            "direction": _direction_summary(pool, w_sym),
        },
        "symmetric_50_50_mtm_native": {
            "daily_metrics": mtm_sym_dm,
        },
        "v2a_h4": {
            "native_metrics": ra["metrics"],
            "daily_sym_native": _enrich_daily_metrics(aligned["a"]),
            "daily_sym_replay": _enrich_daily_metrics(eq_a_sym),
            "daily_asym_replay": _enrich_daily_metrics(eq_a_asy),
            "trades_asym": _weighted_trade_metrics(pool.loc[h4_mask], w_asy[h4_mask]),
            "skipped_min_lot_by_year": h4_skip_yr,
        },
        "v2b_d1": {
            "native_metrics": rb["metrics"],
            "daily_sym_native": _enrich_daily_metrics(aligned["b"]),
            "daily_sym_replay": _enrich_daily_metrics(eq_b_sym),
            "daily_asym_replay": _enrich_daily_metrics(eq_b_asy),
            "trades_asym": _weighted_trade_metrics(pool.loc[d1_mask], w_asy[d1_mask]),
            "skipped_min_lot_by_year": d1_skip_yr,
        },
        "buy_and_hold": {
            "daily_metrics": _enrich_daily_metrics(aligned["bh"]),
        },
        "_pool": pool,
        "_w_asy": w_asy,
        "_w_sym": w_sym,
        "_curves": {
            "comb_asy": eq_comb_asy,
            "comb_sym": eq_comb_sym,
            "comb_sym_mtm": mtm_comb,
            "h4_asy": eq_a_asy,
            "d1_asy": eq_b_asy,
            "bh": aligned["bh"],
        },
    }


def _evaluate_criteria(primary: dict[str, Any]) -> dict[str, Any]:
    fr = primary["frozen_v2_asym_50_50"]
    dm = fr["daily_metrics"]
    tr = fr["trades"]
    th = fr["tail_and_hold"]
    checks = {
        "total_return_gt_0": {
            "threshold": "> 0.0%",
            "actual": f"{dm['total_return_pct']:+.2f}%",
            "passed": bool(dm["total_return_pct"] > 0.0),
        },
        "profit_factor_weighted_ge_1_15": {
            "threshold": ">= 1.15",
            "actual": tr["profit_factor"],
            "passed": bool(tr["profit_factor"] is not None and tr["profit_factor"] >= 1.15),
        },
        "sharpe_daily_252_ge_0_50": {
            "threshold": ">= 0.50",
            "actual": dm["sharpe_daily_252"],
            "passed": bool(dm["sharpe_daily_252"] >= 0.50),
        },
        "max_dd_daily_le_10_0": {
            "threshold": "<= 10.0%",
            "actual": f"{dm['max_drawdown_daily_pct']:.2f}%",
            "passed": bool(dm["max_drawdown_daily_pct"] <= 10.0),
        },
        "worst_single_trade_r_raw_ge_neg_2_0": {
            "threshold": ">= -2.00R",
            "actual": f"{th['worst_r_raw']:+.3f}R",
            "passed": bool(th["worst_r_raw"] >= -2.00),
        },
    }
    return {
        "overall": "PASS" if all(c["passed"] for c in checks.values()) else "FAIL",
        "checks": checks,
    }


def _breakdown_periods(primary: dict[str, Any], small: dict[str, Any]) -> dict[str, Any]:
    c = primary["_curves"]
    pool = primary["_pool"]
    w_asy = primary["_w_asy"]
    w_sym = primary["_w_sym"]
    exit_sessions = pool["exit_time"].apply(_session_date)

    by_year: list[dict[str, Any]] = []
    for yr in sorted(int(y) for y in c["comb_asy"].index.year.unique()):
        m_yr = (exit_sessions.dt.year == yr).to_numpy()
        by_year.append(
            {
                "year": yr,
                "frozen_v2_asym": {
                    **_year_daily_metrics(c["comb_asy"], yr),
                    **_weighted_trade_metrics(pool.loc[m_yr], w_asy[m_yr]),
                },
                "symmetric_replay": {
                    **_year_daily_metrics(c["comb_sym"], yr),
                    **_weighted_trade_metrics(pool.loc[m_yr], w_sym[m_yr]),
                },
                "v2a_h4_asym": _year_daily_metrics(c["h4_asy"], yr),
                "v2b_d1_asym": _year_daily_metrics(c["d1_asy"], yr),
                "small_10k_asym": _year_daily_metrics(small["_curves"]["comb_asy"], yr),
                "buy_and_hold": _year_daily_metrics(c["bh"], yr),
                "small_10k_skipped_min_lot": {
                    "h4": int(small["v2a_h4"]["skipped_min_lot_by_year"].get(str(yr), 0)),
                    "d1": int(small["v2b_d1"]["skipped_min_lot_by_year"].get(str(yr), 0)),
                },
            }
        )

    m_h2 = ((exit_sessions >= H2_2026_START) & (exit_sessions <= H2_2026_END)).to_numpy()
    h2_2026 = {
        "window": f"{H2_2026_START.strftime('%Y-%m-%d')} -> {H2_2026_END.strftime('%Y-%m-%d')} UTC",
        "frozen_v2_asym": {
            **_subwindow_daily_metrics(c["comb_asy"], H2_2026_START, H2_2026_END),
            **_weighted_trade_metrics(pool.loc[m_h2], w_asy[m_h2]),
            "tail_and_hold": _tail_and_hold_stats(pool.loc[m_h2]),
        },
        "symmetric_replay": {
            **_subwindow_daily_metrics(c["comb_sym"], H2_2026_START, H2_2026_END),
            **_weighted_trade_metrics(pool.loc[m_h2], w_sym[m_h2]),
        },
        "v2a_h4_asym": _subwindow_daily_metrics(c["h4_asy"], H2_2026_START, H2_2026_END),
        "v2b_d1_asym": _subwindow_daily_metrics(c["d1_asy"], H2_2026_START, H2_2026_END),
        "small_10k_asym": _subwindow_daily_metrics(small["_curves"]["comb_asy"], H2_2026_START, H2_2026_END),
        "buy_and_hold": _subwindow_daily_metrics(c["bh"], H2_2026_START, H2_2026_END),
    }

    return {"by_year": by_year, "h2_2026": h2_2026}


def _strip_private(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def _plot_holdout(
    primary: dict[str, Any],
    small: dict[str, Any],
    periods: dict[str, Any],
    stress_rows: list[dict[str, Any]],
    verdict: str,
    out_path: Path,
) -> None:
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "axes.grid": True,
            "grid.alpha": 0.25,
            "grid.linestyle": "--",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "font.size": 8.9,
        }
    )

    def _pct(ser: pd.Series, base: float) -> pd.Series:
        return (ser / base - 1.0) * 100.0

    def _dd(ser: pd.Series) -> pd.Series:
        return ((ser - ser.cummax()) / ser.cummax()) * 100.0

    c = primary["_curves"]
    cs = small["_curves"]
    mf = primary["frozen_v2_asym_50_50"]["daily_metrics"]
    msym = primary["symmetric_50_50_replay"]["daily_metrics"]
    ma = primary["v2a_h4"]["daily_asym_replay"]
    mb = primary["v2b_d1"]["daily_asym_replay"]
    msm = small["frozen_v2_asym_50_50"]["daily_metrics"]
    mbh = primary["buy_and_hold"]["daily_metrics"]

    fig, axes = plt.subplots(2, 2, figsize=(13.8, 9.0))

    # Panel A: Normalized Cumulative Return (%)
    ax = axes[0, 0]
    ax.plot(c["comb_asy"].index, _pct(c["comb_asy"], CLEAN_EQUITY), color="#7c3aed", linewidth=2.2, label=f"Frozen v2.0 Asym 50k ({mf['total_return_pct']:+.1f}%, Shp {mf['sharpe_daily_252']:.2f})")
    ax.plot(c["comb_sym"].index, _pct(c["comb_sym"], CLEAN_EQUITY), color="#475569", linewidth=1.35, linestyle="--", label=f"Symmetric 50k ({msym['total_return_pct']:+.1f}%, Shp {msym['sharpe_daily_252']:.2f})")
    ax.plot(c["h4_asy"].index, _pct(c["h4_asy"], CLEAN_EQUITY), color="#1d4ed8", linewidth=1.3, alpha=0.85, label=f"V2-A H4 Asym ({ma['total_return_pct']:+.1f}%, Shp {ma['sharpe_daily_252']:.2f})")
    ax.plot(c["d1_asy"].index, _pct(c["d1_asy"], CLEAN_EQUITY), color="#0d9488", linewidth=1.3, alpha=0.85, label=f"V2-B D1 Asym ({mb['total_return_pct']:+.1f}%, Shp {mb['sharpe_daily_252']:.2f})")
    ax.plot(cs["comb_asy"].index, _pct(cs["comb_asy"], SMALL_EQUITY), color="#f59e0b", linewidth=1.25, linestyle=":", label=f"Small $10k Asym ({msm['total_return_pct']:+.1f}%, skip={small['frozen_v2_asym_50_50']['skipped_min_lot_total']})")
    ax.plot(c["bh"].index, _pct(c["bh"], CLEAN_EQUITY), color="#9ca3af", linewidth=1.15, linestyle="--", label=f"Buy & Hold ({mbh['total_return_pct']:+.1f}%, Shp {mbh['sharpe_daily_252']:.2f})")
    ax.axhline(0.0, color="#111827", linewidth=0.7, linestyle=":")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.set_ylabel("Cumulative Return (%)")
    ax.set_title("A. Kurva Return One-Shot Holdout (2024-2026)", fontsize=10.2, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.1)

    # Panel B: Daily Drawdown (%)
    ax = axes[0, 1]
    ax.fill_between(c["comb_asy"].index, _dd(c["comb_asy"]), 0, color="#7c3aed", alpha=0.20, label=f"Frozen v2.0 DD (Max -{mf['max_drawdown_daily_pct']:.2f}%)")
    ax.plot(c["comb_asy"].index, _dd(c["comb_asy"]), color="#6d28d9", linewidth=1.7)
    ax.plot(c["comb_sym"].index, _dd(c["comb_sym"]), color="#475569", linewidth=1.1, linestyle="--", label=f"Symmetric DD (Max -{msym['max_drawdown_daily_pct']:.2f}%)")
    ax.plot(c["bh"].index, _dd(c["bh"]), color="#9ca3af", linewidth=1.05, linestyle=":", label=f"Buy & Hold DD (Max -{mbh['max_drawdown_daily_pct']:.2f}%)")
    ax.axhline(-10.0, color="#dc2626", linewidth=1.0, linestyle=":", label="Batas Lulus (-10.0%)")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.set_ylabel("Drawdown Harian (%)")
    ax.set_title("B. Drawdown Harian Holdout (Batas <= 10.0%)", fontsize=10.2, fontweight="bold")
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.5)

    # Panel C: Annual + H2-2026 Sub-window Returns
    ax = axes[1, 0]
    labels_p = [str(r["year"]) for r in periods["by_year"]] + ["H2-2026"]
    fr_vals = [r["frozen_v2_asym"]["return_pct"] for r in periods["by_year"]] + [periods["h2_2026"]["frozen_v2_asym"]["return_pct"]]
    sym_vals = [r["symmetric_replay"]["return_pct"] for r in periods["by_year"]] + [periods["h2_2026"]["symmetric_replay"]["return_pct"]]
    bh_vals = [r["buy_and_hold"]["return_pct"] for r in periods["by_year"]] + [periods["h2_2026"]["buy_and_hold"]["return_pct"]]
    xp = np.arange(len(labels_p))
    ax.bar(xp - 0.26, fr_vals, width=0.25, color="#7c3aed", alpha=0.90, label="Frozen v2.0 (Asym)")
    ax.bar(xp, sym_vals, width=0.25, color="#64748b", alpha=0.80, label="Symmetric (1L/1S)")
    ax.bar(xp + 0.26, bh_vals, width=0.25, color="#cbd5e1", edgecolor="#64748b", linewidth=0.5, label="Buy & Hold")
    ax.axhline(0.0, color="#111827", linewidth=0.85)
    all_p = fr_vals + sym_vals + bh_vals + [0.0]
    span_p = max(max(all_p) - min(all_p), 8.0)
    for xi, vf in zip(xp, fr_vals):
        ax.text(xi - 0.26, vf + (0.03 * span_p if vf >= 0 else -0.04 * span_p), f"{vf:+.1f}%", ha="center", va="bottom" if vf >= 0 else "top", fontsize=7.0, fontweight="bold", color="#4c1d95")
    ax.set_ylim(min(all_p) - 0.20 * span_p, max(all_p) + 0.22 * span_p)
    ax.set_xticks(xp)
    ax.set_xticklabels(labels_p)
    ax.set_ylabel("Return Periode (%)")
    ax.set_title("C. Breakdown Tahunan & Sub-Jendela H2-2026", fontsize=10.2, fontweight="bold")
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.4)

    # Panel D: Slippage Stress Test (Frozen v2.0)
    ax = axes[1, 1]
    slips = [int(r["slippage_points"]) for r in stress_rows]
    xs = np.arange(len(slips))
    rets_s = [r["frozen_return_pct"] for r in stress_rows]
    shps_s = [r["frozen_sharpe_daily_252"] for r in stress_rows]
    pfs_s = [r["frozen_pf_weighted"] for r in stress_rows]
    ax.bar(xs, rets_s, width=0.52, color=["#60a5fa", "#7c3aed", "#f59e0b", "#ef4444"], alpha=0.88, edgecolor="#1f2937", linewidth=0.6)
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    all_s = rets_s + [0.0]
    span_s = max(max(all_s) - min(all_s), 5.0)
    for xi, r, sh, pf in zip(xs, rets_s, shps_s, pfs_s):
        ax.text(xi, r + (0.04 * span_s if r >= 0 else -0.05 * span_s), f"{r:+.2f}%\nShp {sh:.2f}\nPF {pf}", ha="center", va="bottom" if r >= 0 else "top", fontsize=7.1, fontweight="bold")
    ax.set_ylim(min(all_s) - 0.24 * span_s, max(all_s) + 0.30 * span_s)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{p} pts/sisi" for p in slips])
    ax.set_ylabel("Total Return Holdout (%)")
    ax.set_xlabel("Slippage per Sisi (entry & SL/TRAIL/market exit)")
    ax.set_title("D. Uji Stres Slippage — Frozen v2.0 Asymmetric", fontsize=10.2, fontweight="bold")

    fig.suptitle(
        f"Evaluasi One-Shot Holdout — Frozen v2.0 Combined 50/50 Asym (Status: {verdict})",
        fontsize=12.2,
        fontweight="bold",
        y=0.99,
    )
    subtitle = (
        f"Commit Pra-Holdout: {PRE_HOLDOUT_FREEZE_COMMIT} | Periode Pasca-Embargo: "
        f"{c['comb_asy'].index[0].strftime('%Y-%m-%d')} s.d. {c['comb_asy'].index[-1].strftime('%Y-%m-%d')} UTC "
        f"| Korelasi Harian H4 vs D1 = {primary['daily_correlation_h4_d1']:+.3f}"
    )
    fig.text(0.5, 0.952, subtitle, ha="center", fontsize=8.4, color="#4b5563")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_holdout_evaluation() -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_h1 = _load_full_h1_multiyear(H1_MULTIYEAR_PATH)

    ho_candidates = df_h1.index[df_h1["time"] >= HOLDOUT_BOUNDARY_UTC]
    if len(ho_candidates) <= EMBARGO_BARS_H1 + 2:
        raise ValueError("Data Holdout tidak cukup setelah embargo 48 bar H1.")
    idx_raw = int(ho_candidates[0])
    raw_first_h1_ts = df_h1.loc[idx_raw, "time"]
    embargo_h1_ts = df_h1.loc[idx_raw + EMBARGO_BARS_H1, "time"]
    holdout_start_session = (embargo_h1_ts + pd.Timedelta(hours=DEFAULT_D1_SESSION_OFFSET_HOURS)).ceil("1D")

    # Full causal warm-up (zero fitting).
    df_h4_full = resample_ohlcv_causal(df_h1, "4h")
    df_d1_full = resample_ohlcv_causal(df_h1, "1D", d1_session_offset_hours=DEFAULT_D1_SESSION_OFFSET_HOURS)
    sig_h4_full = generate_h4_chandelier_signals(df_h4_full, H4ChandelierParams())
    sig_d1_full = generate_d1_turtle_s1_signals(df_d1_full, D1TurtleParams())

    # Slice flat start strictly >= holdout_start_session (zero pre-embargo H1 bar enters either TF).
    m_h4 = df_h4_full["time"] >= holdout_start_session
    m_d1 = df_d1_full["time"] >= holdout_start_session
    df_h4_ho = df_h4_full.loc[m_h4].reset_index(drop=True)
    sig_h4_ho = sig_h4_full.loc[m_h4].reset_index(drop=True)
    df_d1_ho = df_d1_full.loc[m_d1].reset_index(drop=True)
    sig_d1_ho = sig_d1_full.loc[m_d1].reset_index(drop=True)

    primary = _run_holdout_profile(
        df_h4_ho, sig_h4_ho, df_d1_ho, sig_d1_ho,
        initial_equity=CLEAN_EQUITY, risk_pct=CLEAN_RISK_PCT, slippage_points=DEFAULT_SLIPPAGE_POINTS,
    )
    small = _run_holdout_profile(
        df_h4_ho, sig_h4_ho, df_d1_ho, sig_d1_ho,
        initial_equity=SMALL_EQUITY, risk_pct=CLEAN_RISK_PCT, slippage_points=DEFAULT_SLIPPAGE_POINTS,
    )
    criteria = _evaluate_criteria(primary)
    periods = _breakdown_periods(primary, small)
    cap_table_holdout = _capital_table(df_h4_ho, df_d1_ho)

    # Slippage stress test on Frozen v2.0 (primary candidate).
    stress_rows: list[dict[str, Any]] = []
    for slip in SLIPPAGE_STRESS_LEVELS:
        rp = primary if slip == DEFAULT_SLIPPAGE_POINTS else _run_holdout_profile(
            df_h4_ho, sig_h4_ho, df_d1_ho, sig_d1_ho,
            initial_equity=CLEAN_EQUITY, risk_pct=CLEAN_RISK_PCT, slippage_points=slip,
        )
        fr = rp["frozen_v2_asym_50_50"]
        stress_rows.append(
            {
                "slippage_points": slip,
                "frozen_return_pct": fr["daily_metrics"]["total_return_pct"],
                "frozen_cagr_pct": fr["daily_metrics"]["cagr_pct"],
                "frozen_sharpe_daily_252": fr["daily_metrics"]["sharpe_daily_252"],
                "frozen_max_dd_daily_pct": fr["daily_metrics"]["max_drawdown_daily_pct"],
                "frozen_calmar": fr["daily_metrics"]["calmar"],
                "frozen_pf_weighted": fr["trades"]["profit_factor"],
                "frozen_exp_r_weighted": fr["trades"]["expectancy_r_weighted"],
                "frozen_cost_weighted": fr["trades"]["cost_weighted"],
            }
        )

    chart_path = RESULTS_DIR / "v2_holdout_evaluation.png"
    _plot_holdout(primary, small, periods, stress_rows, criteria["overall"], chart_path)

    payload = {
        "segment": "V2_ONE_SHOT_HOLDOUT",
        "pre_holdout_freeze_commit": PRE_HOLDOUT_FREEZE_COMMIT,
        "holdout_boundary_utc": HOLDOUT_BOUNDARY_UTC.isoformat(),
        "raw_first_h1_bar_utc": raw_first_h1_ts.isoformat(),
        "embargo_bars_h1": EMBARGO_BARS_H1,
        "embargo_end_h1_bar_utc": embargo_h1_ts.isoformat(),
        "holdout_start_session_utc": holdout_start_session.isoformat(),
        "holdout_end_h1_bar_utc": df_h1["time"].iloc[-1].isoformat(),
        "h4_bars_holdout": int(len(df_h4_ho)),
        "d1_bars_holdout": int(len(df_d1_ho)),
        "price_range_d1_holdout": {
            "min_low": round(float(df_d1_ho["low"].min()), 2),
            "max_high": round(float(df_d1_ho["high"].max()), 2),
        },
        "cost_config": {
            "slippage_points_per_side": DEFAULT_SLIPPAGE_POINTS,
            "commission_per_lot": 0.0,
            "extra_cost_points": 0,
            "max_spread_atr_ratio": DEFAULT_MAX_SPREAD_ATR_RATIO,
            "friday_flat_enabled": False,
        },
        "criteria_result": criteria,
        "primary_50k_05": _strip_private(primary),
        "small_10k_05": _strip_private(small),
        "periods": periods,
        "slippage_stress_frozen_v2": stress_rows,
        "holdout_capital_table": cap_table_holdout,
        "chart": str(chart_path.relative_to(PROJECT_ROOT)),
    }

    out_json = RESULTS_DIR / "v2_holdout_summary.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="One-shot Holdout v2.0 evaluator (fail-closed).")
    parser.add_argument(
        "--confirm-unlock-holdout",
        action="store_true",
        help="Flag eksplisit wajib untuk membuka Holdout v2.0 (>= 2024-01-01 UTC).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    if not args.confirm_unlock_holdout:
        print(
            "DITOLAK (fail-closed): Holdout v2.0 (>= 2024-01-01 UTC) terkunci.\n"
            "Jalankan dengan flag eksplisit --confirm-unlock-holdout untuk eksekusi one-shot.",
            file=sys.stderr,
        )
        sys.exit(2)

    s = run_holdout_evaluation()
    p = s["primary_50k_05"]
    sm = s["small_10k_05"]
    fr = p["frozen_v2_asym_50_50"]
    dm = fr["daily_metrics"]
    tr = fr["trades"]
    th = fr["tail_and_hold"]

    print(f"=== ONE-SHOT HOLDOUT v2.0 (STATUS: {s['criteria_result']['overall']}) ===")
    print(f"Freeze commit: {s['pre_holdout_freeze_commit']} | Raw>=2024: {s['raw_first_h1_bar_utc']} | Embargo+48: {s['embargo_end_h1_bar_utc']}")
    print(f"Start session: {s['holdout_start_session_utc']} -> End H1: {s['holdout_end_h1_bar_utc']} | H4={s['h4_bars_holdout']:,}, D1={s['d1_bars_holdout']:,} | Range={s['price_range_d1_holdout']}")
    print(f"Replay vs MTM Sym check: {p['replay_vs_mtm_sym_check']} | Corr H4 vs D1: {p['daily_correlation_h4_d1']:+.4f}")

    print("\n--- PAPAN SKOR KRITERIA ---")
    for name, ck in s["criteria_result"]["checks"].items():
        print(f"  [{'PASS' if ck['passed'] else 'FAIL'}] {name}: actual={ck['actual']} (req {ck['threshold']})")

    print(
        f"\n[FROZEN v2.0 Asym 50k @ 0.5%] Ret={dm['total_return_pct']:+.2f}% CAGR={dm['cagr_pct']:+.2f}% "
        f"ShpD={dm['sharpe_daily_252']:.3f} DD={dm['max_drawdown_daily_pct']:.2f}% Cal={dm['calmar']:.3f} | "
        f"T={tr['trades']} WR={tr['win_rate_pct']:.1f}% PF_w={tr['profit_factor']} ExpW={tr['expectancy_r_weighted']:+.3f}R "
        f"GrossW=${tr['gross_weighted_pnl']:+.2f} NetW=${tr['net_weighted_pnl']:+.2f} CostW=${tr['cost_weighted']:.2f} | "
        f"medR={th['median_r_raw']:+.3f} p90R={th['p90_r_raw']:+.3f} maxR={th['max_r_raw']:+.3f} worstR={th['worst_r_raw']:+.3f} "
        f"hold={th['avg_hold_days']:.1f}d exits={th['exit_reasons']} brk={fr['daily_breaker_trips_total']} skip={fr['skipped_min_lot_total']}"
    )
    print(f"  Direction (Asym): {fr['direction']}")

    sym_d, sym_t = p["symmetric_50_50_replay"]["daily_metrics"], p["symmetric_50_50_replay"]["trades"]
    print(f"[Comparator Symmetric 50k Replay] Ret={sym_d['total_return_pct']:+.2f}% CAGR={sym_d['cagr_pct']:+.2f}% ShpD={sym_d['sharpe_daily_252']:.3f} DD={sym_d['max_drawdown_daily_pct']:.2f}% Cal={sym_d['calmar']:.3f} PF={sym_t['profit_factor']} Exp={sym_t['expectancy_r_weighted']:+.3f}R")
    print(f"[Comparator V2-A H4 Solo] Asym={p['v2a_h4']['daily_asym_replay']['total_return_pct']:+.2f}%(Shp={p['v2a_h4']['daily_asym_replay']['sharpe_daily_252']:.3f},DD={p['v2a_h4']['daily_asym_replay']['max_drawdown_daily_pct']:.2f}%) | SymNat={p['v2a_h4']['daily_sym_native']['total_return_pct']:+.2f}%(T={p['v2a_h4']['native_metrics']['total_trades']},skip={p['v2a_h4']['native_metrics']['skipped_min_lot']})")
    print(f"[Comparator V2-B D1 Solo] Asym={p['v2b_d1']['daily_asym_replay']['total_return_pct']:+.2f}%(Shp={p['v2b_d1']['daily_asym_replay']['sharpe_daily_252']:.3f},DD={p['v2b_d1']['daily_asym_replay']['max_drawdown_daily_pct']:.2f}%) | SymNat={p['v2b_d1']['daily_sym_native']['total_return_pct']:+.2f}%(T={p['v2b_d1']['native_metrics']['total_trades']},skip={p['v2b_d1']['native_metrics']['skipped_min_lot']})")

    sm_f, sm_t = sm["frozen_v2_asym_50_50"]["daily_metrics"], sm["frozen_v2_asym_50_50"]["trades"]
    print(
        f"[Comparator Small $10k Asym] Ret={sm_f['total_return_pct']:+.2f}% ShpD={sm_f['sharpe_daily_252']:.3f} DD={sm_f['max_drawdown_daily_pct']:.2f}% "
        f"PF_w={sm_t['profit_factor']} T={sm_t['trades']} skip_H4={sm['v2a_h4']['native_metrics']['skipped_min_lot']}({sm['v2a_h4']['skipped_min_lot_by_year']}) "
        f"skip_D1={sm['v2b_d1']['native_metrics']['skipped_min_lot']}({sm['v2b_d1']['skipped_min_lot_by_year']})"
    )
    bh = p["buy_and_hold"]["daily_metrics"]
    print(f"[Buy & Hold] Ret={bh['total_return_pct']:+.2f}% CAGR={bh['cagr_pct']:+.2f}% ShpD={bh['sharpe_daily_252']:.3f} DD={bh['max_drawdown_daily_pct']:.2f}% Cal={bh['calmar']:.3f}")

    print("\n--- BREAKDOWN PER TAHUN & H2-2026 ---")
    for r in s["periods"]["by_year"]:
        fa, sy, bhy = r["frozen_v2_asym"], r["symmetric_replay"], r["buy_and_hold"]
        print(
            f"  {r['year']}: Frozen={fa['return_pct']:+.2f}%(Shp={fa['sharpe_daily_252']:.2f},DD={fa['max_dd_pct']:.2f}%,T={fa['trades']},PF={fa['profit_factor']}) "
            f"| Sym={sy['return_pct']:+.2f}% | H4={r['v2a_h4_asym']['return_pct']:+.2f}% D1={r['v2b_d1_asym']['return_pct']:+.2f}% "
            f"| 10k={r['small_10k_asym']['return_pct']:+.2f}%(skip={r['small_10k_skipped_min_lot']}) | B&H={bhy['return_pct']:+.2f}%"
        )
    h2 = s["periods"]["h2_2026"]
    print(
        f"  H2-2026 ({h2['window']}): Frozen={h2['frozen_v2_asym']['return_pct']:+.2f}%(Shp={h2['frozen_v2_asym']['sharpe_daily_252']:.2f},DD={h2['frozen_v2_asym']['max_dd_pct']:.2f}%,T={h2['frozen_v2_asym']['trades']},PF={h2['frozen_v2_asym']['profit_factor']}) "
        f"| Sym={h2['symmetric_replay']['return_pct']:+.2f}% | H4={h2['v2a_h4_asym']['return_pct']:+.2f}% D1={h2['v2b_d1_asym']['return_pct']:+.2f}% | B&H={h2['buy_and_hold']['return_pct']:+.2f}%"
    )

    print("\n--- UJI STRES SLIPPAGE (Frozen v2.0 Asymmetric) ---")
    for r in s["slippage_stress_frozen_v2"]:
        print(
            f"  slip={r['slippage_points']:5.0f} pts/sisi | Ret={r['frozen_return_pct']:+.2f}% ShpD={r['frozen_sharpe_daily_252']:.3f} "
            f"DD={r['frozen_max_dd_daily_pct']:.2f}% Cal={r['frozen_calmar']:.3f} PF_w={r['frozen_pf_weighted']} CostW=${r['frozen_cost_weighted']:.2f}"
        )

    print("\n--- MODAL MINIMUM HOLDOUT (2024-2026) ---")
    for tf, info in s["holdout_capital_table"].items():
        print(f"  {tf} ({info['valid_atr_bars']} bar):")
        for r in info["rows"]:
            print(f"    {r['percentile']:3s}: 2xATR=${r['sl_2atr_usd_per_oz']:6.2f} | Cent 0.5%=${r['xauusdc_0_5pct_usd']:6.2f} ({r['xauusdc_0_5pct_usc']:,.0f} USC) | m 0.5%=${r['xauusdm_0_5pct_usd']:,.0f}")
    print(f"Chart: {s['chart']}")


if __name__ == "__main__":
    main()
