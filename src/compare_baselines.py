"""In-Sample sanity check and comparison: Baseline A (Breakout) vs Baseline B (Pullback).

Does NOT modify ``src/backtest.py`` or ``src/risk_manager.py``.
Strictly locked to In-Sample bars (``<= 2026-06-30 23:00 UTC``).
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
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
        DEFAULT_EXTRA_COST_POINTS,
        DEFAULT_INITIAL_EQUITY,
        H1_PATH,
        IS_END_UTC,
        RESULTS_DIR,
        load_h1_in_sample,
        run_backtest,
    )
    from .risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from .strategy_baseline import BaselineParams, generate_baseline_signals
    from .strategy_pullback import PullbackParams, generate_pullback_signals
except ImportError:
    from backtest import (
        BacktestConfig,
        DEFAULT_EXTRA_COST_POINTS,
        DEFAULT_INITIAL_EQUITY,
        H1_PATH,
        IS_END_UTC,
        RESULTS_DIR,
        load_h1_in_sample,
        run_backtest,
    )
    from risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from strategy_baseline import BaselineParams, generate_baseline_signals
    from strategy_pullback import PullbackParams, generate_pullback_signals

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _daily_equity(equity_curve: pd.Series, times: pd.Series) -> pd.Series:
    """Resample mark-to-market hourly equity to UTC trading days (no weekend fill)."""
    eq = pd.Series(equity_curve.to_numpy(dtype=float), index=pd.DatetimeIndex(times))
    return eq.resample("1D").last().dropna()


def _daily_metrics(daily_eq: pd.Series) -> dict[str, Any]:
    start_eq = float(daily_eq.iloc[0])
    end_eq = float(daily_eq.iloc[-1])
    total_ret = (end_eq / start_eq) - 1.0

    elapsed_days = (daily_eq.index[-1] - daily_eq.index[0]).total_seconds() / 86_400.0
    elapsed_years = elapsed_days / 365.25 if elapsed_days > 0 else 0.0
    cagr = ((end_eq / start_eq) ** (1.0 / elapsed_years) - 1.0) if (elapsed_years > 0 and end_eq > 0) else 0.0

    daily_rets = daily_eq.pct_change().dropna()
    days_per_year_obs = len(daily_rets) / elapsed_years if elapsed_years > 0 else 0.0
    std = float(daily_rets.std(ddof=1)) if len(daily_rets) > 1 else 0.0
    mean = float(daily_rets.mean()) if len(daily_rets) > 0 else 0.0

    sharpe_252 = (mean / std) * math.sqrt(252.0) if std > 0 else 0.0
    sharpe_obs = (mean / std) * math.sqrt(days_per_year_obs) if (std > 0 and days_per_year_obs > 0) else 0.0

    peak = daily_eq.cummax()
    dd = (daily_eq - peak) / peak
    max_dd = float(abs(dd.min()))

    return {
        "days_observed": int(len(daily_eq)),
        "daily_returns_count": int(len(daily_rets)),
        "days_per_year_obs": round(days_per_year_obs, 2),
        "total_return_pct": round(total_ret * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "sharpe_daily_252": round(sharpe_252, 3),
        "sharpe_daily_obs": round(sharpe_obs, 3),
        "max_drawdown_daily_pct": round(max_dd * 100.0, 2),
    }


def _audit_baseline_a_trades(trades: list[Any], times: pd.Series, equity_curve: pd.Series) -> dict[str, Any]:
    """Verify exact R-multiple math, TP_GAP/SL_GAP attribution, and Sharpe annualization."""
    regular_tp_r = [t.r_multiple for t in trades if t.exit_reason == "TP"]
    regular_sl_r = [t.r_multiple for t in trades if t.exit_reason == "SL"]
    tp_gap_trades = [
        {
            "direction": t.direction,
            "entry_time": t.entry_time.isoformat(),
            "exit_time": t.exit_time.isoformat(),
            "entry_price": round(t.entry_price, 3),
            "tp_price": round(t.tp_price, 3),
            "exit_price": round(t.exit_price, 3),
            "lots": t.lots,
            "pnl_money": round(t.pnl_money, 2),
            "r_multiple": round(t.r_multiple, 4),
            "total_cost_money": round(t.total_cost_money, 2),
        }
        for t in trades
        if t.exit_reason == "TP_GAP"
    ]
    sl_gap_trades = [
        {
            "direction": t.direction,
            "entry_time": t.entry_time.isoformat(),
            "exit_time": t.exit_time.isoformat(),
            "entry_price": round(t.entry_price, 3),
            "sl_price": round(t.sl_price, 3),
            "exit_price": round(t.exit_price, 3),
            "lots": t.lots,
            "pnl_money": round(t.pnl_money, 2),
            "r_multiple": round(t.r_multiple, 4),
            "total_cost_money": round(t.total_cost_money, 2),
        }
        for t in trades
        if t.exit_reason == "SL_GAP"
    ]

    # Exact hourly annualization parameters used by `src/backtest.py`.
    rets_h = equity_curve.pct_change().dropna()
    elapsed_days = (times.iloc[-1] - times.iloc[0]).total_seconds() / 86_400.0
    elapsed_years = elapsed_days / 365.25
    bars_per_year = len(rets_h) / elapsed_years
    hourly_std = float(rets_h.std(ddof=1))
    hourly_mean = float(rets_h.mean())
    hourly_sharpe = (hourly_mean / hourly_std) * math.sqrt(bars_per_year) if hourly_std > 0 else 0.0

    # Check exact cost consistency: sum of (pnl_money) == net equity change.
    sum_pnl = sum(t.pnl_money for t in trades)
    equity_delta = float(equity_curve.iloc[-1] - equity_curve.iloc[0])

    return {
        "regular_tp_count": len(regular_tp_r),
        "regular_tp_r_min": round(min(regular_tp_r), 6) if regular_tp_r else None,
        "regular_tp_r_max": round(max(regular_tp_r), 6) if regular_tp_r else None,
        "regular_sl_count": len(regular_sl_r),
        "regular_sl_r_min": round(min(regular_sl_r), 6) if regular_sl_r else None,
        "regular_sl_r_max": round(max(regular_sl_r), 6) if regular_sl_r else None,
        "tp_gap_trades": tp_gap_trades,
        "sl_gap_trades": sl_gap_trades,
        "pnl_sum_vs_equity_delta_diff": round(sum_pnl - equity_delta, 6),
        "all_costs_non_negative": all(t.total_cost_money >= 0 for t in trades),
        "hourly_sharpe_formula": {
            "n_hourly_returns": int(len(rets_h)),
            "elapsed_days": round(elapsed_days, 2),
            "elapsed_years": round(elapsed_years, 4),
            "bars_per_year_used": round(bars_per_year, 2),
            "sqrt_bars_per_year": round(math.sqrt(bars_per_year), 3),
            "hourly_mean_bps": round(hourly_mean * 10_000.0, 5),
            "hourly_std_bps": round(hourly_std * 10_000.0, 5),
            "sharpe_hourly": round(hourly_sharpe, 3),
        },
    }


def _plot_comparison(
    daily_a: pd.Series,
    daily_b: pd.Series,
    daily_comb: pd.Series,
    daily_bh: pd.Series,
    summary: dict[str, Any],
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
            "font.size": 9.5,
        }
    )

    def _dd(s: pd.Series) -> pd.Series:
        return ((s - s.cummax()) / s.cummax()) * 100.0

    ma = summary["baseline_a"]["metrics"]
    mb = summary["baseline_b"]["metrics"]
    da = summary["baseline_a"]["daily_metrics"]
    db = summary["baseline_b"]["daily_metrics"]
    dc = summary["combined_50_50"]["daily_metrics"]
    dbh = summary["buy_and_hold"]["daily_metrics"]
    corr = summary["correlation"]["daily_ret_corr_all_days"]

    fig, axes = plt.subplots(2, 1, figsize=(12.0, 7.8), sharex=True, gridspec_kw={"height_ratios": [1.6, 1.0]})

    ax1 = axes[0]
    ax1.plot(daily_a.index, daily_a, color="#1d4ed8", linewidth=1.8, label=f"A: Breakout ({ma['total_return_pct']:+.2f}%, PF {ma['profit_factor']}, ShpD {da['sharpe_daily_252']:.2f})")
    ax1.plot(daily_b.index, daily_b, color="#0d9488", linewidth=1.8, label=f"B: Pullback ({mb['total_return_pct']:+.2f}%, PF {mb['profit_factor']}, ShpD {db['sharpe_daily_252']:.2f})")
    ax1.plot(daily_comb.index, daily_comb, color="#7c3aed", linewidth=2.1, label=f"Combined 50/50 ({dc['total_return_pct']:+.2f}%, ShpD {dc['sharpe_daily_252']:.2f}, DD -{dc['max_drawdown_daily_pct']:.2f}%)")
    ax1.plot(daily_bh.index, daily_bh, color="#9ca3af", linewidth=1.15, linestyle="--", label=f"Buy & Hold ({dbh['total_return_pct']:+.2f}%, ShpD {dbh['sharpe_daily_252']:.2f})")
    ax1.axhline(DEFAULT_INITIAL_EQUITY, color="#111827", linewidth=0.7, linestyle=":")
    ax1.set_ylabel("Equity Harian (USD)")
    ax1.set_title(
        "Perbandingan Baseline A (Breakout) vs Baseline B (Pullback) vs Combined 50/50 — In-Sample Only",
        fontsize=12.0,
        fontweight="bold",
        pad=14,
    )
    subtitle = (
        f"{daily_a.index[0].strftime('%Y-%m-%d')} s.d. {daily_a.index[-1].strftime('%Y-%m-%d')} UTC "
        f"| OOS Terkunci (>= 2026-07-01) | Korelasi Return Harian A vs B = {corr:+.3f}"
    )
    ax1.text(0.5, 1.015, subtitle, transform=ax1.transAxes, ha="center", fontsize=8.6, color="#4b5563")
    ax1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, fontsize=8.3)

    ax2 = axes[1]
    ax2.plot(daily_a.index, _dd(daily_a), color="#1d4ed8", linewidth=1.25, label=f"A DD (Max -{da['max_drawdown_daily_pct']:.2f}%)")
    ax2.plot(daily_b.index, _dd(daily_b), color="#0d9488", linewidth=1.25, label=f"B DD (Max -{db['max_drawdown_daily_pct']:.2f}%)")
    ax2.fill_between(daily_comb.index, _dd(daily_comb), 0, color="#7c3aed", alpha=0.22, label=f"Combined 50/50 DD (Max -{dc['max_drawdown_daily_pct']:.2f}%)")
    ax2.plot(daily_comb.index, _dd(daily_comb), color="#6d28d9", linewidth=1.4)
    ax2.plot(daily_bh.index, _dd(daily_bh), color="#9ca3af", linewidth=1.0, linestyle="--", label=f"Buy & Hold DD (Max -{dbh['max_drawdown_daily_pct']:.2f}%)")
    ax2.set_ylabel("Drawdown Harian (%)")
    ax2.set_xlabel("Tanggal (UTC)")
    ax2.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax2.tick_params(axis="x", rotation=25)
    ax2.legend(loc="lower left", ncol=2, frameon=True, facecolor="white", framealpha=0.92, fontsize=8.1)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_comparison_is() -> dict[str, Any]:
    """Run Baseline A, Baseline B, and 50/50 Combined comparison strictly on IS data."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_is = load_h1_in_sample(H1_PATH, IS_END_UTC)

    config = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=DEFAULT_EXTRA_COST_POINTS,
        risk=RiskConfig(risk_per_trade_pct=0.005, max_daily_loss_pct=0.020, max_spread_points=300),
    )

    params_a = BaselineParams()
    sig_a = generate_baseline_signals(df_is, params_a)
    res_a = run_backtest(df_is, sig_a, EXNESS_XAUUSDM_SPEC, config)

    params_b = PullbackParams()
    sig_b = generate_pullback_signals(df_is, params_b)
    res_b = run_backtest(df_is, sig_b, EXNESS_XAUUSDM_SPEC, config)

    audit_a = _audit_baseline_a_trades(res_a["trades"], res_a["times"], res_a["equity_curve"])

    daily_a = _daily_equity(res_a["equity_curve"], res_a["times"])
    daily_b = _daily_equity(res_b["equity_curve"], res_b["times"])
    daily_bh = _daily_equity(res_a["buy_and_hold_curve"], res_a["times"])

    ret_a = daily_a.pct_change().dropna()
    ret_b = daily_b.pct_change().dropna()
    aligned = pd.DataFrame({"a": ret_a, "b": ret_b}).dropna()

    comb_rets = 0.5 * aligned["a"] + 0.5 * aligned["b"]
    daily_comb = pd.Series(
        [DEFAULT_INITIAL_EQUITY] + list(DEFAULT_INITIAL_EQUITY * (1.0 + comb_rets).cumprod()),
        index=daily_a.index,
        name="combined_50_50",
    )

    # Also compute active-day correlation (days where at least one sleeve moved).
    active_mask = (aligned["a"].abs() > 1e-12) | (aligned["b"].abs() > 1e-12)
    both_active_mask = (aligned["a"].abs() > 1e-12) & (aligned["b"].abs() > 1e-12)
    corr_all = float(aligned["a"].corr(aligned["b"]))
    corr_active = float(aligned.loc[active_mask, "a"].corr(aligned.loc[active_mask, "b"])) if active_mask.sum() > 2 else 0.0
    corr_both = float(aligned.loc[both_active_mask, "a"].corr(aligned.loc[both_active_mask, "b"])) if both_active_mask.sum() > 2 else 0.0

    # Hourly-level correlation & Combined curve for direct apples-to-apples hourly Sharpe.
    ret_ha = res_a["equity_curve"].pct_change().dropna()
    ret_hb = res_b["equity_curve"].pct_change().dropna()
    corr_hourly = float(ret_ha.corr(ret_hb))
    comb_h_rets = 0.5 * ret_ha + 0.5 * ret_hb
    eq_h_comb = pd.Series(
        [DEFAULT_INITIAL_EQUITY] + list(DEFAULT_INITIAL_EQUITY * (1.0 + comb_h_rets).cumprod()),
        index=res_a["times"].index,
    )
    elapsed_years = (res_a["times"].iloc[-1] - res_a["times"].iloc[0]).total_seconds() / (365.25 * 86_400.0)
    comb_h_sharpe = (
        float(comb_h_rets.mean() / comb_h_rets.std(ddof=1)) * math.sqrt(len(comb_h_rets) / elapsed_years)
        if comb_h_rets.std(ddof=1) > 0
        else 0.0
    )
    comb_h_dd = float(abs(((eq_h_comb - eq_h_comb.cummax()) / eq_h_comb.cummax()).min()))

    # Direct sub-period diagnostic (same IS halves? Keep purely descriptive across 2025 vs 2026 H1).
    entry_days_a = {t.entry_time.date() for t in res_a["trades"]}
    entry_days_b = {t.entry_time.date() for t in res_b["trades"]}

    summary: dict[str, Any] = {
        "segment": "IN_SAMPLE_ONLY",
        "is_lock_end_utc": IS_END_UTC.isoformat(),
        "bars": int(len(df_is)),
        "start_utc": df_is["time"].iloc[0].isoformat(),
        "end_utc": df_is["time"].iloc[-1].isoformat(),
        "sanity_check_baseline_a": audit_a,
        "baseline_a": {
            "name": "Baseline A — H1 Session Trend-Breakout",
            "params": asdict(params_a),
            "metrics": res_a["metrics"],
            "daily_metrics": _daily_metrics(daily_a),
        },
        "baseline_b": {
            "name": "Baseline B — H1 Confirmed Trend-Pullback",
            "params": asdict(params_b),
            "metrics": res_b["metrics"],
            "daily_metrics": _daily_metrics(daily_b),
        },
        "combined_50_50": {
            "allocation": "50% Breakout + 50% Pullback (average daily returns, equiv. 0.25% risk/sleeve on total equity)",
            "final_equity": round(float(daily_comb.iloc[-1]), 2),
            "hourly_sharpe": round(comb_h_sharpe, 3),
            "hourly_max_drawdown_pct": round(comb_h_dd * 100.0, 2),
            "daily_metrics": _daily_metrics(daily_comb),
        },
        "buy_and_hold": {
            "hourly_metrics": res_a["metrics"]["buy_and_hold"],
            "daily_metrics": _daily_metrics(daily_bh),
        },
        "correlation": {
            "daily_ret_corr_all_days": round(corr_all, 4),
            "daily_ret_corr_any_active_day": round(corr_active, 4),
            "daily_ret_corr_both_active_days": round(corr_both, 4),
            "hourly_ret_corr": round(corr_hourly, 4),
            "any_active_days_count": int(active_mask.sum()),
            "both_active_days_count": int(both_active_mask.sum()),
            "unique_entry_days_a": len(entry_days_a),
            "unique_entry_days_b": len(entry_days_b),
            "shared_entry_days": len(entry_days_a & entry_days_b),
        },
    }

    chart_path = RESULTS_DIR / "baseline_breakout_vs_pullback_is.png"
    _plot_comparison(daily_a, daily_b, daily_comb, daily_bh, summary, chart_path)
    summary["chart"] = str(chart_path.relative_to(PROJECT_ROOT))

    json_path = RESULTS_DIR / "baseline_breakout_vs_pullback_is_summary.json"
    json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    s = run_comparison_is()
    au = s["sanity_check_baseline_a"]
    print("=== SANITY CHECK BASELINE A ===")
    print(f"Regular TP ({au['regular_tp_count']}): R min={au['regular_tp_r_min']}, max={au['regular_tp_r_max']}")
    print(f"Regular SL ({au['regular_sl_count']}): R min={au['regular_sl_r_min']}, max={au['regular_sl_r_max']}")
    print(f"TP_GAP ({len(au['tp_gap_trades'])}): {au['tp_gap_trades']}")
    print(f"SL_GAP ({len(au['sl_gap_trades'])}): {au['sl_gap_trades']}")
    print(f"PnL sum - Equity delta diff: {au['pnl_sum_vs_equity_delta_diff']} | all_costs>=0: {au['all_costs_non_negative']}")
    print(f"Hourly Sharpe formula: {au['hourly_sharpe_formula']}")

    print("\n=== PERBANDINGAN IS (<= 2026-06-30 23:00 UTC, OOS TERKUNCI) ===")
    for key in ("baseline_a", "baseline_b"):
        m = s[key]["metrics"]
        dm = s[key]["daily_metrics"]
        print(
            f"[{s[key]['name']}] Ret={m['total_return_pct']:+.2f}% | CAGR={m['cagr_pct']:+.2f}% | "
            f"Trades={m['total_trades']} (L={m['long_trades']},S={m['short_trades']}) | WR={m['win_rate_pct']:.2f}% | "
            f"PF={m['profit_factor']} | Exp={m['expectancy_r']:+.3f}R | "
            f"ShpH={m['sharpe_ratio']:.3f} | ShpD252={dm['sharpe_daily_252']:.3f} | ShpDObs={dm['sharpe_daily_obs']:.3f} | "
            f"DD_H={m['max_drawdown_pct']:.2f}% | DD_D={dm['max_drawdown_daily_pct']:.2f}% | Cost=${m['total_cost_money']:.2f}"
        )
    c = s["combined_50_50"]
    cdm = c["daily_metrics"]
    print(
        f"[Combined 50/50] Ret={cdm['total_return_pct']:+.2f}% | CAGR={cdm['cagr_pct']:+.2f}% | "
        f"ShpH={c['hourly_sharpe']:.3f} | ShpD252={cdm['sharpe_daily_252']:.3f} | ShpDObs={cdm['sharpe_daily_obs']:.3f} | "
        f"DD_H={c['hourly_max_drawdown_pct']:.2f}% | DD_D={cdm['max_drawdown_daily_pct']:.2f}%"
    )
    bh = s["buy_and_hold"]
    print(
        f"[Buy & Hold] Ret={bh['hourly_metrics']['total_return_pct']:+.2f}% | "
        f"ShpH={bh['hourly_metrics']['sharpe_ratio']:.3f} | ShpD252={bh['daily_metrics']['sharpe_daily_252']:.3f} | "
        f"DD_H={bh['hourly_metrics']['max_drawdown_pct']:.2f}% | DD_D={bh['daily_metrics']['max_drawdown_daily_pct']:.2f}%"
    )
    print(f"Correlation: {s['correlation']}")
    print(f"Chart: {s['chart']}")


if __name__ == "__main__":
    main()
