"""One-shot Out-of-Sample (OOS) evaluator for Frozen v1.0 (Combined 50/50 + Friday flat).

Safety gate:
- Refuses to run unless ``--confirm-unlock-oos`` is explicitly passed on the CLI.
- Does NOT modify ``strategy_baseline.py``, ``strategy_pullback.py``, ``risk_manager.py``,
  or ``backtest.py``.
- Warms up purely causal indicators on prior history (zero fitting), skips a 48-bar H1
  embargo after ``2026-07-01 00:00 UTC``, and starts completely flat with fresh equity.
"""

from __future__ import annotations

import argparse
import json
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
        DEFAULT_EXTRA_COST_POINTS,
        DEFAULT_INITIAL_EQUITY,
        H1_PATH,
        RESULTS_DIR,
        run_backtest,
    )
    from .compare_baselines import _daily_equity, _daily_metrics
    from .risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from .strategy_baseline import BaselineParams, generate_baseline_signals
    from .strategy_pullback import PullbackParams, generate_pullback_signals
except ImportError:
    from backtest import (
        BacktestConfig,
        DEFAULT_EXTRA_COST_POINTS,
        DEFAULT_INITIAL_EQUITY,
        H1_PATH,
        RESULTS_DIR,
        run_backtest,
    )
    from compare_baselines import _daily_equity, _daily_metrics
    from risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from strategy_baseline import BaselineParams, generate_baseline_signals
    from strategy_pullback import PullbackParams, generate_pullback_signals

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OOS_BOUNDARY_UTC = pd.Timestamp("2026-07-01T00:00:00+00:00")
EMBARGO_BARS_H1 = 48
COST_SENSITIVITY_POINTS: tuple[int, ...] = (0, 100, 200, 300)
IS_SUMMARY_PATH = RESULTS_DIR / "meta_labeling_and_weekend_is_summary.json"


def _load_full_h1_sorted(path: Path = H1_PATH) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Dataset H1 tidak ditemukan: {path}")
    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)


def _pooled_trade_metrics(trades_a: list[Any], trades_b: list[Any]) -> dict[str, Any]:
    pooled = list(trades_a) + list(trades_b)
    if not pooled:
        return {
            "total_trades": 0,
            "long_trades": 0,
            "short_trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": None,
            "expectancy_r": 0.0,
            "worst_trade_r": 0.0,
            "best_trade_r": 0.0,
            "total_cost_money": 0.0,
            "sl_gap_count": 0,
            "tp_gap_count": 0,
            "friday_flat_exits": 0,
        }

    pnls = np.array([t.pnl_money for t in pooled], dtype=float)
    r_mults = np.array([t.r_multiple for t in pooled], dtype=float)
    wins = pnls[pnls > 0]
    losses = pnls[pnls <= 0]
    gross_profit = float(wins.sum()) if len(wins) else 0.0
    gross_loss = float(abs(losses.sum())) if len(losses) else 0.0
    pf = round(gross_profit / gross_loss, 3) if gross_loss > 0 else (None if gross_profit == 0 else float("inf"))

    reasons: dict[str, int] = {}
    for t in pooled:
        reasons[t.exit_reason] = reasons.get(t.exit_reason, 0) + 1

    return {
        "total_trades": len(pooled),
        "long_trades": sum(1 for t in pooled if t.direction == 1),
        "short_trades": sum(1 for t in pooled if t.direction == -1),
        "win_rate_pct": round(float((pnls > 0).mean() * 100.0), 2),
        "profit_factor": pf,
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "expectancy_r": round(float(r_mults.mean()), 3),
        "worst_trade_r": round(float(r_mults.min()), 3),
        "best_trade_r": round(float(r_mults.max()), 3),
        "total_cost_money": round(sum(t.total_cost_money for t in pooled), 2),
        "exit_reasons": reasons,
        "sl_gap_count": int(reasons.get("SL_GAP", 0)),
        "tp_gap_count": int(reasons.get("TP_GAP", 0)),
        "friday_flat_exits": int(reasons.get("FRIDAY_FLAT", 0)),
    }


