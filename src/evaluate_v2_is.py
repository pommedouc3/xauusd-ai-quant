"""Fase 3B evaluation: V2-A (H4 Chandelier) & V2-B (D1 Turtle S1) on IS v2.0 (2018-2023).

Strictly locked to ``<= 2023-12-31 23:00 UTC`` via ``load_h1_multiyear_in_sample()``.
Holdout v2.0 (``>= 2024-01-01 UTC``) is NEVER loaded or printed.
"""

from __future__ import annotations

import json
import math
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
        DEFAULT_INITIAL_EQUITY,
        H1_MULTIYEAR_PATH,
        RESULTS_DIR,
        V2_IS_END_UTC,
        load_h1_multiyear_in_sample,
        run_backtest,
    )
    from .compare_baselines import _daily_metrics
    from .data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from .risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from .strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )
except ImportError:
    from backtest import (
        BacktestConfig,
        DEFAULT_INITIAL_EQUITY,
        H1_MULTIYEAR_PATH,
        RESULTS_DIR,
        V2_IS_END_UTC,
        load_h1_multiyear_in_sample,
        run_backtest,
    )
    from compare_baselines import _daily_metrics
    from data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SLIPPAGE_POINTS = 50.0
DEFAULT_MAX_SPREAD_ATR_RATIO = 0.15
SLIPPAGE_STRESS_LEVELS: tuple[float, ...] = (0.0, 50.0, 100.0, 150.0)


def _session_daily_equity(
    equity_curve: pd.Series,
    times: pd.Series,
    offset_hours: int = DEFAULT_D1_SESSION_OFFSET_HOURS,
) -> pd.Series:
    """Align intraday equity to NY-rollover trading session dates matching D1 bars."""
    session_dates = (pd.DatetimeIndex(times) + pd.Timedelta(hours=offset_hours)).floor("1D")
    eq = pd.Series(equity_curve.to_numpy(dtype=float), index=session_dates)
    return eq.groupby(level=0).last()


def _trade_subset_metrics(trades: list[Any]) -> dict[str, Any]:
    if not trades:
        return {
            "trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": None,
            "expectancy_r": 0.0,
            "median_r": 0.0,
            "p90_r": 0.0,
            "max_r": 0.0,
            "worst_r": 0.0,
            "gross_pnl_money": 0.0,
            "net_pnl_money": 0.0,
            "total_cost_money": 0.0,
            "avg_hold_days": 0.0,
        }
    pnls = np.array([t.pnl_money for t in trades], dtype=float)
    costs = np.array([t.total_cost_money for t in trades], dtype=float)
    r_mults = np.array([t.r_multiple for t in trades], dtype=float)
    hold_days = [(t.exit_time - t.entry_time).total_seconds() / 86_400.0 for t in trades]
    wins = pnls[pnls > 0]
    losses = pnls[pnls <= 0]
    gp = float(wins.sum()) if len(wins) else 0.0
    gl = float(abs(losses.sum())) if len(losses) else 0.0
    pf = round(gp / gl, 3) if gl > 0 else (None if gp == 0 else float("inf"))
    return {
        "trades": len(trades),
        "win_rate_pct": round(float((pnls > 0).mean() * 100.0), 2),
        "profit_factor": pf,
        "expectancy_r": round(float(r_mults.mean()), 3),
        "median_r": round(float(np.median(r_mults)), 3),
        "p90_r": round(float(np.percentile(r_mults, 90)), 3),
        "max_r": round(float(np.max(r_mults)), 3),
        "worst_r": round(float(np.min(r_mults)), 3),
        "gross_pnl_money": round(float((pnls + costs).sum()), 2),
        "net_pnl_money": round(float(pnls.sum()), 2),
        "total_cost_money": round(float(costs.sum()), 2),
        "avg_hold_days": round(float(np.mean(hold_days)), 2),
    }


def _year_daily_metrics(daily_eq: pd.Series, year: int) -> dict[str, float]:
    sub = daily_eq.loc[daily_eq.index.year == year]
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


