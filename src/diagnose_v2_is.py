"""Fase 3A diagnostics: Baseline A/B & Combined 50/50 across 2018-2023 IS v2.0.

Strictly locked to ``<= 2023-12-31 23:00 UTC`` via ``load_h1_multiyear_in_sample()``.
Holdout v2.0 (``>= 2024-01-01 UTC``) is NEVER loaded into memory or printed.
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
    from .compare_baselines import _daily_equity, _daily_metrics
    from .risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from .strategy_baseline import BaselineParams, generate_baseline_signals
    from .strategy_pullback import PullbackParams, generate_pullback_signals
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
    from compare_baselines import _daily_equity, _daily_metrics
    from risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig
    from strategy_baseline import BaselineParams, generate_baseline_signals
    from strategy_pullback import PullbackParams, generate_pullback_signals

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SLIPPAGE_POINTS = 50.0  # 50 pts/side -> 100 pts round-trip on entry + SL/market exit
DEFAULT_MAX_SPREAD_ATR_RATIO = 0.15
SLIPPAGE_STRESS_LEVELS: tuple[float, ...] = (0.0, 50.0, 100.0, 150.0)


def _trade_subset_metrics(trades: list[Any]) -> dict[str, Any]:
    if not trades:
        return {
            "trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": None,
            "expectancy_r": 0.0,
            "net_profit": 0.0,
            "worst_trade_r": 0.0,
        }
    pnls = np.array([t.pnl_money for t in trades], dtype=float)
    r_mults = np.array([t.r_multiple for t in trades], dtype=float)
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
        "net_profit": round(float(pnls.sum()), 2),
        "worst_trade_r": round(float(r_mults.min()), 3),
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
    df_is: pd.DataFrame,
    sig_a: pd.DataFrame,
    sig_b: pd.DataFrame,
    slippage_points: float,
    friday_flat_enabled: bool,
) -> dict[str, Any]:
    cfg = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=0,  # Avoid double-counting with slippage_points
        risk=RiskConfig(risk_per_trade_pct=0.005, max_daily_loss_pct=0.020, max_spread_points=100_000),
        friday_flat_enabled=friday_flat_enabled,
        slippage_points=slippage_points,
        commission_per_lot=0.0,
        max_spread_atr_ratio=DEFAULT_MAX_SPREAD_ATR_RATIO,
    )
    ra = run_backtest(df_is, sig_a, EXNESS_XAUUSDM_SPEC, cfg)
    rb = run_backtest(df_is, sig_b, EXNESS_XAUUSDM_SPEC, cfg)

    da = _daily_equity(ra["equity_curve"], ra["times"])
    db = _daily_equity(rb["equity_curve"], rb["times"])
    dbh = _daily_equity(ra["buy_and_hold_curve"], ra["times"])
    aligned = pd.DataFrame({"a": da.pct_change(), "b": db.pct_change()}).dropna()
    dcomb = pd.Series(
        [DEFAULT_INITIAL_EQUITY]
        + list(DEFAULT_INITIAL_EQUITY * (1.0 + 0.5 * aligned["a"] + 0.5 * aligned["b"]).cumprod()),
        index=da.index,
    )

    pooled_trades = list(ra["trades"]) + list(rb["trades"])
    pooled_stats = _trade_subset_metrics(pooled_trades)
    corr_all = float(aligned["a"].corr(aligned["b"]))

    years = sorted(int(y) for y in da.index.year.unique())
    by_year: list[dict[str, Any]] = []
    for y in years:
        ta_y = [t for t in ra["trades"] if t.exit_time.year == y]
        tb_y = [t for t in rb["trades"] if t.exit_time.year == y]
        tc_y = ta_y + tb_y
        by_year.append(
            {
                "year": y,
                "baseline_a": {**_year_daily_metrics(da, y), **_trade_subset_metrics(ta_y)},
                "baseline_b": {**_year_daily_metrics(db, y), **_trade_subset_metrics(tb_y)},
                "combined_50_50": {**_year_daily_metrics(dcomb, y), **_trade_subset_metrics(tc_y)},
                "buy_and_hold": _year_daily_metrics(dbh, y),
            }
        )

    direction_breakdown = {
        "baseline_a": {
            "long": _trade_subset_metrics([t for t in ra["trades"] if t.direction == 1]),
            "short": _trade_subset_metrics([t for t in ra["trades"] if t.direction == -1]),
        },
        "baseline_b": {
            "long": _trade_subset_metrics([t for t in rb["trades"] if t.direction == 1]),
            "short": _trade_subset_metrics([t for t in rb["trades"] if t.direction == -1]),
        },
        "pooled_ab": {
            "long": _trade_subset_metrics([t for t in pooled_trades if t.direction == 1]),
            "short": _trade_subset_metrics([t for t in pooled_trades if t.direction == -1]),
        },
    }

    return {
        "baseline_a": {
            "metrics": ra["metrics"],
            "daily_metrics": _daily_metrics(da),
            "worst_trade_r": round(min((t.r_multiple for t in ra["trades"]), default=0.0), 3),
            "sl_gap": int(ra["metrics"]["exit_reasons"].get("SL_GAP", 0)),
            "tp_gap": int(ra["metrics"]["exit_reasons"].get("TP_GAP", 0)),
            "friday_flat_exits": int(ra["metrics"]["exit_reasons"].get("FRIDAY_FLAT", 0)),
        },
        "baseline_b": {
            "metrics": rb["metrics"],
            "daily_metrics": _daily_metrics(db),
            "worst_trade_r": round(min((t.r_multiple for t in rb["trades"]), default=0.0), 3),
            "sl_gap": int(rb["metrics"]["exit_reasons"].get("SL_GAP", 0)),
            "tp_gap": int(rb["metrics"]["exit_reasons"].get("TP_GAP", 0)),
            "friday_flat_exits": int(rb["metrics"]["exit_reasons"].get("FRIDAY_FLAT", 0)),
        },
        "combined_50_50": {
            "final_equity": round(float(dcomb.iloc[-1]), 2),
            "daily_metrics": _daily_metrics(dcomb),
            "pooled_trades": pooled_stats,
            "sl_gap_total": int(
                ra["metrics"]["exit_reasons"].get("SL_GAP", 0) + rb["metrics"]["exit_reasons"].get("SL_GAP", 0)
            ),
            "tp_gap_total": int(
                ra["metrics"]["exit_reasons"].get("TP_GAP", 0) + rb["metrics"]["exit_reasons"].get("TP_GAP", 0)
            ),
            "friday_flat_exits_total": int(
                ra["metrics"]["exit_reasons"].get("FRIDAY_FLAT", 0)
                + rb["metrics"]["exit_reasons"].get("FRIDAY_FLAT", 0)
            ),
            "total_cost_money": round(
                ra["metrics"]["total_cost_money"] + rb["metrics"]["total_cost_money"], 2
            ),
            "total_slippage_money": round(
                ra["metrics"]["total_slippage_money"] + rb["metrics"]["total_slippage_money"], 2
            ),
            "daily_breaker_trips_total": int(
                ra["metrics"]["daily_breaker_trips"] + rb["metrics"]["daily_breaker_trips"]
            ),
            "skipped_spread_total": int(
                ra["metrics"]["skipped_spread"] + rb["metrics"]["skipped_spread"]
            ),
        },
        "buy_and_hold": {
            "hourly_metrics": ra["metrics"]["buy_and_hold"],
            "daily_metrics": _daily_metrics(dbh),
        },
        "correlation_daily_all": round(corr_all, 4),
        "by_year": by_year,
        "direction_breakdown": direction_breakdown,
        "_curves": {"da": da, "db": db, "dcomb": dcomb, "dbh": dbh},
    }


def _plot_diagnostics(
    res_off: dict[str, Any],
    res_on: dict[str, Any],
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
            "font.size": 9.2,
        }
    )

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.6))

    # Panel A: 6-year Equity Curves (2018-2023)
    ax = axes[0, 0]
    co, cf = res_off["_curves"], res_on["_curves"]
    c_off_dm = res_off["combined_50_50"]["daily_metrics"]
    c_on_dm = res_on["combined_50_50"]["daily_metrics"]
    a_off_dm = res_off["baseline_a"]["daily_metrics"]
    b_off_dm = res_off["baseline_b"]["daily_metrics"]
    bh_dm = res_off["buy_and_hold"]["daily_metrics"]
    ax.plot(co["da"].index, co["da"], color="#3b82f6", alpha=0.85, linewidth=1.25, label=f"A OFF ({a_off_dm['total_return_pct']:+.1f}%, Shp {a_off_dm['sharpe_daily_252']:.2f})")
    ax.plot(co["db"].index, co["db"], color="#0d9488", alpha=0.85, linewidth=1.25, label=f"B OFF ({b_off_dm['total_return_pct']:+.1f}%, Shp {b_off_dm['sharpe_daily_252']:.2f})")
    ax.plot(co["dcomb"].index, co["dcomb"], color="#111827", linestyle="--", linewidth=1.7, label=f"Comb 50/50 OFF ({c_off_dm['total_return_pct']:+.1f}%, Shp {c_off_dm['sharpe_daily_252']:.2f})")
    ax.plot(cf["dcomb"].index, cf["dcomb"], color="#7c3aed", linewidth=2.0, label=f"Comb 50/50 ON ({c_on_dm['total_return_pct']:+.1f}%, Shp {c_on_dm['sharpe_daily_252']:.2f})")
    ax.plot(co["dbh"].index, co["dbh"], color="#9ca3af", linestyle=":", linewidth=1.1, label=f"B&H ({bh_dm['total_return_pct']:+.1f}%, Shp {bh_dm['sharpe_daily_252']:.2f})")
    ax.axhline(DEFAULT_INITIAL_EQUITY, color="#6b7280", linewidth=0.7, linestyle=":")
    ax.xaxis.set_major_locator(mdates.YearLocator(1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_ylabel("Equity Harian (USD)")
    ax.set_title("A. Kurva Ekuitas 6 Tahun IS v2.0 (2018-2023, slip=50 pts/sisi)", fontsize=10.4, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.9, fontsize=7.6)

    # Panel B: Per-Year Return (%) & PF for Combined 50/50 (OFF vs ON)
    ax = axes[0, 1]
    years = [r["year"] for r in res_off["by_year"]]
    x = np.arange(len(years))
    ret_off = [r["combined_50_50"]["return_pct"] for r in res_off["by_year"]]
    ret_on = [r["combined_50_50"]["return_pct"] for r in res_on["by_year"]]
    pf_off = [r["combined_50_50"]["profit_factor"] for r in res_off["by_year"]]
    ax.bar(x - 0.19, ret_off, width=0.36, color="#334155", alpha=0.88, label="Combined OFF")
    ax.bar(x + 0.19, ret_on, width=0.36, color="#7c3aed", alpha=0.85, label="Combined ON (FF)")
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    span_y = max(max(ret_off + ret_on) - min(ret_off + ret_on + [0.0]), 5.0)
    for xi, ro, rn, pf in zip(x, ret_off, ret_on, pf_off):
        va_o = "bottom" if ro >= 0 else "top"
        ax.text(xi - 0.19, ro + (0.03 * span_y if ro >= 0 else -0.04 * span_y), f"{ro:+.1f}%\nPF {pf:.2f}", ha="center", va=va_o, fontsize=6.7)
        va_n = "bottom" if rn >= 0 else "top"
        ax.text(xi + 0.19, rn + (0.03 * span_y if rn >= 0 else -0.04 * span_y), f"{rn:+.1f}%", ha="center", va=va_n, fontsize=6.7, color="#5b21b6")
    ax.set_ylim(min(ret_off + ret_on + [0.0]) - 0.28 * span_y, max(ret_off + ret_on + [0.0]) + 0.30 * span_y)
    ax.set_xticks(x)
    ax.set_xticklabels([str(y) for y in years])
    ax.set_ylabel("Return Tahunan (%)")
    ax.set_title("B. Return & PF per Tahun — Combined 50/50 (2018-2023)", fontsize=10.4, fontweight="bold")
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.0)

    # Panel C: Long vs Short Expectancy (R) & Profit Factor (FF OFF)
    ax = axes[1, 0]
    cats = ["Breakout A", "Pullback B", "Pooled A+B"]
    xc = np.arange(len(cats))
    d_br = res_off["direction_breakdown"]
    long_exp = [d_br["baseline_a"]["long"]["expectancy_r"], d_br["baseline_b"]["long"]["expectancy_r"], d_br["pooled_ab"]["long"]["expectancy_r"]]
    short_exp = [d_br["baseline_a"]["short"]["expectancy_r"], d_br["baseline_b"]["short"]["expectancy_r"], d_br["pooled_ab"]["short"]["expectancy_r"]]
    long_n = [d_br["baseline_a"]["long"]["trades"], d_br["baseline_b"]["long"]["trades"], d_br["pooled_ab"]["long"]["trades"]]
    short_n = [d_br["baseline_a"]["short"]["trades"], d_br["baseline_b"]["short"]["trades"], d_br["pooled_ab"]["short"]["trades"]]
    ax.bar(xc - 0.19, long_exp, width=0.36, color="#10b981", alpha=0.88, label="LONG (Exp R)")
    ax.bar(xc + 0.19, short_exp, width=0.36, color="#ef4444", alpha=0.85, label="SHORT (Exp R)")
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    span_d = max(max(long_exp + short_exp + [0.05]) - min(long_exp + short_exp + [-0.05]), 0.2)
    for xi, vl, vs, nl, ns in zip(xc, long_exp, short_exp, long_n, short_n):
        ax.text(xi - 0.19, vl + (0.04 * span_d if vl >= 0 else -0.05 * span_d), f"{vl:+.3f}R\n(n={nl})", ha="center", va="bottom" if vl >= 0 else "top", fontsize=7.4)
        ax.text(xi + 0.19, vs + (0.04 * span_d if vs >= 0 else -0.05 * span_d), f"{vs:+.3f}R\n(n={ns})", ha="center", va="bottom" if vs >= 0 else "top", fontsize=7.4)
    ax.set_ylim(min(long_exp + short_exp + [0.0]) - 0.30 * span_d, max(long_exp + short_exp + [0.0]) + 0.32 * span_d)
    ax.set_xticks(xc)
    ax.set_xticklabels(cats)
    ax.set_ylabel("Expectancy (R-multiple)")
    ax.set_title("C. Asimetri Arah LONG vs SHORT (IS v2.0, FF OFF)", fontsize=10.4, fontweight="bold")
    ax.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.0)

    # Panel D: Slippage stress test (Combined 50/50 FF OFF vs ON)
    ax = axes[1, 1]
    slips = [int(r["slippage_points"]) for r in stress_rows]
    xs = np.arange(len(slips))
    rets_s = [r["combined_return_pct"] for r in stress_rows]
    shps_s = [r["combined_sharpe_daily_252"] for r in stress_rows]
    ax.bar(xs, rets_s, width=0.52, color=["#60a5fa", "#7c3aed", "#f59e0b", "#ef4444"], alpha=0.88, edgecolor="#1f2937", linewidth=0.6)
    ax.axhline(0.0, color="#111827", linewidth=0.9)
    span_s = max(max(rets_s + [0.0]) - min(rets_s + [0.0]), 4.0)
    for xi, r, sh in zip(xs, rets_s, shps_s):
        ax.text(xi, r + (0.04 * span_s if r >= 0 else -0.05 * span_s), f"{r:+.2f}%\nShp {sh:.2f}", ha="center", va="bottom" if r >= 0 else "top", fontsize=7.8, fontweight="bold")
    ax.set_ylim(min(rets_s + [0.0]) - 0.25 * span_s, max(rets_s + [0.0]) + 0.30 * span_s)
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{p} pts/sisi" for p in slips])
    ax.set_ylabel("Total Return 6 Tahun (%)")
    ax.set_xlabel("Slippage per Sisi (entry & SL/market exit)")
    ax.set_title("D. Uji Stres Slippage v2.0 — Combined 50/50 (FF ON)", fontsize=10.4, fontweight="bold")

    fig.suptitle(
        "Fase 3A — Diagnostik Lintas Rezim Baseline v1.0 di IS v2.0 (2018-2023, Holdout >=2024 Terkunci)",
        fontsize=12.4,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_diagnostics_v2_is() -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_is = load_h1_multiyear_in_sample(H1_MULTIYEAR_PATH, V2_IS_END_UTC)

    # Set static max_spread_points high so relative max_spread_atr_ratio=0.15 governs filtering.
    sig_a = generate_baseline_signals(df_is, BaselineParams(max_spread_points=100_000))
    sig_b = generate_pullback_signals(df_is, PullbackParams(max_spread_points=100_000))

    res_off = _run_pair(df_is, sig_a, sig_b, slippage_points=DEFAULT_SLIPPAGE_POINTS, friday_flat_enabled=False)
    res_on = _run_pair(df_is, sig_a, sig_b, slippage_points=DEFAULT_SLIPPAGE_POINTS, friday_flat_enabled=True)

    stress_rows: list[dict[str, Any]] = []
    for slip in SLIPPAGE_STRESS_LEVELS:
        r_p = res_on if slip == DEFAULT_SLIPPAGE_POINTS else _run_pair(df_is, sig_a, sig_b, slippage_points=slip, friday_flat_enabled=True)
        c = r_p["combined_50_50"]
        stress_rows.append(
            {
                "slippage_points": slip,
                "a_return_pct": r_p["baseline_a"]["daily_metrics"]["total_return_pct"],
                "b_return_pct": r_p["baseline_b"]["daily_metrics"]["total_return_pct"],
                "combined_return_pct": c["daily_metrics"]["total_return_pct"],
                "combined_cagr_pct": c["daily_metrics"]["cagr_pct"],
                "combined_sharpe_daily_252": c["daily_metrics"]["sharpe_daily_252"],
                "combined_max_dd_daily_pct": c["daily_metrics"]["max_drawdown_daily_pct"],
                "pooled_profit_factor": c["pooled_trades"]["profit_factor"],
                "pooled_expectancy_r": c["pooled_trades"]["expectancy_r"],
                "total_slippage_money_sum_ab": c["total_slippage_money"],
                "total_cost_money_sum_ab": c["total_cost_money"],
            }
        )

    chart_path = RESULTS_DIR / "v2_is_regime_diagnostics.png"
    _plot_diagnostics(res_off, res_on, stress_rows, chart_path)

    def _strip(d: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in d.items() if not k.startswith("_")}

    payload = {
        "segment": "V2_IN_SAMPLE_ONLY",
        "is_lock_end_utc": V2_IS_END_UTC.isoformat(),
        "holdout_status": "LOCKED (>= 2024-01-01 UTC not loaded)",
        "bars": int(len(df_is)),
        "start_utc": df_is["time"].iloc[0].isoformat(),
        "end_utc": df_is["time"].iloc[-1].isoformat(),
        "cost_config": {
            "slippage_points_per_side": DEFAULT_SLIPPAGE_POINTS,
            "commission_per_lot": 0.0,
            "extra_cost_points": 0,
            "max_spread_atr_ratio": DEFAULT_MAX_SPREAD_ATR_RATIO,
        },
        "friday_flat_off": _strip(res_off),
        "friday_flat_on": _strip(res_on),
        "slippage_stress_friday_flat_on": stress_rows,
        "chart": str(chart_path.relative_to(PROJECT_ROOT)),
    }

    out_json = RESULTS_DIR / "v2_is_regime_diagnostics.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    s = run_diagnostics_v2_is()
    print("=== FASE 3A: DIAGNOSTIK IS v2.0 (2018-2023 ONLY, HOLDOUT >=2024 TERKUNCI) ===")
    print(f"Rentang: {s['start_utc']} -> {s['end_utc']} ({s['bars']:,} bar H1)")
    for mode in ("friday_flat_off", "friday_flat_on"):
        d = s[mode]
        a, b, c = d["baseline_a"], d["baseline_b"], d["combined_50_50"]
        print(f"\n--- {mode.upper()} (slip={DEFAULT_SLIPPAGE_POINTS} pts/sisi, max_spr/ATR={DEFAULT_MAX_SPREAD_ATR_RATIO}) ---")
        print(f"  A (Breakout): Ret={a['daily_metrics']['total_return_pct']:+.2f}% CAGR={a['daily_metrics']['cagr_pct']:+.2f}% ShpD={a['daily_metrics']['sharpe_daily_252']:.3f} DD={a['daily_metrics']['max_drawdown_daily_pct']:.2f}% T={a['metrics']['total_trades']} WR={a['metrics']['win_rate_pct']:.1f}% PF={a['metrics']['profit_factor']} Exp={a['metrics']['expectancy_r']:+.3f}R worstR={a['worst_trade_r']:+.3f}R SLg={a['sl_gap']} TPg={a['tp_gap']} FF={a['friday_flat_exits']} skSpr={a['metrics']['skipped_spread']}")
        print(f"  B (Pullback): Ret={b['daily_metrics']['total_return_pct']:+.2f}% CAGR={b['daily_metrics']['cagr_pct']:+.2f}% ShpD={b['daily_metrics']['sharpe_daily_252']:.3f} DD={b['daily_metrics']['max_drawdown_daily_pct']:.2f}% T={b['metrics']['total_trades']} WR={b['metrics']['win_rate_pct']:.1f}% PF={b['metrics']['profit_factor']} Exp={b['metrics']['expectancy_r']:+.3f}R worstR={b['worst_trade_r']:+.3f}R SLg={b['sl_gap']} TPg={b['tp_gap']} FF={b['friday_flat_exits']} skSpr={b['metrics']['skipped_spread']}")
        pt = c["pooled_trades"]
        print(f"  Comb 50/50  : Ret={c['daily_metrics']['total_return_pct']:+.2f}% CAGR={c['daily_metrics']['cagr_pct']:+.2f}% ShpD={c['daily_metrics']['sharpe_daily_252']:.3f} DD={c['daily_metrics']['max_drawdown_daily_pct']:.2f}% PooledT={pt['trades']} WR={pt['win_rate_pct']:.1f}% PF={pt['profit_factor']} Exp={pt['expectancy_r']:+.3f}R worstR={pt['worst_trade_r']:+.3f}R SLg={c['sl_gap_total']} TPg={c['tp_gap_total']} FF={c['friday_flat_exits_total']} corr={d['correlation_daily_all']:+.4f} slip$={c['total_slippage_money']:.2f} cost$={c['total_cost_money']:.2f}")
        print(f"  Long/Short Pooled: L={d['direction_breakdown']['pooled_ab']['long']} | S={d['direction_breakdown']['pooled_ab']['short']}")
        print("  Per Tahun (Combined 50/50 | B&H):")
        for y in d["by_year"]:
            cy = y["combined_50_50"]
            ay = y["baseline_a"]
            by = y["baseline_b"]
            bhy = y["buy_and_hold"]
            print(f"    {y['year']}: A={ay['return_pct']:+.2f}%(PF {ay['profit_factor']}) B={by['return_pct']:+.2f}%(PF {by['profit_factor']}) | Comb={cy['return_pct']:+.2f}% ShpD={cy['sharpe_daily_252']:.2f} DD={cy['max_dd_pct']:.2f}% T={cy['trades']} PF={cy['profit_factor']} Exp={cy['expectancy_r']:+.3f}R | B&H={bhy['return_pct']:+.2f}%")

    print("\n=== UJI STRES SLIPPAGE (FF ON, Combined 50/50) ===")
    for r in s["slippage_stress_friday_flat_on"]:
        print(f"  slip={r['slippage_points']:5.0f} pts/sisi | A={r['a_return_pct']:+.2f}% B={r['b_return_pct']:+.2f}% Comb={r['combined_return_pct']:+.2f}% ShpD={r['combined_sharpe_daily_252']:.3f} DD={r['combined_max_dd_daily_pct']:.2f}% PF={r['pooled_profit_factor']} Exp={r['pooled_expectancy_r']:+.3f}R slip$(A+B)=${r['total_slippage_money_sum_ab']:.2f}")
    print(f"Chart: {s['chart']}")


if __name__ == "__main__":
    main()