def _run_pair(
    df_oos: pd.DataFrame,
    sig_a_oos: pd.DataFrame,
    sig_b_oos: pd.DataFrame,
    extra_cost_points: int,
    friday_flat_enabled: bool,
) -> dict[str, Any]:
    cfg = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=extra_cost_points,
        risk=RiskConfig(risk_per_trade_pct=0.005, max_daily_loss_pct=0.020, max_spread_points=300),
        friday_flat_enabled=friday_flat_enabled,
    )
    res_a = run_backtest(df_oos, sig_a_oos, EXNESS_XAUUSDM_SPEC, cfg)
    res_b = run_backtest(df_oos, sig_b_oos, EXNESS_XAUUSDM_SPEC, cfg)

    daily_a = _daily_equity(res_a["equity_curve"], res_a["times"])
    daily_b = _daily_equity(res_b["equity_curve"], res_b["times"])
    daily_bh = _daily_equity(res_a["buy_and_hold_curve"], res_a["times"])

    ret_a = daily_a.pct_change().dropna()
    ret_b = daily_b.pct_change().dropna()
    aligned = pd.DataFrame({"a": ret_a, "b": ret_b}).dropna()
    comb_d_rets = 0.5 * aligned["a"] + 0.5 * aligned["b"]
    daily_comb = pd.Series(
        [DEFAULT_INITIAL_EQUITY] + list(DEFAULT_INITIAL_EQUITY * (1.0 + comb_d_rets).cumprod()),
        index=daily_a.index,
    )

    # Hourly Combined curve for apples-to-apples hourly Sharpe & Max DD.
    ret_ha = res_a["equity_curve"].pct_change().dropna()
    ret_hb = res_b["equity_curve"].pct_change().dropna()
    comb_h_rets = 0.5 * ret_ha + 0.5 * ret_hb
    eq_h_comb = pd.Series(
        [DEFAULT_INITIAL_EQUITY] + list(DEFAULT_INITIAL_EQUITY * (1.0 + comb_h_rets).cumprod()),
        index=res_a["times"].index,
    )
    elapsed_years = (res_a["times"].iloc[-1] - res_a["times"].iloc[0]).total_seconds() / (365.25 * 86_400.0)
    comb_h_std = float(comb_h_rets.std(ddof=1))
    comb_h_sharpe = (
        float(comb_h_rets.mean() / comb_h_std) * float(np.sqrt(len(comb_h_rets) / elapsed_years))
        if (comb_h_std > 0 and elapsed_years > 0)
        else 0.0
    )
    comb_h_dd = float(abs(((eq_h_comb - eq_h_comb.cummax()) / eq_h_comb.cummax()).min()))

    active_mask = (aligned["a"].abs() > 1e-12) | (aligned["b"].abs() > 1e-12)
    both_active_mask = (aligned["a"].abs() > 1e-12) & (aligned["b"].abs() > 1e-12)
    entry_days_a = {t.entry_time.date() for t in res_a["trades"]}
    entry_days_b = {t.entry_time.date() for t in res_b["trades"]}

    pooled = _pooled_trade_metrics(res_a["trades"], res_b["trades"])
    return {
        "baseline_a": {
            "metrics": res_a["metrics"],
            "daily_metrics": _daily_metrics(daily_a),
            "worst_trade_r": round(min((t.r_multiple for t in res_a["trades"]), default=0.0), 3),
        },
        "baseline_b": {
            "metrics": res_b["metrics"],
            "daily_metrics": _daily_metrics(daily_b),
            "worst_trade_r": round(min((t.r_multiple for t in res_b["trades"]), default=0.0), 3),
        },
        "combined_50_50": {
            "final_equity": round(float(daily_comb.iloc[-1]), 2),
            "hourly_sharpe": round(comb_h_sharpe, 3),
            "hourly_max_drawdown_pct": round(comb_h_dd * 100.0, 2),
            "daily_metrics": _daily_metrics(daily_comb),
            "pooled_trades": pooled,
            "daily_breaker_trips_total": int(
                res_a["metrics"]["daily_breaker_trips"] + res_b["metrics"]["daily_breaker_trips"]
            ),
            "skipped_min_lot_total": int(
                res_a["metrics"]["skipped_min_lot"] + res_b["metrics"]["skipped_min_lot"]
            ),
        },
        "buy_and_hold": {
            "hourly_metrics": res_a["metrics"]["buy_and_hold"],
            "daily_metrics": _daily_metrics(daily_bh),
        },
        "correlation": {
            "daily_ret_corr_all_days": round(float(aligned["a"].corr(aligned["b"])), 4),
            "daily_ret_corr_any_active_day": (
                round(float(aligned.loc[active_mask, "a"].corr(aligned.loc[active_mask, "b"])), 4)
                if active_mask.sum() > 2
                else 0.0
            ),
            "daily_ret_corr_both_active_days": (
                round(float(aligned.loc[both_active_mask, "a"].corr(aligned.loc[both_active_mask, "b"])), 4)
                if both_active_mask.sum() > 2
                else 0.0
            ),
            "hourly_ret_corr": round(float(ret_ha.corr(ret_hb)), 4),
            "shared_entry_days": len(entry_days_a & entry_days_b),
            "unique_entry_days_a": len(entry_days_a),
            "unique_entry_days_b": len(entry_days_b),
        },
        "_curves": {
            "daily_a": daily_a,
            "daily_b": daily_b,
            "daily_comb": daily_comb,
            "daily_bh": daily_bh,
        },
    }