def _run_pair(
    df_h4: pd.DataFrame,
    sig_h4: pd.DataFrame,
    df_d1: pd.DataFrame,
    sig_d1: pd.DataFrame,
    slippage_points: float,
    h4_friday_flat: bool = False,
) -> dict[str, Any]:
    h4_params = H4ChandelierParams()
    cfg_a = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=0,
        risk=RiskConfig(risk_per_trade_pct=0.005, max_daily_loss_pct=0.020, max_spread_points=100_000),
        allowed_hours_utc=h4_params.allowed_hours_utc,
        blocked_hours_utc=h4_params.blocked_hours_utc,
        friday_flat_enabled=h4_friday_flat,
        friday_block_entry_hour_utc=15,
        friday_force_close_hour_utc=20,
        slippage_points=slippage_points,
        commission_per_lot=0.0,
        max_spread_atr_ratio=DEFAULT_MAX_SPREAD_ATR_RATIO,
        trailing_atr_mult=h4_params.trailing_atr_mult,
    )
    cfg_b = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=0,
        risk=RiskConfig(risk_per_trade_pct=0.005, max_daily_loss_pct=0.020, max_spread_points=100_000),
        allowed_hours_utc=tuple(range(24)),
        blocked_hours_utc=(),
        friday_flat_enabled=False,
        slippage_points=slippage_points,
        commission_per_lot=0.0,
        max_spread_atr_ratio=DEFAULT_MAX_SPREAD_ATR_RATIO,
        trailing_atr_mult=None,
    )

    ra = run_backtest(df_h4, sig_h4, EXNESS_XAUUSDM_SPEC, cfg_a)
    rb = run_backtest(df_d1, sig_d1, EXNESS_XAUUSDM_SPEC, cfg_b)

    da = _session_daily_equity(ra["equity_curve"], ra["times"], DEFAULT_D1_SESSION_OFFSET_HOURS)
    db = pd.Series(rb["equity_curve"].to_numpy(dtype=float), index=pd.DatetimeIndex(rb["times"]))
    dbh = pd.Series(rb["buy_and_hold_curve"].to_numpy(dtype=float), index=pd.DatetimeIndex(rb["times"]))

    aligned_eq = pd.DataFrame({"a": da, "b": db, "bh": dbh}).dropna()
    ret_a = aligned_eq["a"].pct_change().dropna()
    ret_b = aligned_eq["b"].pct_change().dropna()
    dcomb = pd.Series(
        [DEFAULT_INITIAL_EQUITY]
        + list(DEFAULT_INITIAL_EQUITY * (1.0 + 0.5 * ret_a + 0.5 * ret_b).cumprod()),
        index=aligned_eq.index,
    )

    # Mean spread/ATR ratio on actual bars (sanity diagnostic vs H1!)
    h4_spr_atr = ((df_h4["spread"] * EXNESS_XAUUSDM_SPEC.point) / sig_h4["atr14"]).dropna()
    d1_spr_atr = ((df_d1["spread"] * EXNESS_XAUUSDM_SPEC.point) / sig_d1["atr14"]).dropna()

    pooled_trades = list(ra["trades"]) + list(rb["trades"])
    years = sorted(int(y) for y in aligned_eq.index.year.unique())
    by_year: list[dict[str, Any]] = []
    for y in years:
        ta_y = [t for t in ra["trades"] if t.exit_time.year == y]
        tb_y = [t for t in rb["trades"] if t.exit_time.year == y]
        by_year.append(
            {
                "year": y,
                "v2a_h4": {**_year_daily_metrics(aligned_eq["a"], y), **_trade_subset_metrics(ta_y)},
                "v2b_d1": {**_year_daily_metrics(aligned_eq["b"], y), **_trade_subset_metrics(tb_y)},
                "combined_50_50": {**_year_daily_metrics(dcomb, y), **_trade_subset_metrics(ta_y + tb_y)},
                "buy_and_hold": _year_daily_metrics(aligned_eq["bh"], y),
            }
        )

    direction_breakdown = {
        "v2a_h4": {
            "long": _trade_subset_metrics([t for t in ra["trades"] if t.direction == 1]),
            "short": _trade_subset_metrics([t for t in ra["trades"] if t.direction == -1]),
        },
        "v2b_d1": {
            "long": _trade_subset_metrics([t for t in rb["trades"] if t.direction == 1]),
            "short": _trade_subset_metrics([t for t in rb["trades"] if t.direction == -1]),
        },
        "pooled_ab": {
            "long": _trade_subset_metrics([t for t in pooled_trades if t.direction == 1]),
            "short": _trade_subset_metrics([t for t in pooled_trades if t.direction == -1]),
        },
    }

    return {
        "v2a_h4": {
            "metrics": ra["metrics"],
            "daily_metrics": _daily_metrics(aligned_eq["a"]),
            "mean_spread_atr_ratio": round(float(h4_spr_atr.mean()), 4),
            "median_spread_atr_ratio": round(float(h4_spr_atr.median()), 4),
            "sl_gap_total": int(
                ra["metrics"]["exit_reasons"].get("SL_GAP", 0) + ra["metrics"]["exit_reasons"].get("TRAIL_GAP", 0)
            ),
        },
        "v2b_d1": {
            "metrics": rb["metrics"],
            "daily_metrics": _daily_metrics(aligned_eq["b"]),
            "mean_spread_atr_ratio": round(float(d1_spr_atr.mean()), 4),
            "median_spread_atr_ratio": round(float(d1_spr_atr.median()), 4),
            "sl_gap_total": int(
                rb["metrics"]["exit_reasons"].get("SL_GAP", 0) + rb["metrics"]["exit_reasons"].get("TRAIL_GAP", 0)
            ),
        },
        "combined_50_50": {
            "final_equity": round(float(dcomb.iloc[-1]), 2),
            "daily_metrics": _daily_metrics(dcomb),
            "pooled_trades": _trade_subset_metrics(pooled_trades),
            "correlation_daily_all": round(float(ret_a.corr(ret_b)), 4),
            "sl_gap_total": int(
                ra["metrics"]["exit_reasons"].get("SL_GAP", 0)
                + ra["metrics"]["exit_reasons"].get("TRAIL_GAP", 0)
                + rb["metrics"]["exit_reasons"].get("SL_GAP", 0)
                + rb["metrics"]["exit_reasons"].get("TRAIL_GAP", 0)
            ),
        },
        "buy_and_hold": {
            "daily_metrics": _daily_metrics(aligned_eq["bh"]),
        },
        "by_year": by_year,
        "direction_breakdown": direction_breakdown,
        "_curves": {
            "da": aligned_eq["a"],
            "db": aligned_eq["b"],
            "dcomb": dcomb,
            "dbh": aligned_eq["bh"],
        },
    }