def _evaluate_criteria(combined: dict[str, Any]) -> dict[str, Any]:
    dm = combined["daily_metrics"]
    pt = combined["pooled_trades"]
    checks = {
        "total_return_gt_0": {
            "threshold": "> 0.0%",
            "actual": f"{dm['total_return_pct']:+.2f}%",
            "passed": bool(dm["total_return_pct"] > 0.0),
        },
        "pooled_profit_factor_ge_1_15": {
            "threshold": ">= 1.15",
            "actual": pt["profit_factor"],
            "passed": bool(pt["profit_factor"] is not None and pt["profit_factor"] >= 1.15),
        },
        "sharpe_daily_252_ge_0_80": {
            "threshold": ">= 0.80",
            "actual": dm["sharpe_daily_252"],
            "passed": bool(dm["sharpe_daily_252"] >= 0.80),
        },
        "max_dd_daily_le_8_0": {
            "threshold": "<= 8.0%",
            "actual": f"{dm['max_drawdown_daily_pct']:.2f}%",
            "passed": bool(dm["max_drawdown_daily_pct"] <= 8.0),
        },
        "worst_single_trade_r_ge_neg_1_5": {
            "threshold": ">= -1.50R",
            "actual": f"{pt['worst_trade_r']:+.3f}R",
            "passed": bool(pt["worst_trade_r"] >= -1.50),
        },
    }
    overall = "PASS" if all(c["passed"] for c in checks.values()) else "FAIL"
    return {"overall": overall, "checks": checks}


def _plot_oos(
    primary: dict[str, Any],
    cost_rows: list[dict[str, Any]],
    is_comb_on: dict[str, Any] | None,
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
            "font.size": 9.3,
        }
    )

    def _dd(s: pd.Series) -> pd.Series:
        return ((s - s.cummax()) / s.cummax()) * 100.0

    curves = primary["_curves"]
    da, db, dc, dbh = curves["daily_a"], curves["daily_b"], curves["daily_comb"], curves["daily_bh"]
    ma = primary["baseline_a"]["daily_metrics"]
    mb = primary["baseline_b"]["daily_metrics"]
    mc = primary["combined_50_50"]["daily_metrics"]
    mbh = primary["buy_and_hold"]["daily_metrics"]

    fig, axes = plt.subplots(2, 2, figsize=(12.8, 8.4))

    # Panel A: OOS Equity curves
    ax = axes[0, 0]
    ax.plot(da.index, da, color="#1d4ed8", linewidth=1.6, label=f"A: Breakout ({ma['total_return_pct']:+.2f}%, ShpD {ma['sharpe_daily_252']:.2f})")
    ax.plot(db.index, db, color="#0d9488", linewidth=1.6, label=f"B: Pullback ({mb['total_return_pct']:+.2f}%, ShpD {mb['sharpe_daily_252']:.2f})")
    ax.plot(dc.index, dc, color="#7c3aed", linewidth=2.2, label=f"Combined 50/50 ({mc['total_return_pct']:+.2f}%, ShpD {mc['sharpe_daily_252']:.2f})")
    ax.plot(dbh.index, dbh, color="#9ca3af", linewidth=1.15, linestyle="--", label=f"Buy & Hold ({mbh['total_return_pct']:+.2f}%, ShpD {mbh['sharpe_daily_252']:.2f})")
    ax.axhline(DEFAULT_INITIAL_EQUITY, color="#111827", linewidth=0.7, linestyle=":")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=22)
    ax.set_ylabel("Equity Harian OOS (USD)")
    ax.set_title("A. Kurva Ekuitas One-Shot OOS (Friday Flat ON, +100 pts)", fontsize=10.4, fontweight="bold")
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.9)

    # Panel B: OOS Daily Drawdown
    ax = axes[0, 1]
    ax.plot(da.index, _dd(da), color="#1d4ed8", linewidth=1.2, label=f"A DD (Max -{ma['max_drawdown_daily_pct']:.2f}%)")
    ax.plot(db.index, _dd(db), color="#0d9488", linewidth=1.2, label=f"B DD (Max -{mb['max_drawdown_daily_pct']:.2f}%)")
    ax.fill_between(dc.index, _dd(dc), 0, color="#7c3aed", alpha=0.22, label=f"Combined DD (Max -{mc['max_drawdown_daily_pct']:.2f}%)")
    ax.plot(dc.index, _dd(dc), color="#6d28d9", linewidth=1.5)
    ax.plot(dbh.index, _dd(dbh), color="#9ca3af", linewidth=1.0, linestyle="--", label=f"Buy & Hold DD (Max -{mbh['max_drawdown_daily_pct']:.2f}%)")
    ax.axhline(-8.0, color="#dc2626", linewidth=0.9, linestyle=":", label="Batas Lulus (-8.0%)")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=22)
    ax.set_ylabel("Drawdown Harian (%)")
    ax.set_title("B. Drawdown Harian OOS", fontsize=10.4, fontweight="bold")
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.8)

    # Panel C: Cost sensitivity (Combined 50/50)
    ax = axes[1, 0]
    pts = [r["extra_cost_points"] for r in cost_rows]
    x = np.arange(len(pts))
    rets = [r["combined_return_pct"] for r in cost_rows]
    shps = [r["combined_sharpe_daily_252"] for r in cost_rows]
    bars = ax.bar(x, rets, width=0.52, color=["#60a5fa", "#7c3aed", "#a78bfa", "#c4b5fd"], edgecolor="#4c1d95", linewidth=0.6)
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    for xi, r, sh in zip(x, rets, shps):
        va = "bottom" if r >= 0 else "top"
        offset = max(abs(max(rets, default=1.0) - min(rets, default=-1.0)) * 0.04, 0.25)
        y_txt = r + offset if r >= 0 else r - offset
        ax.text(xi, y_txt, f"{r:+.2f}%\nShp {sh:.2f}", ha="center", va=va, fontsize=7.8, fontweight="bold")
    y_min = min(min(rets), 0.0)
    y_max = max(max(rets), 0.0)
    span = max(y_max - y_min, 2.0)
    ax.set_ylim(y_min - 0.30 * span, y_max + 0.35 * span)
    ax.set_xticks(x)
    ax.set_xticklabels([f"+{p} pts" for p in pts])
    ax.set_ylabel("Total Return Combined (%)")
    ax.set_xlabel("Buffer Biaya Tambahan (di atas spread aktual)")
    ax.set_title("C. Sensitivitas Biaya OOS — Combined 50/50 (Pelaporan)", fontsize=10.4, fontweight="bold")

    # Panel D: IS vs OOS comparison (Combined 50/50 Friday flat ON)
    ax = axes[1, 1]
    if is_comb_on is not None:
        metric_labels = ["CAGR (%)", "Sharpe Daily\n(√252)", "Max DD (%)"]
        is_vals = [
            is_comb_on["cagr_pct"],
            is_comb_on["sharpe_daily_252"],
            is_comb_on["max_drawdown_daily_pct"],
        ]
        oos_vals = [
            mc["cagr_pct"],
            mc["sharpe_daily_252"],
            mc["max_drawdown_daily_pct"],
        ]
        xm = np.arange(len(metric_labels))
        ax.bar(xm - 0.19, is_vals, width=0.36, color="#64748b", alpha=0.88, label="IS (14,5 bln, ON)")
        ax.bar(xm + 0.19, oos_vals, width=0.36, color="#7c3aed", alpha=0.88, label="OOS (5,8 bln, ON)")
        ax.axhline(0.0, color="#111827", linewidth=0.8)
        span_m = max(max(is_vals + oos_vals) - min(is_vals + oos_vals + [0.0]), 2.0)
        for xi, v1, v2 in zip(xm, is_vals, oos_vals):
            ax.text(xi - 0.19, v1 + (0.03 * span_m if v1 >= 0 else -0.04 * span_m), f"{v1:.2f}", ha="center", va="bottom" if v1 >= 0 else "top", fontsize=7.9)
            ax.text(xi + 0.19, v2 + (0.03 * span_m if v2 >= 0 else -0.04 * span_m), f"{v2:.2f}", ha="center", va="bottom" if v2 >= 0 else "top", fontsize=7.9)
        ax.set_ylim(min(min(is_vals + oos_vals), 0.0) - 0.18 * span_m, max(is_vals + oos_vals) + 0.22 * span_m)
        ax.set_xticks(xm)
        ax.set_xticklabels(metric_labels)
        ax.set_title(f"D. IS vs OOS Combined 50/50 (Status: {verdict})", fontsize=10.4, fontweight="bold")
        ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.0)
    else:
        ax.text(0.5, 0.5, "Ringkasan IS tidak tersedia", ha="center", va="center")
        ax.set_axis_off()

    fig.suptitle(
        f"Evaluasi One-Shot Out-of-Sample — Frozen v1.0 Combined 50/50 + Friday Flat (Status: {verdict})",
        fontsize=12.4,
        fontweight="bold",
        y=0.99,
    )
    subtitle = (
        f"OOS Pasca-Embargo 48 Bar: {dc.index[0].strftime('%Y-%m-%d')} s.d. {dc.index[-1].strftime('%Y-%m-%d')} UTC "
        f"| Korelasi Harian A vs B = {primary['correlation']['daily_ret_corr_all_days']:+.3f}"
    )
    fig.text(0.5, 0.952, subtitle, ha="center", fontsize=8.6, color="#4b5563")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_oos_evaluation() -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_full = _load_full_h1_sorted(H1_PATH)

    # Purely causal indicator warm-up (zero fitting).
    sig_a_full = generate_baseline_signals(df_full, BaselineParams())
    sig_b_full = generate_pullback_signals(df_full, PullbackParams())

    oos_candidates = df_full.index[df_full["time"] >= OOS_BOUNDARY_UTC]
    if len(oos_candidates) <= EMBARGO_BARS_H1 + 2:
        raise ValueError("Data OOS tidak cukup setelah embargo 48 bar H1.")

    idx_oos_raw = int(oos_candidates[0])
    idx_oos_start = idx_oos_raw + EMBARGO_BARS_H1

    df_oos = df_full.iloc[idx_oos_start:].reset_index(drop=True)
    sig_a_oos = sig_a_full.iloc[idx_oos_start:].reset_index(drop=True)
    sig_b_oos = sig_b_full.iloc[idx_oos_start:].reset_index(drop=True)

    # Primary frozen evaluation: Friday flat ON, extra_cost_points = 100.
    primary = _run_pair(df_oos, sig_a_oos, sig_b_oos, extra_cost_points=DEFAULT_EXTRA_COST_POINTS, friday_flat_enabled=True)
    criteria = _evaluate_criteria(primary["combined_50_50"])

    # Optional transparent check: Friday flat OFF at extra_cost_points = 100.
    ff_off = _run_pair(df_oos, sig_a_oos, sig_b_oos, extra_cost_points=DEFAULT_EXTRA_COST_POINTS, friday_flat_enabled=False)

    # Cost sensitivity diagnostic (reporting only, no parameter selection).
    cost_rows: list[dict[str, Any]] = []
    for pts in COST_SENSITIVITY_POINTS:
        res_p = primary if pts == DEFAULT_EXTRA_COST_POINTS else _run_pair(df_oos, sig_a_oos, sig_b_oos, extra_cost_points=pts, friday_flat_enabled=True)
        c = res_p["combined_50_50"]
        cost_rows.append(
            {
                "extra_cost_points": pts,
                "a_return_pct": res_p["baseline_a"]["daily_metrics"]["total_return_pct"],
                "b_return_pct": res_p["baseline_b"]["daily_metrics"]["total_return_pct"],
                "combined_return_pct": c["daily_metrics"]["total_return_pct"],
                "combined_cagr_pct": c["daily_metrics"]["cagr_pct"],
                "combined_sharpe_daily_252": c["daily_metrics"]["sharpe_daily_252"],
                "combined_max_dd_daily_pct": c["daily_metrics"]["max_drawdown_daily_pct"],
                "pooled_profit_factor": c["pooled_trades"]["profit_factor"],
                "pooled_expectancy_r": c["pooled_trades"]["expectancy_r"],
                "total_cost_money": c["pooled_trades"]["total_cost_money"],
            }
        )

    is_comb_on: dict[str, Any] | None = None
    if IS_SUMMARY_PATH.is_file():
        is_raw = json.loads(IS_SUMMARY_PATH.read_text(encoding="utf-8"))
        is_comb_on = is_raw["friday_flat_ablation"]["on"]["combined_50_50"]["daily_metrics"]

    chart_path = RESULTS_DIR / "v1_oos_evaluation.png"
    _plot_oos(primary, cost_rows, is_comb_on, criteria["overall"], chart_path)

    primary_clean = {k: v for k, v in primary.items() if not k.startswith("_")}
    ff_off_summary = {
        "daily_metrics": ff_off["combined_50_50"]["daily_metrics"],
        "hourly_sharpe": ff_off["combined_50_50"]["hourly_sharpe"],
        "hourly_max_drawdown_pct": ff_off["combined_50_50"]["hourly_max_drawdown_pct"],
        "pooled_trades": ff_off["combined_50_50"]["pooled_trades"],
        "baseline_a_return_pct": ff_off["baseline_a"]["daily_metrics"]["total_return_pct"],
        "baseline_b_return_pct": ff_off["baseline_b"]["daily_metrics"]["total_return_pct"],
    }

    payload = {
        "segment": "ONE_SHOT_OUT_OF_SAMPLE",
        "pre_oos_freeze_commit": "694b9da",
        "oos_boundary_utc": OOS_BOUNDARY_UTC.isoformat(),
        "raw_oos_first_bar_utc": df_full["time"].iloc[idx_oos_raw].isoformat(),
        "embargo_bars_h1": EMBARGO_BARS_H1,
        "oos_start_utc": df_oos["time"].iloc[0].isoformat(),
        "oos_end_utc": df_oos["time"].iloc[-1].isoformat(),
        "oos_bars": int(len(df_oos)),
        "frozen_config": {
            "portfolio": "Combined 50/50 (Baseline A Breakout + Baseline B Pullback)",
            "extra_cost_points": DEFAULT_EXTRA_COST_POINTS,
            "risk_per_trade_pct_per_sleeve": 0.005,
            "max_daily_loss_pct": 0.020,
            "max_spread_points": 300,
            "friday_flat_enabled": True,
            "ai_meta_labeling": "DROPPED",
        },
        "primary_friday_flat_on": primary_clean,
        "transparent_check_friday_flat_off": ff_off_summary,
        "cost_sensitivity_friday_flat_on": cost_rows,
        "criteria": criteria,
        "chart": str(chart_path.relative_to(PROJECT_ROOT)),
    }

    out_json = RESULTS_DIR / "v1_oos_summary.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="One-shot OOS evaluator for Frozen v1.0.")
    parser.add_argument(
        "--confirm-unlock-oos",
        action="store_true",
        help="Required safety flag to unlock and run the one-shot OOS evaluation.",
    )
    args = parser.parse_args()

    if not args.confirm_unlock_oos:
        print(
            "DITOLAK (fail-closed): Flag '--confirm-unlock-oos' wajib diberikan "
            "untuk membuka dan menjalankan evaluasi One-Shot OOS.",
            file=sys.stderr,
        )
        sys.exit(2)

    s = run_oos_evaluation()
    p = s["primary_friday_flat_on"]
    c = p["combined_50_50"]
    pt = c["pooled_trades"]

    print("=== ONE-SHOT OOS EVALUATION — FROZEN v1.0 (FRIDAY FLAT ON, +100 pts) ===")
    print(f"Pre-OOS Commit: {s['pre_oos_freeze_commit']}")
    print(f"Raw OOS Start : {s['raw_oos_first_bar_utc']} | Embargo: {s['embargo_bars_h1']} bar H1")
    print(f"OOS Window    : {s['oos_start_utc']} -> {s['oos_end_utc']} ({s['oos_bars']:,} bar)")

    for key, label in (("baseline_a", "Baseline A (Breakout)"), ("baseline_b", "Baseline B (Pullback)")):
        m = p[key]["metrics"]
        dm = p[key]["daily_metrics"]
        print(
            f"[{label}] Ret={m['total_return_pct']:+.2f}% CAGR={m['cagr_pct']:+.2f}% "
            f"ShpH={m['sharpe_ratio']:.3f} ShpD252={dm['sharpe_daily_252']:.3f} "
            f"DD_H={m['max_drawdown_pct']:.2f}% DD_D={dm['max_drawdown_daily_pct']:.2f}% "
            f"Trades={m['total_trades']}(L={m['long_trades']},S={m['short_trades']}) WR={m['win_rate_pct']:.2f}% "
            f"PF={m['profit_factor']} Exp={m['expectancy_r']:+.3f}R worstR={p[key]['worst_trade_r']:+.3f}R "
            f"Cost=${m['total_cost_money']:.2f} exits={m['exit_reasons']} minLot={m['skipped_min_lot']} brk={m['daily_breaker_trips']}"
        )

    print(
        f"[Combined 50/50 ON] Ret={c['daily_metrics']['total_return_pct']:+.2f}% CAGR={c['daily_metrics']['cagr_pct']:+.2f}% "
        f"ShpH={c['hourly_sharpe']:.3f} ShpD252={c['daily_metrics']['sharpe_daily_252']:.3f} "
        f"DD_H={c['hourly_max_drawdown_pct']:.2f}% DD_D={c['daily_metrics']['max_drawdown_daily_pct']:.2f}% "
        f"PooledTrades={pt['total_trades']}(L={pt['long_trades']},S={pt['short_trades']}) WR={pt['win_rate_pct']:.2f}% "
        f"PF={pt['profit_factor']} Exp={pt['expectancy_r']:+.3f}R worstR={pt['worst_trade_r']:+.3f}R "
        f"SLg={pt['sl_gap_count']} TPg={pt['tp_gap_count']} FF={pt['friday_flat_exits']} Cost=${pt['total_cost_money']:.2f} "
        f"minLot={c['skipped_min_lot_total']} brk={c['daily_breaker_trips_total']}"
    )
    bh = p["buy_and_hold"]
    print(
        f"[Buy & Hold] Ret={bh['hourly_metrics']['total_return_pct']:+.2f}% (D {bh['daily_metrics']['total_return_pct']:+.2f}%) "
        f"ShpH={bh['hourly_metrics']['sharpe_ratio']:.3f} ShpD252={bh['daily_metrics']['sharpe_daily_252']:.3f} "
        f"DD_H={bh['hourly_metrics']['max_drawdown_pct']:.2f}% DD_D={bh['daily_metrics']['max_drawdown_daily_pct']:.2f}%"
    )
    print(f"Correlation: {p['correlation']}")

    off = s["transparent_check_friday_flat_off"]
    off_pt = off["pooled_trades"]
    print(
        f"[Transparent Check: Combined 50/50 OFF] Ret={off['daily_metrics']['total_return_pct']:+.2f}% "
        f"ShpD252={off['daily_metrics']['sharpe_daily_252']:.3f} DD_D={off['daily_metrics']['max_drawdown_daily_pct']:.2f}% "
        f"PF={off_pt['profit_factor']} worstR={off_pt['worst_trade_r']:+.3f}R SLg={off_pt['sl_gap_count']} TPg={off_pt['tp_gap_count']}"
    )

    print("\n=== SENSITIVITAS BIAYA (PELAPORAN) ===")
    for r in s["cost_sensitivity_friday_flat_on"]:
        print(
            f"  extra=+{r['extra_cost_points']:>3} pts | A={r['a_return_pct']:+.2f}% B={r['b_return_pct']:+.2f}% "
            f"Comb={r['combined_return_pct']:+.2f}% ShpD={r['combined_sharpe_daily_252']:.3f} "
            f"DD={r['combined_max_dd_daily_pct']:.2f}% PF={r['pooled_profit_factor']} Cost=${r['total_cost_money']:.2f}"
        )

    print(f"\n=== STATUS KRITERIA OOS: {s['criteria']['overall']} ===")
    for k, v in s["criteria"]["checks"].items():
        print(f"  [{'PASS' if v['passed'] else 'FAIL'}] {k}: actual={v['actual']} (rule: {v['threshold']})")
    print(f"Chart: {s['chart']}")


if __name__ == "__main__":
    main()