def _plot_results(
    primary: dict[str, Any],
    h4_ff_on: dict[str, Any],
    stress_rows: list[dict[str, Any]],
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
            "font.size": 9.1,
        }
    )

    c = primary["_curves"]
    ma = primary["v2a_h4"]["daily_metrics"]
    mb = primary["v2b_d1"]["daily_metrics"]
    mc = primary["combined_50_50"]["daily_metrics"]
    mbh = primary["buy_and_hold"]["daily_metrics"]
    ma_ff = h4_ff_on["v2a_h4"]["daily_metrics"]

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.6))

    # Panel A: 6-year Equity Curves
    ax = axes[0, 0]
    ax.plot(c["da"].index, c["da"], color="#1d4ed8", linewidth=1.6, label=f"V2-A H4 Chandelier ({ma['total_return_pct']:+.1f}%, Shp {ma['sharpe_daily_252']:.2f})")
    ax.plot(c["db"].index, c["db"], color="#0d9488", linewidth=1.6, label=f"V2-B D1 Turtle S1 ({mb['total_return_pct']:+.1f}%, Shp {mb['sharpe_daily_252']:.2f})")
    ax.plot(c["dcomb"].index, c["dcomb"], color="#7c3aed", linewidth=2.1, label=f"Combined 50/50 ({mc['total_return_pct']:+.1f}%, Shp {mc['sharpe_daily_252']:.2f})")
    ax.plot(h4_ff_on["_curves"]["da"].index, h4_ff_on["_curves"]["da"], color="#93c5fd", linestyle=":", linewidth=1.2, label=f"V2-A H4 FF=ON ({ma_ff['total_return_pct']:+.1f}%, Shp {ma_ff['sharpe_daily_252']:.2f})")
    ax.plot(c["dbh"].index, c["dbh"], color="#9ca3af", linestyle="--", linewidth=1.1, label=f"B&H ({mbh['total_return_pct']:+.1f}%, Shp {mbh['sharpe_daily_252']:.2f})")
    ax.axhline(DEFAULT_INITIAL_EQUITY, color="#6b7280", linewidth=0.7, linestyle=":")
    ax.xaxis.set_major_locator(mdates.YearLocator(1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_ylabel("Equity Harian (USD)")
    ax.set_title("A. Kurva Ekuitas 6 Tahun IS v2.0 (H4 & D1, slip=50 pts/sisi)", fontsize=10.3, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.5)

    # Panel B: Per-Year Return (%)
    ax = axes[0, 1]
    years = [r["year"] for r in primary["by_year"]]
    x = np.arange(len(years))
    ra_y = [r["v2a_h4"]["return_pct"] for r in primary["by_year"]]
    rb_y = [r["v2b_d1"]["return_pct"] for r in primary["by_year"]]
    rc_y = [r["combined_50_50"]["return_pct"] for r in primary["by_year"]]
    ax.bar(x - 0.26, ra_y, width=0.25, color="#1d4ed8", alpha=0.85, label="V2-A H4")
    ax.bar(x, rb_y, width=0.25, color="#0d9488", alpha=0.85, label="V2-B D1")
    ax.bar(x + 0.26, rc_y, width=0.25, color="#7c3aed", alpha=0.90, label="Combined 50/50")
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    all_vals = ra_y + rb_y + rc_y + [0.0]
    span_y = max(max(all_vals) - min(all_vals), 5.0)
    for xi, rc in zip(x, rc_y):
        ax.text(xi + 0.26, rc + (0.03 * span_y if rc >= 0 else -0.04 * span_y), f"{rc:+.1f}%", ha="center", va="bottom" if rc >= 0 else "top", fontsize=6.7, color="#4c1d95", fontweight="bold")
    ax.set_ylim(min(all_vals) - 0.22 * span_y, max(all_vals) + 0.24 * span_y)
    ax.set_xticks(x)
    ax.set_xticklabels([str(y) for y in years])
    ax.set_ylabel("Return Tahunan (%)")
    ax.set_title("B. Return per Tahun (2018-2023 IS v2.0)", fontsize=10.3, fontweight="bold")
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, fontsize=7.8)

    # Panel C: Long vs Short Expectancy (R)
    ax = axes[1, 0]
    cats = ["V2-A H4", "V2-B D1", "Pooled A+B"]
    xc = np.arange(len(cats))
    db_dir = primary["direction_breakdown"]
    long_exp = [db_dir["v2a_h4"]["long"]["expectancy_r"], db_dir["v2b_d1"]["long"]["expectancy_r"], db_dir["pooled_ab"]["long"]["expectancy_r"]]
    short_exp = [db_dir["v2a_h4"]["short"]["expectancy_r"], db_dir["v2b_d1"]["short"]["expectancy_r"], db_dir["pooled_ab"]["short"]["expectancy_r"]]
    long_n = [db_dir["v2a_h4"]["long"]["trades"], db_dir["v2b_d1"]["long"]["trades"], db_dir["pooled_ab"]["long"]["trades"]]
    short_n = [db_dir["v2a_h4"]["short"]["trades"], db_dir["v2b_d1"]["short"]["trades"], db_dir["pooled_ab"]["short"]["trades"]]
    ax.bar(xc - 0.19, long_exp, width=0.36, color="#10b981", alpha=0.88, label="LONG (Exp R)")
    ax.bar(xc + 0.19, short_exp, width=0.36, color="#ef4444", alpha=0.85, label="SHORT (Exp R)")
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    all_d = long_exp + short_exp + [0.0]
    span_d = max(max(all_d) - min(all_d), 0.3)
    for xi, vl, vs, nl, ns in zip(xc, long_exp, short_exp, long_n, short_n):
        ax.text(xi - 0.19, vl + (0.04 * span_d if vl >= 0 else -0.05 * span_d), f"{vl:+.3f}R\n(n={nl})", ha="center", va="bottom" if vl >= 0 else "top", fontsize=7.3)
        ax.text(xi + 0.19, vs + (0.04 * span_d if vs >= 0 else -0.05 * span_d), f"{vs:+.3f}R\n(n={ns})", ha="center", va="bottom" if vs >= 0 else "top", fontsize=7.3)
    ax.set_ylim(min(all_d) - 0.28 * span_d, max(all_d) + 0.30 * span_d)
    ax.set_xticks(xc)
    ax.set_xticklabels(cats)
    ax.set_ylabel("Expectancy (R-multiple)")
    ax.set_title("C. Asimetri Arah LONG vs SHORT (IS v2.0)", fontsize=10.3, fontweight="bold")
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, fontsize=7.9)

    # Panel D: Slippage Stress Test (Combined 50/50)
    ax = axes[1, 1]
    slips = [int(r["slippage_points"]) for r in stress_rows]
    xs = np.arange(len(slips))
    rets_s = [r["combined_return_pct"] for r in stress_rows]
    shps_s = [r["combined_sharpe_daily_252"] for r in stress_rows]
    ax.bar(xs, rets_s, width=0.52, color=["#60a5fa", "#7c3aed", "#f59e0b", "#ef4444"], alpha=0.88, edgecolor="#1f2937", linewidth=0.6)
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    all_s = rets_s + [0.0]
    span_s = max(max(all_s) - min(all_s), 4.0)
    for xi, r, sh in zip(xs, rets_s, shps_s):
        ax.text(xi, r + (0.04 * span_s if r >= 0 else -0.05 * span_s), f"{r:+.2f}%\nShp {sh:.2f}", ha="center", va="bottom" if r >= 0 else "top", fontsize=7.8, fontweight="bold")
    ax.set_ylim(min(all_s) - 0.24 * span_s, max(all_s) + 0.28 * span_s)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{p} pts/sisi" for p in slips])
    ax.set_ylabel("Total Return 6 Tahun (%)")
    ax.set_xlabel("Slippage per Sisi (entry & SL/TRAIL/market exit)")
    ax.set_title("D. Uji Stres Slippage — Combined 50/50 (V2-A + V2-B)", fontsize=10.3, fontweight="bold")

    fig.suptitle(
        f"Fase 3B — V2-A (H4 Chandelier) & V2-B (D1 Turtle S1) di IS v2.0 (2018-2023, Holdout >=2024 Terkunci)",
        fontsize=12.2,
        fontweight="bold",
        y=0.99,
    )
    subtitle = (
        f"H4={len(primary['_curves']['da']):,} sesi hari | Korelasi harian V2-A vs V2-B = "
        f"{primary['combined_50_50']['correlation_daily_all']:+.3f} | Max spread/ATR = {DEFAULT_MAX_SPREAD_ATR_RATIO}"
    )
    fig.text(0.5, 0.952, subtitle, ha="center", fontsize=8.5, color="#4b5563")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_evaluate_v2_is() -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_h1 = load_h1_multiyear_in_sample(H1_MULTIYEAR_PATH, V2_IS_END_UTC)

    df_h4 = resample_ohlcv_causal(df_h1, "4h")
    df_d1 = resample_ohlcv_causal(df_h1, "1D", d1_session_offset_hours=DEFAULT_D1_SESSION_OFFSET_HOURS)

    sig_h4 = generate_h4_chandelier_signals(df_h4, H4ChandelierParams())
    sig_d1 = generate_d1_turtle_s1_signals(df_d1, D1TurtleParams())

    primary = _run_pair(df_h4, sig_h4, df_d1, sig_d1, slippage_points=DEFAULT_SLIPPAGE_POINTS, h4_friday_flat=False)
    h4_ff_on = _run_pair(df_h4, sig_h4, df_d1, sig_d1, slippage_points=DEFAULT_SLIPPAGE_POINTS, h4_friday_flat=True)

    stress_rows: list[dict[str, Any]] = []
    for slip in SLIPPAGE_STRESS_LEVELS:
        rp = primary if slip == DEFAULT_SLIPPAGE_POINTS else _run_pair(df_h4, sig_h4, df_d1, sig_d1, slippage_points=slip, h4_friday_flat=False)
        c = rp["combined_50_50"]
        stress_rows.append(
            {
                "slippage_points": slip,
                "v2a_return_pct": rp["v2a_h4"]["daily_metrics"]["total_return_pct"],
                "v2b_return_pct": rp["v2b_d1"]["daily_metrics"]["total_return_pct"],
                "combined_return_pct": c["daily_metrics"]["total_return_pct"],
                "combined_cagr_pct": c["daily_metrics"]["cagr_pct"],
                "combined_sharpe_daily_252": c["daily_metrics"]["sharpe_daily_252"],
                "combined_max_dd_daily_pct": c["daily_metrics"]["max_drawdown_daily_pct"],
                "pooled_profit_factor": c["pooled_trades"]["profit_factor"],
                "pooled_expectancy_r": c["pooled_trades"]["expectancy_r"],
                "total_cost_money_sum": c["pooled_trades"]["total_cost_money"],
            }
        )

    chart_path = RESULTS_DIR / "v2_higher_tf_is.png"
    _plot_results(primary, h4_ff_on, stress_rows, chart_path)

    def _strip(d: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in d.items() if not k.startswith("_")}

    payload = {
        "segment": "V2_IN_SAMPLE_ONLY",
        "is_lock_end_utc": V2_IS_END_UTC.isoformat(),
        "holdout_status": "LOCKED (>= 2024-01-01 UTC not loaded)",
        "h1_bars": int(len(df_h1)),
        "h4_bars": int(len(df_h4)),
        "d1_bars": int(len(df_d1)),
        "d1_session_offset_hours": DEFAULT_D1_SESSION_OFFSET_HOURS,
        "cost_config": {
            "slippage_points_per_side": DEFAULT_SLIPPAGE_POINTS,
            "commission_per_lot": 0.0,
            "extra_cost_points": 0,
            "max_spread_atr_ratio": DEFAULT_MAX_SPREAD_ATR_RATIO,
        },
        "primary_h4_ff_off": _strip(primary),
        "transparent_h4_ff_on": {
            "v2a_h4": h4_ff_on["v2a_h4"],
            "combined_50_50": h4_ff_on["combined_50_50"],
        },
        "slippage_stress_primary": stress_rows,
        "chart": str(chart_path.relative_to(PROJECT_ROOT)),
    }

    out_json = RESULTS_DIR / "v2_higher_tf_is.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    s = run_evaluate_v2_is()
    p = s["primary_h4_ff_off"]
    print("=== FASE 3B: V2-A (H4) & V2-B (D1) — IS v2.0 (2018-2023 ONLY, HOLDOUT >=2024 TERKUNCI) ===")
    print(f"Bars: H1={s['h1_bars']:,} -> H4={s['h4_bars']:,} | D1={s['d1_bars']:,} (offset=+{s['d1_session_offset_hours']}h)")
    for key, label in (("v2a_h4", "V2-A (H4 Chandelier)"), ("v2b_d1", "V2-B (D1 Turtle S1)")):
        m = p[key]["metrics"]
        dm = p[key]["daily_metrics"]
        print(
            f"[{label}] Gross=${m['gross_pnl_money']:+.2f} Net=${m['net_pnl_money']:+.2f} Cost=${m['total_cost_money']:.2f} "
            f"| Ret={dm['total_return_pct']:+.2f}% CAGR={dm['cagr_pct']:+.2f}% ShpD={dm['sharpe_daily_252']:.3f} DD={dm['max_drawdown_daily_pct']:.2f}% "
            f"| T={m['total_trades']}(L={m['long_trades']},S={m['short_trades']}) WR={m['win_rate_pct']:.1f}% PF={m['profit_factor']} "
            f"Exp={m['expectancy_r']:+.3f}R medR={m['median_r']:+.3f} p90R={m['p90_r']:+.3f} maxR={m['max_r']:+.3f} worstR={m['worst_r']:+.3f} "
            f"hold={m['avg_hold_days']:.1f}d SLg={p[key]['sl_gap_total']} spr/ATR={p[key]['mean_spread_atr_ratio']} exits={m['exit_reasons']} skSpr={m['skipped_spread']}"
        )
    c = p["combined_50_50"]
    pt = c["pooled_trades"]
    cdm = c["daily_metrics"]
    print(
        f"[Combined 50/50] Gross=${pt['gross_pnl_money']:+.2f} Net=${pt['net_pnl_money']:+.2f} Cost=${pt['total_cost_money']:.2f} "
        f"| Ret={cdm['total_return_pct']:+.2f}% CAGR={cdm['cagr_pct']:+.2f}% ShpD={cdm['sharpe_daily_252']:.3f} DD={cdm['max_drawdown_daily_pct']:.2f}% "
        f"| PooledT={pt['trades']} WR={pt['win_rate_pct']:.1f}% PF={pt['profit_factor']} Exp={pt['expectancy_r']:+.3f}R "
        f"medR={pt['median_r']:+.3f} p90R={pt['p90_r']:+.3f} maxR={pt['max_r']:+.3f} worstR={pt['worst_r']:+.3f} "
        f"hold={pt['avg_hold_days']:.1f}d SLg={c['sl_gap_total']} corr={c['correlation_daily_all']:+.4f}"
    )
    bh = p["buy_and_hold"]["daily_metrics"]
    print(f"[Buy & Hold] Ret={bh['total_return_pct']:+.2f}% CAGR={bh['cagr_pct']:+.2f}% ShpD={bh['sharpe_daily_252']:.3f} DD={bh['max_drawdown_daily_pct']:.2f}%")

    ff = s["transparent_h4_ff_on"]
    fm = ff["v2a_h4"]["metrics"]
    fdm = ff["v2a_h4"]["daily_metrics"]
    fc = ff["combined_50_50"]["daily_metrics"]
    print(
        f"[Transparent: H4 FF=ON] V2-A Ret={fdm['total_return_pct']:+.2f}% ShpD={fdm['sharpe_daily_252']:.3f} DD={fdm['max_drawdown_daily_pct']:.2f}% "
        f"worstR={fm['worst_r']:+.3f} SLg={ff['v2a_h4']['sl_gap_total']} FF={fm['exit_reasons'].get('FRIDAY_FLAT', 0)} "
        f"| Comb50/50 Ret={fc['total_return_pct']:+.2f}% ShpD={fc['sharpe_daily_252']:.3f} DD={fc['max_drawdown_daily_pct']:.2f}%"
    )

    print("\n=== LONG VS SHORT ===")
    for k in ("v2a_h4", "v2b_d1", "pooled_ab"):
        print(f"  {k}: L={p['direction_breakdown'][k]['long']} | S={p['direction_breakdown'][k]['short']}")

    print("\n=== PER TAHUN (2018-2023) ===")
    for y in p["by_year"]:
        a, b, co, bhy = y["v2a_h4"], y["v2b_d1"], y["combined_50_50"], y["buy_and_hold"]
        print(
            f"  {y['year']}: A={a['return_pct']:+.2f}%(T={a['trades']},PF={a['profit_factor']}) "
            f"B={b['return_pct']:+.2f}%(T={b['trades']},PF={b['profit_factor']}) | "
            f"Comb={co['return_pct']:+.2f}%(Shp={co['sharpe_daily_252']:.2f},DD={co['max_dd_pct']:.2f}%,PF={co['profit_factor']},Exp={co['expectancy_r']:+.3f}R) "
            f"| B&H={bhy['return_pct']:+.2f}%"
        )

    print("\n=== UJI STRES SLIPPAGE (Combined 50/50, H4 FF=OFF) ===")
    for r in s["slippage_stress_primary"]:
        print(
            f"  slip={r['slippage_points']:5.0f} pts/sisi | A={r['v2a_return_pct']:+.2f}% B={r['v2b_return_pct']:+.2f}% "
            f"Comb={r['combined_return_pct']:+.2f}% ShpD={r['combined_sharpe_daily_252']:.3f} DD={r['combined_max_dd_daily_pct']:.2f}% "
            f"PF={r['pooled_profit_factor']} Exp={r['pooled_expectancy_r']:+.3f}R Cost=${r['total_cost_money_sum']:.2f}"
        )
    print(f"Chart: {s['chart']}")


if __name__ == "__main__":
    main()
