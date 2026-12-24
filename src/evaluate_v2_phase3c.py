"""Fase 3C evaluation (IS v2.0 2018-2023 ONLY — Holdout >= 2024-01-01 UTC LOCKED).

Executes the 3 pre-registered controlled ablations from
``docs/01-hypotheses/07-v2-sizing-and-regime-filter.md`` without modifying core engine modules:
1. D1 ``min_lot`` bottleneck analysis (`$10k 0.5%`, `$10k 1.0%`, `$50k 0.5%`) + Cent capital table.
2. Structural Long/Short weighting (`1.0x L / 1.0x S` vs `1.0x L / 0.5x S`) on `$50k @ 0.5%`.
3. Simple Rule-Based Regime Soft-Sizing vs AI Soft-Sizing v2.0 (Purged Expanding WF CV, 120h embargo).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_curve

try:
    from .backtest import (
        BacktestConfig,
        H1_MULTIYEAR_PATH,
        RESULTS_DIR,
        V2_IS_END_UTC,
        load_h1_multiyear_in_sample,
        run_backtest,
    )
    from .compare_baselines import _daily_metrics
    from .data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from .evaluate_v2_is import (
        DEFAULT_MAX_SPREAD_ATR_RATIO,
        DEFAULT_SLIPPAGE_POINTS,
        _session_daily_equity,
        _trade_subset_metrics,
        _year_daily_metrics,
    )
    from .regime_v2 import (
        AI_P_HIGH,
        AI_P_LOW,
        AI_W_MAX,
        AI_W_MIN,
        DEFAULT_EMBARGO_HOURS,
        DEFAULT_INITIAL_TRAIN_TRADES,
        DEFAULT_TEST_BLOCK_TRADES,
        RULE_ADX_THRESHOLD,
        RULE_CHOPPY_WEIGHT,
        RULE_ER_THRESHOLD,
        build_pooled_v2_dataset,
        rule_based_regime_weight,
        run_purged_wf_v2,
    )
    from .risk_manager import EXNESS_XAUUSDC_SPEC, EXNESS_XAUUSDM_SPEC, RiskConfig, loss_per_lot
    from .strategy_baseline import compute_wilder_atr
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
        V2_IS_END_UTC,
        load_h1_multiyear_in_sample,
        run_backtest,
    )
    from compare_baselines import _daily_metrics
    from data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from evaluate_v2_is import (
        DEFAULT_MAX_SPREAD_ATR_RATIO,
        DEFAULT_SLIPPAGE_POINTS,
        _session_daily_equity,
        _trade_subset_metrics,
        _year_daily_metrics,
    )
    from regime_v2 import (
        AI_P_HIGH,
        AI_P_LOW,
        AI_W_MAX,
        AI_W_MIN,
        DEFAULT_EMBARGO_HOURS,
        DEFAULT_INITIAL_TRAIN_TRADES,
        DEFAULT_TEST_BLOCK_TRADES,
        RULE_ADX_THRESHOLD,
        RULE_CHOPPY_WEIGHT,
        RULE_ER_THRESHOLD,
        build_pooled_v2_dataset,
        rule_based_regime_weight,
        run_purged_wf_v2,
    )
    from risk_manager import EXNESS_XAUUSDC_SPEC, EXNESS_XAUUSDM_SPEC, RiskConfig, loss_per_lot
    from strategy_baseline import compute_wilder_atr
    from strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CLEAN_EQUITY = 50_000.0
CLEAN_RISK_PCT = 0.005


def _calmar(cagr_pct: float, max_dd_pct: float) -> float:
    return round(cagr_pct / max_dd_pct, 3) if max_dd_pct > 0 else 0.0


def _enrich_daily_metrics(daily_eq: pd.Series) -> dict[str, Any]:
    dm = _daily_metrics(daily_eq)
    dm["calmar"] = _calmar(dm["cagr_pct"], dm["max_drawdown_daily_pct"])
    return dm


def _session_date(ts: pd.Timestamp, offset_hours: int = DEFAULT_D1_SESSION_OFFSET_HOURS) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return (t + pd.Timedelta(hours=offset_hours)).floor("1D")


def _run_profile(
    df_h4: pd.DataFrame,
    sig_h4: pd.DataFrame,
    df_d1: pd.DataFrame,
    sig_d1: pd.DataFrame,
    initial_equity: float,
    risk_pct: float,
) -> dict[str, Any]:
    h4_params = H4ChandelierParams()
    cfg_a = BacktestConfig(
        initial_equity=initial_equity,
        extra_cost_points=0,
        risk=RiskConfig(risk_per_trade_pct=risk_pct, max_daily_loss_pct=0.020, max_spread_points=100_000),
        allowed_hours_utc=h4_params.allowed_hours_utc,
        blocked_hours_utc=h4_params.blocked_hours_utc,
        friday_flat_enabled=False,
        slippage_points=DEFAULT_SLIPPAGE_POINTS,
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
        slippage_points=DEFAULT_SLIPPAGE_POINTS,
        commission_per_lot=0.0,
        max_spread_atr_ratio=DEFAULT_MAX_SPREAD_ATR_RATIO,
        trailing_atr_mult=None,
    )

    ra = run_backtest(df_h4, sig_h4, EXNESS_XAUUSDM_SPEC, cfg_a)
    rb = run_backtest(df_d1, sig_d1, EXNESS_XAUUSDM_SPEC, cfg_b)

    da = _session_daily_equity(ra["equity_curve"], ra["times"], DEFAULT_D1_SESSION_OFFSET_HOURS)
    db = pd.Series(rb["equity_curve"].to_numpy(dtype=float), index=pd.DatetimeIndex(rb["times"]))
    dbh = pd.Series(rb["buy_and_hold_curve"].to_numpy(dtype=float), index=pd.DatetimeIndex(rb["times"]))

    aligned = pd.DataFrame({"a": da, "b": db, "bh": dbh}).dropna()
    ret_a = aligned["a"].pct_change().dropna()
    ret_b = aligned["b"].pct_change().dropna()
    dcomb = pd.Series(
        [initial_equity] + list(initial_equity * (1.0 + 0.5 * ret_a + 0.5 * ret_b).cumprod()),
        index=aligned.index,
    )
    pooled_trades = list(ra["trades"]) + list(rb["trades"])

    return {
        "initial_equity": initial_equity,
        "risk_per_trade_pct": risk_pct,
        "risk_money_initial": round(initial_equity * risk_pct, 2),
        "v2a_h4": {
            "metrics": ra["metrics"],
            "daily_metrics": _enrich_daily_metrics(aligned["a"]),
        },
        "v2b_d1": {
            "metrics": rb["metrics"],
            "daily_metrics": _enrich_daily_metrics(aligned["b"]),
        },
        "combined_50_50": {
            "daily_metrics": _enrich_daily_metrics(dcomb),
            "pooled_trades": _trade_subset_metrics(pooled_trades),
            "correlation_daily_all": round(float(ret_a.corr(ret_b)), 4),
        },
        "buy_and_hold": {
            "daily_metrics": _enrich_daily_metrics(aligned["bh"]),
        },
        "_res_a": ra,
        "_res_b": rb,
        "_aligned": aligned,
        "_dcomb": dcomb,
    }


def _capital_table(df_h4: pd.DataFrame, df_d1: pd.DataFrame) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for tf_name, df in (("H4", df_h4), ("D1", df_d1)):
        sl_dist = (2.0 * compute_wilder_atr(df, period=14)).dropna()
        pcts = {
            "P50": float(sl_dist.quantile(0.50)),
            "P90": float(sl_dist.quantile(0.90)),
            "P95": float(sl_dist.quantile(0.95)),
            "Max": float(sl_dist.max()),
        }
        rows: list[dict[str, Any]] = []
        for label, sl_val in pcts.items():
            # Minimum account equity so volume_min (0.01 lot) risks <= risk_pct.
            loss_min_lot_c = loss_per_lot(sl_val, EXNESS_XAUUSDC_SPEC) * EXNESS_XAUUSDC_SPEC.volume_min
            loss_min_lot_m = loss_per_lot(sl_val, EXNESS_XAUUSDM_SPEC) * EXNESS_XAUUSDM_SPEC.volume_min
            # Note: XAUUSDC profit currency is USC (100 USC = $1 USD); loss_per_lot returns USC.
            rows.append(
                {
                    "percentile": label,
                    "sl_2atr_usd_per_oz": round(sl_val, 2),
                    "xauusdc_0_5pct_usd": round((loss_min_lot_c / 0.005) / 100.0, 2),
                    "xauusdc_0_5pct_usc": round(loss_min_lot_c / 0.005, 0),
                    "xauusdc_1_0pct_usd": round((loss_min_lot_c / 0.010) / 100.0, 2),
                    "xauusdc_1_0pct_usc": round(loss_min_lot_c / 0.010, 0),
                    "xauusdm_0_5pct_usd": round(loss_min_lot_m / 0.005, 2),
                    "xauusdm_1_0pct_usd": round(loss_min_lot_m / 0.010, 2),
                }
            )
        out[tf_name] = {"bars": int(len(df)), "valid_atr_bars": int(len(sl_dist)), "rows": rows}
    return out


def _weighted_trade_metrics(trades_df: pd.DataFrame, weights: np.ndarray) -> dict[str, Any]:
    if trades_df.empty:
        return {
            "trades": 0,
            "avg_weight": 0.0,
            "win_rate_pct": 0.0,
            "profit_factor": None,
            "expectancy_r_weighted": 0.0,
            "gross_weighted_pnl": 0.0,
            "net_weighted_pnl": 0.0,
            "cost_weighted": 0.0,
        }
    w = np.asarray(weights, dtype=float)
    pnls = trades_df["pnl_money"].to_numpy(dtype=float) * w
    costs = trades_df["total_cost_money"].to_numpy(dtype=float) * w
    r_w = trades_df["r_multiple"].to_numpy(dtype=float) * w
    wins = pnls[pnls > 0]
    losses = pnls[pnls <= 0]
    gp = float(wins.sum()) if len(wins) else 0.0
    gl = float(abs(losses.sum())) if len(losses) else 0.0
    pf = round(gp / gl, 3) if gl > 0 else (None if gp == 0 else float("inf"))
    return {
        "trades": int(len(trades_df)),
        "avg_weight": round(float(w.mean()), 3),
        "win_rate_pct": round(float((trades_df["r_multiple"].to_numpy(dtype=float) > 0).mean() * 100.0), 2),
        "profit_factor": pf,
        "expectancy_r_weighted": round(float(r_w.mean()), 3),
        "gross_weighted_pnl": round(float((pnls + costs).sum()), 2),
        "net_weighted_pnl": round(float(pnls.sum()), 2),
        "cost_weighted": round(float(costs.sum()), 2),
    }


def _replay_combined_daily(
    trades_df: pd.DataFrame,
    weights: np.ndarray,
    session_index: pd.DatetimeIndex,
    initial_equity: float = CLEAN_EQUITY,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """Replay weighted realized sleeve returns per NY-rollover exit session date."""
    r_a = pd.Series(0.0, index=session_index, dtype=float)
    r_b = pd.Series(0.0, index=session_index, dtype=float)

    w_arr = np.asarray(weights, dtype=float)
    for (_, row), w in zip(trades_df.iterrows(), w_arr):
        exit_sess = _session_date(row["exit_time"])
        if exit_sess not in r_a.index:
            continue
        contrib = float(w) * float(row["ret_on_entry"])
        if row["sleeve"] == "h4":
            r_a.loc[exit_sess] += contrib
        else:
            r_b.loc[exit_sess] += contrib

    r_comb = 0.5 * r_a + 0.5 * r_b
    eq_a = initial_equity * (1.0 + r_a).cumprod()
    eq_b = initial_equity * (1.0 + r_b).cumprod()
    eq_comb = initial_equity * (1.0 + r_comb).cumprod()
    return eq_a, eq_b, eq_comb


def _plot_phase3c(
    exp1: dict[str, Any],
    exp2_curves: dict[str, pd.Series],
    exp2_years: list[dict[str, Any]],
    exp3_curves: dict[str, pd.Series],
    wf: dict[str, Any],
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
            "font.size": 8.8,
        }
    )

    fig = plt.figure(figsize=(14.0, 9.4))
    gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.33, wspace=0.22)

    # Panel A: Experiment 1 — Normalized Combined & D1 curves
    ax_a = fig.add_subplot(gs[0, 0])
    palette = {
        "p_10k_05": ("#64748b", "10k @ 0.5%"),
        "p_10k_10": ("#f59e0b", "10k @ 1.0%"),
        "p_50k_05": ("#7c3aed", "50k @ 0.5% (Cent eq.)"),
    }
    for key, (col, lbl) in palette.items():
        prof = exp1["profiles"][key]
        dcomb = prof["_dcomb"]
        d1_eq = prof["_aligned"]["b"]
        norm_c = (dcomb / prof["initial_equity"] - 1.0) * 100.0
        norm_b = (d1_eq / prof["initial_equity"] - 1.0) * 100.0
        dm_c = prof["combined_50_50"]["daily_metrics"]
        sk_d1 = prof["v2b_d1"]["metrics"]["skipped_min_lot"]
        ax_a.plot(norm_c.index, norm_c, color=col, linewidth=1.9, label=f"Comb {lbl} ({dm_c['total_return_pct']:+.1f}%, Shp {dm_c['sharpe_daily_252']:.2f})")
        ax_a.plot(norm_b.index, norm_b, color=col, linewidth=1.05, linestyle="--", alpha=0.80, label=f"D1 {lbl} (skip={sk_d1})")
    ax_a.axhline(0.0, color="#111827", linewidth=0.7, linestyle=":")
    ax_a.xaxis.set_major_locator(mdates.YearLocator(1))
    ax_a.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax_a.set_ylabel("Cumulative Return (%)")
    ax_a.set_title("A. Exp 1: Efek Bottleneck min_lot D1 & Ukuran Risiko (IS 2018-2023)", fontsize=10.0, fontweight="bold")
    ax_a.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, fontsize=6.9, ncol=1)

    # Panel B: Experiment 2 — Split vertically into Equity (top) + Annual Bars (bottom)
    gs_b = gridspec.GridSpecFromSubplotSpec(2, 1, subplot_spec=gs[0, 1], height_ratios=[1.35, 1.0], hspace=0.22)
    ax_b1 = fig.add_subplot(gs_b[0])
    eq_sym = (exp2_curves["sym"] / CLEAN_EQUITY - 1.0) * 100.0
    eq_asy = (exp2_curves["asym"] / CLEAN_EQUITY - 1.0) * 100.0
    m_sym = _enrich_daily_metrics(exp2_curves["sym"])
    m_asy = _enrich_daily_metrics(exp2_curves["asym"])
    ax_b1.plot(eq_sym.index, eq_sym, color="#1d4ed8", linewidth=1.8, label=f"Sym 1.0L/1.0S ({m_sym['total_return_pct']:+.1f}%, Shp {m_sym['sharpe_daily_252']:.2f}, Cal {m_sym['calmar']:.2f})")
    ax_b1.plot(eq_asy.index, eq_asy, color="#059669", linewidth=1.9, label=f"Asym 1.0L/0.5S ({m_asy['total_return_pct']:+.1f}%, Shp {m_asy['sharpe_daily_252']:.2f}, Cal {m_asy['calmar']:.2f})")
    ax_b1.axhline(0.0, color="#111827", linewidth=0.7, linestyle=":")
    ax_b1.xaxis.set_major_locator(mdates.YearLocator(1))
    ax_b1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax_b1.set_ylabel("Return (%)")
    ax_b1.set_title("B. Exp 2: Symmetric vs Asymmetric L/S ($50k @ 0.5%, Replay)", fontsize=10.0, fontweight="bold")
    ax_b1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.0)

    ax_b2 = fig.add_subplot(gs_b[1])
    years = [r["year"] for r in exp2_years]
    xy = np.arange(len(years))
    rs_y = [r["symmetric"]["return_pct"] for r in exp2_years]
    ra_y = [r["asymmetric"]["return_pct"] for r in exp2_years]
    ax_b2.bar(xy - 0.18, rs_y, width=0.35, color="#1d4ed8", alpha=0.85, label="Sym")
    ax_b2.bar(xy + 0.18, ra_y, width=0.35, color="#059669", alpha=0.85, label="Asym")
    ax_b2.axhline(0.0, color="#111827", linewidth=0.8)
    ax_b2.set_xticks(xy)
    ax_b2.set_xticklabels([str(y) for y in years])
    ax_b2.set_ylabel("Yr Ret (%)")
    ax_b2.legend(loc="best", frameon=True, facecolor="white", framealpha=0.9, fontsize=7.0, ncol=2)

    # Panel C: Experiment 3 — Exact OOF Window Equity Curves
    ax_c = fig.add_subplot(gs[1, 0])
    styles_c = [
        ("unfiltered", "#475569", 1.9, "-", "Unfiltered 50/50"),
        ("rule_based", "#d97706", 1.8, "--", "Rule-Based (ADX/ER)"),
        ("ai_soft", "#7c3aed", 1.95, "-", "AI Soft-Sizing (LogReg)"),
    ]
    for key, col, lw, ls, lbl in styles_c:
        ser = exp3_curves[key]
        norm = (ser / CLEAN_EQUITY - 1.0) * 100.0
        dm = _enrich_daily_metrics(ser)
        ax_c.plot(
            norm.index,
            norm,
            color=col,
            linewidth=lw,
            linestyle=ls,
            label=f"{lbl} ({dm['total_return_pct']:+.2f}%, Shp {dm['sharpe_daily_252']:.2f}, DD {dm['max_drawdown_daily_pct']:.2f}%)",
        )
    ax_c.axhline(0.0, color="#111827", linewidth=0.7, linestyle=":")
    ax_c.xaxis.set_major_locator(mdates.MonthLocator(interval=6))
    ax_c.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax_c.set_ylabel("OOF Return (%)")
    ax_c.set_title("C. Exp 3: Perbandingan OOF Identik (Purged WF CV, Embargo 120h)", fontsize=10.0, fontweight="bold")
    ax_c.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.1)

    # Panel D: ROC Curve + Probability Distribution
    gs_d = gridspec.GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[1, 1], wspace=0.30)
    ax_d1 = fig.add_subplot(gs_d[0])
    fpr, tpr, _ = roc_curve(wf["oof_y"], wf["oof_p_lr"])
    cm = wf["classification_metrics"]
    ax_d1.plot(fpr, tpr, color="#7c3aed", linewidth=1.9, label=f"LogReg AUC={cm['logreg']['roc_auc']:.3f}")
    ax_d1.plot([0, 1], [0, 1], color="#9ca3af", linestyle="--", linewidth=1.0, label="Dummy (0.500)")
    ax_d1.set_xlabel("False Positive Rate")
    ax_d1.set_ylabel("True Positive Rate")
    ax_d1.set_title("D1. ROC OOF (v2.0)", fontsize=9.5, fontweight="bold")
    ax_d1.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.92, fontsize=7.2)

    ax_d2 = fig.add_subplot(gs_d[1])
    p_lr = wf["oof_p_lr"]
    y_oof = wf["oof_y"]
    bins = np.linspace(max(0.0, float(p_lr.min()) - 0.05), min(1.0, float(p_lr.max()) + 0.05), 14)
    ax_d2.hist(p_lr[y_oof == 0], bins=bins, alpha=0.55, color="#ef4444", label="Loss (y=0)", density=True)
    ax_d2.hist(p_lr[y_oof == 1], bins=bins, alpha=0.55, color="#10b981", label="Win (y=1)", density=True)
    ax_d2.axvline(AI_P_LOW, color="#374151", linestyle=":", linewidth=1.0, label=f"Map [{AI_P_LOW:.2f},{AI_P_HIGH:.2f}]")
    ax_d2.axvline(AI_P_HIGH, color="#374151", linestyle=":", linewidth=1.0)
    ax_d2.set_xlabel("Predicted p(win)")
    ax_d2.set_ylabel("Density")
    ax_d2.set_title("D2. Sebaran p_OOF", fontsize=9.5, fontweight="bold")
    ax_d2.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.92, fontsize=6.7)

    fig.suptitle(
        "Fase 3C — Sizing D1, Asimetri L/S & Regime/AI Soft-Sizing v2.0 (IS 2018-2023, Holdout >=2024 Terkunci)",
        fontsize=12.0,
        fontweight="bold",
        y=0.985,
    )
    subtitle = (
        f"Biaya: spread aktual + slip={DEFAULT_SLIPPAGE_POINTS:.0f} pts/sisi | max_spr/ATR={DEFAULT_MAX_SPREAD_ATR_RATIO} "
        f"| OOF trades={cm['oof_trades']} (Log-Loss LR={cm['logreg']['log_loss']:.4f} vs Dummy={cm['dummy']['log_loss']:.4f}, "
        f"Brier LR={cm['logreg']['brier']:.4f} vs Dummy={cm['dummy']['brier']:.4f})"
    )
    fig.text(0.5, 0.946, subtitle, ha="center", fontsize=8.3, color="#4b5563")
    fig.subplots_adjust(left=0.06, right=0.98, top=0.90, bottom=0.06)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def _strip_private(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def run_phase3c() -> dict[str, Any]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_h1 = load_h1_multiyear_in_sample(H1_MULTIYEAR_PATH, V2_IS_END_UTC)
    df_h4 = resample_ohlcv_causal(df_h1, "4h")
    df_d1 = resample_ohlcv_causal(df_h1, "1D", d1_session_offset_hours=DEFAULT_D1_SESSION_OFFSET_HOURS)

    sig_h4 = generate_h4_chandelier_signals(df_h4, H4ChandelierParams())
    sig_d1 = generate_d1_turtle_s1_signals(df_d1, D1TurtleParams())

    # ------------------------------------------------------------------
    # Experiment 1: Bottleneck min_lot D1 & Exness Cent capital table
    # ------------------------------------------------------------------
    p_10k_05 = _run_profile(df_h4, sig_h4, df_d1, sig_d1, 10_000.0, 0.005)
    p_10k_10 = _run_profile(df_h4, sig_h4, df_d1, sig_d1, 10_000.0, 0.010)
    p_50k_05 = _run_profile(df_h4, sig_h4, df_d1, sig_d1, CLEAN_EQUITY, CLEAN_RISK_PCT)
    cap_table = _capital_table(df_h4, df_d1)

    exp1 = {
        "profiles": {
            "p_10k_05": p_10k_05,
            "p_10k_10": p_10k_10,
            "p_50k_05": p_50k_05,
        },
        "capital_table": cap_table,
    }

    # Build clean pooled dataset from ($50k, 0.5%)
    pool = build_pooled_v2_dataset(
        df_h4,
        df_d1,
        p_50k_05["_res_a"],
        p_50k_05["_res_b"],
        spec=EXNESS_XAUUSDM_SPEC,
        initial_equity=CLEAN_EQUITY,
    )
    full_sessions = pd.DatetimeIndex(p_50k_05["_aligned"].index)

    # Sanity check: compare realized-on-exit 1.0x replay vs actual MTM combined curve on $50k @ 0.5%.
    w_ones_full = np.ones(len(pool), dtype=float)
    eq_a_rep, eq_b_rep, eq_sym = _replay_combined_daily(pool, w_ones_full, full_sessions, CLEAN_EQUITY)
    mtm_ret = p_50k_05["combined_50_50"]["daily_metrics"]["total_return_pct"]
    rep_ret = _enrich_daily_metrics(eq_sym)["total_return_pct"]

    # ------------------------------------------------------------------
    # Experiment 2: Structural Long/Short Weighting (1.0L/1.0S vs 1.0L/0.5S)
    # ------------------------------------------------------------------
    w_asym = np.where(pool["direction"].to_numpy(dtype=int) == 1, 1.0, 0.5).astype(float)
    _, _, eq_asym = _replay_combined_daily(pool, w_asym, full_sessions, CLEAN_EQUITY)

    m_sym = _enrich_daily_metrics(eq_sym)
    m_asy = _enrich_daily_metrics(eq_asym)
    years = sorted(int(y) for y in full_sessions.year.unique())
    exp2_years: list[dict[str, Any]] = []
    for y in years:
        exp2_years.append(
            {
                "year": y,
                "symmetric": _year_daily_metrics(eq_sym, y),
                "asymmetric": _year_daily_metrics(eq_asym, y),
                "buy_and_hold": _year_daily_metrics(p_50k_05["_aligned"]["bh"], y),
            }
        )

    keep_asym = (
        (m_asy["sharpe_daily_252"] > m_sym["sharpe_daily_252"])
        and (m_asy["calmar"] > m_sym["calmar"])
        and (m_asy["max_drawdown_daily_pct"] <= m_sym["max_drawdown_daily_pct"])
    )
    exp2_verdict = "KEEP" if keep_asym else "DROP"

    exp2 = {
        "base_profile": "$50,000 @ 0.5% risk/trade (equiv. $500 USD / 50,000 USC on XAUUSDc)",
        "replay_vs_mtm_check": {
            "mtm_combined_return_pct": mtm_ret,
            "replay_1x_combined_return_pct": rep_ret,
            "diff_pct_pts": round(rep_ret - mtm_ret, 2),
        },
        "symmetric_1L_1S": {
            "daily_metrics": m_sym,
            "trades": _weighted_trade_metrics(pool, w_ones_full),
            "h4_sleeve_return_pct": round((float(eq_a_rep.iloc[-1]) / CLEAN_EQUITY - 1.0) * 100.0, 2),
            "d1_sleeve_return_pct": round((float(eq_b_rep.iloc[-1]) / CLEAN_EQUITY - 1.0) * 100.0, 2),
        },
        "asymmetric_1L_05S": {
            "daily_metrics": m_asy,
            "trades": _weighted_trade_metrics(pool, w_asym),
        },
        "by_year": exp2_years,
        "verdict": exp2_verdict,
        "verdict_reason": (
            f"ShpD {m_sym['sharpe_daily_252']:.3f} -> {m_asy['sharpe_daily_252']:.3f}, "
            f"Calmar {m_sym['calmar']:.3f} -> {m_asy['calmar']:.3f}, "
            f"DD {m_sym['max_drawdown_daily_pct']:.2f}% -> {m_asy['max_drawdown_daily_pct']:.2f}%"
        ),
    }

    # ------------------------------------------------------------------
    # Experiment 3: Rule-Based Regime Filter vs AI Soft-Sizing v2.0 (OOF)
    # ------------------------------------------------------------------
    wf = run_purged_wf_v2(
        pool,
        initial_train_trades=DEFAULT_INITIAL_TRAIN_TRADES,
        test_block_trades=DEFAULT_TEST_BLOCK_TRADES,
        embargo_hours=DEFAULT_EMBARGO_HOURS,
    )
    oof_pool = pool.iloc[wf["oof_indices"]].copy().reset_index(drop=True)
    w_oof_unf = np.ones(len(oof_pool), dtype=float)
    w_oof_rule = rule_based_regime_weight(oof_pool)
    w_oof_ai = wf["oof_weights_ai"]

    oof_start_sess = min(_session_date(ts) for ts in oof_pool["entry_time"])
    oof_end_sess = max(_session_date(ts) for ts in oof_pool["exit_time"])
    # Include one anchor session prior to oof_start_sess so day-1 returns are anchored cleanly at 50k.
    oof_sessions = full_sessions[(full_sessions >= oof_start_sess) & (full_sessions <= oof_end_sess)]
    if len(oof_sessions) == 0:
        raise ValueError("Jendela tanggal OOF kosong.")

    _, _, eq_oof_unf = _replay_combined_daily(oof_pool, w_oof_unf, oof_sessions, CLEAN_EQUITY)
    _, _, eq_oof_rule = _replay_combined_daily(oof_pool, w_oof_rule, oof_sessions, CLEAN_EQUITY)
    _, _, eq_oof_ai = _replay_combined_daily(oof_pool, w_oof_ai, oof_sessions, CLEAN_EQUITY)

    m_oof_unf = _enrich_daily_metrics(eq_oof_unf)
    m_oof_rule = _enrich_daily_metrics(eq_oof_rule)
    m_oof_ai = _enrich_daily_metrics(eq_oof_ai)

    # Full 6-year descriptive check for Rule-Based (no tuning, purely diagnostic).
    w_full_rule = rule_based_regime_weight(pool)
    _, _, eq_full_rule = _replay_combined_daily(pool, w_full_rule, full_sessions, CLEAN_EQUITY)
    m_full_rule = _enrich_daily_metrics(eq_full_rule)

    cm = wf["classification_metrics"]
    keep_rule = (
        (m_oof_rule["sharpe_daily_252"] > m_oof_unf["sharpe_daily_252"])
        and (m_oof_rule["calmar"] > m_oof_unf["calmar"])
        and (m_oof_rule["max_drawdown_daily_pct"] <= m_oof_unf["max_drawdown_daily_pct"])
    )
    ai_beats_dummy = (
        (cm["logreg"]["log_loss"] < cm["dummy"]["log_loss"])
        and (cm["logreg"]["brier"] < cm["dummy"]["brier"])
    )
    keep_ai = (
        ai_beats_dummy
        and (m_oof_ai["sharpe_daily_252"] > m_oof_unf["sharpe_daily_252"])
        and (m_oof_ai["calmar"] > m_oof_unf["calmar"])
        and (m_oof_ai["max_drawdown_daily_pct"] <= m_oof_unf["max_drawdown_daily_pct"])
    )

    # Also test transparent descriptive combo: Rule-Based vs Asymmetric+OOF window for context only.
    exp3 = {
        "pool_summary": {
            "total_pooled_trades": int(len(pool)),
            "h4_trades": int((pool["sleeve"] == "h4").sum()),
            "d1_trades": int((pool["sleeve"] == "d1").sum()),
            "finite_all_8_features": int(np.isfinite(pool[wf["feature_columns"]].to_numpy(dtype=float)).all(axis=1).sum()),
            "win_rate_pct": round(float(pool["y"].mean() * 100.0), 2),
        },
        "oof_window": {
            "start_session_utc": oof_sessions[0].isoformat(),
            "end_session_utc": oof_sessions[-1].isoformat(),
            "session_days": int(len(oof_sessions)),
            "oof_trades": int(len(oof_pool)),
            "oof_h4_trades": int((oof_pool["sleeve"] == "h4").sum()),
            "oof_d1_trades": int((oof_pool["sleeve"] == "d1").sum()),
        },
        "wf_config": {
            "model": "SimpleImputer(median) + StandardScaler + LogisticRegression(alpha=2.0)",
            "initial_train_trades": DEFAULT_INITIAL_TRAIN_TRADES,
            "test_block_trades": DEFAULT_TEST_BLOCK_TRADES,
            "embargo_hours": DEFAULT_EMBARGO_HOURS,
            "rule_thresholds": {
                "adx_14_lt": RULE_ADX_THRESHOLD,
                "kaufman_er_20_lt": RULE_ER_THRESHOLD,
                "choppy_weight": RULE_CHOPPY_WEIGHT,
            },
            "ai_soft_map": {"p_low": AI_P_LOW, "p_high": AI_P_HIGH, "w_min": AI_W_MIN, "w_max": AI_W_MAX},
        },
        "classification_metrics": cm,
        "folds": wf["folds"],
        "last_fold_coefs": wf["last_fold_coefs"],
        "last_fold_intercept": wf["last_fold_intercept"],
        "variants_oof": {
            "unfiltered_50_50": {
                "daily_metrics": m_oof_unf,
                "trades": _weighted_trade_metrics(oof_pool, w_oof_unf),
            },
            "rule_based_regime": {
                "daily_metrics": m_oof_rule,
                "trades": _weighted_trade_metrics(oof_pool, w_oof_rule),
                "pct_flagged_choppy": round(float((w_oof_rule < 1.0).mean() * 100.0), 2),
            },
            "ai_soft_sizing_v2": {
                "daily_metrics": m_oof_ai,
                "trades": _weighted_trade_metrics(oof_pool, w_oof_ai),
                "weight_min": round(float(w_oof_ai.min()), 3),
                "weight_mean": round(float(w_oof_ai.mean()), 3),
                "weight_max": round(float(w_oof_ai.max()), 3),
            },
        },
        "descriptive_full_6y_rule_based": {
            "daily_metrics": m_full_rule,
            "pct_flagged_choppy": round(float((w_full_rule < 1.0).mean() * 100.0), 2),
            "trades": _weighted_trade_metrics(pool, w_full_rule),
        },
        "verdicts": {
            "rule_based_regime": "KEEP" if keep_rule else "DROP",
            "rule_based_reason": (
                f"OOF ShpD {m_oof_unf['sharpe_daily_252']:.3f} -> {m_oof_rule['sharpe_daily_252']:.3f}, "
                f"Calmar {m_oof_unf['calmar']:.3f} -> {m_oof_rule['calmar']:.3f}, "
                f"DD {m_oof_unf['max_drawdown_daily_pct']:.2f}% -> {m_oof_rule['max_drawdown_daily_pct']:.2f}%"
            ),
            "ai_soft_sizing_v2": "KEEP" if keep_ai else "DROP",
            "ai_beats_dummy_calibration": bool(ai_beats_dummy),
            "ai_reason": (
                f"LL {cm['logreg']['log_loss']:.4f} vs Dummy {cm['dummy']['log_loss']:.4f}, "
                f"Brier {cm['logreg']['brier']:.4f} vs Dummy {cm['dummy']['brier']:.4f}, "
                f"OOF ShpD {m_oof_unf['sharpe_daily_252']:.3f} -> {m_oof_ai['sharpe_daily_252']:.3f}, "
                f"Calmar {m_oof_unf['calmar']:.3f} -> {m_oof_ai['calmar']:.3f}, "
                f"DD {m_oof_unf['max_drawdown_daily_pct']:.2f}% -> {m_oof_ai['max_drawdown_daily_pct']:.2f}%"
            ),
        },
    }

    chart_path = RESULTS_DIR / "v2_phase3c_is.png"
    _plot_phase3c(
        exp1,
        {"sym": eq_sym, "asym": eq_asym},
        exp2_years,
        {"unfiltered": eq_oof_unf, "rule_based": eq_oof_rule, "ai_soft": eq_oof_ai},
        wf,
        chart_path,
    )

    payload = {
        "segment": "V2_IN_SAMPLE_ONLY",
        "is_lock_end_utc": V2_IS_END_UTC.isoformat(),
        "holdout_status": "LOCKED (>= 2024-01-01 UTC not loaded)",
        "data_end_utc": df_h1["time"].iloc[-1].isoformat(),
        "h1_bars": int(len(df_h1)),
        "h4_bars": int(len(df_h4)),
        "d1_bars": int(len(df_d1)),
        "cost_config": {
            "slippage_points_per_side": DEFAULT_SLIPPAGE_POINTS,
            "commission_per_lot": 0.0,
            "extra_cost_points": 0,
            "max_spread_atr_ratio": DEFAULT_MAX_SPREAD_ATR_RATIO,
            "h4_friday_flat": False,
        },
        "experiment_1": {
            "profiles": {k: _strip_private(v) for k, v in exp1["profiles"].items()},
            "capital_table": cap_table,
        },
        "experiment_2": exp2,
        "experiment_3": exp3,
        "chart": str(chart_path.relative_to(PROJECT_ROOT)),
    }

    out_json = RESULTS_DIR / "v2_phase3c_is.json"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    s = run_phase3c()
    print("=== FASE 3C — IS v2.0 (2018-2023 ONLY, HOLDOUT >=2024 TERKUNCI) ===")
    print(f"Data end UTC: {s['data_end_utc']} | Bars: H1={s['h1_bars']:,}, H4={s['h4_bars']:,}, D1={s['d1_bars']:,}")

    print("\n--- EXPERIMENT 1: BOTTLENECK min_lot D1 ---")
    for pk in ("p_10k_05", "p_10k_10", "p_50k_05"):
        pr = s["experiment_1"]["profiles"][pk]
        a_m, a_d = pr["v2a_h4"]["metrics"], pr["v2a_h4"]["daily_metrics"]
        b_m, b_d = pr["v2b_d1"]["metrics"], pr["v2b_d1"]["daily_metrics"]
        c_p, c_d = pr["combined_50_50"]["pooled_trades"], pr["combined_50_50"]["daily_metrics"]
        print(
            f"[{pk}: ${pr['initial_equity']:,.0f} @ {pr['risk_per_trade_pct']*100:.1f}%] "
            f"H4(T={a_m['total_trades']},skip={a_m['skipped_min_lot']},Ret={a_d['total_return_pct']:+.2f}%,Shp={a_d['sharpe_daily_252']:.3f},DD={a_d['max_drawdown_daily_pct']:.2f}%) | "
            f"D1(T={b_m['total_trades']},skip={b_m['skipped_min_lot']},Ret={b_d['total_return_pct']:+.2f}%,Shp={b_d['sharpe_daily_252']:.3f},DD={b_d['max_drawdown_daily_pct']:.2f}%,PF={b_m['profit_factor']}) | "
            f"Comb(Ret={c_d['total_return_pct']:+.2f}%,CAGR={c_d['cagr_pct']:+.2f}%,Shp={c_d['sharpe_daily_252']:.3f},DD={c_d['max_drawdown_daily_pct']:.2f}%,Cal={c_d['calmar']:.3f},PF={c_p['profit_factor']},corr={pr['combined_50_50']['correlation_daily_all']:+.3f})"
        )

    print("\n--- TABEL MODAL MINIMUM (XAUUSDc 1 oz/lot & XAUUSDm 100 oz/lot) ---")
    for tf, info in s["experiment_1"]["capital_table"].items():
        print(f"  {tf} ({info['valid_atr_bars']} bar):")
        for r in info["rows"]:
            print(
                f"    {r['percentile']:3s}: 2xATR=${r['sl_2atr_usd_per_oz']:6.2f} | "
                f"Cent 0.5%=${r['xauusdc_0_5pct_usd']:6.2f} ({r['xauusdc_0_5pct_usc']:,.0f} USC) | "
                f"Cent 1.0%=${r['xauusdc_1_0pct_usd']:6.2f} | m 0.5%=${r['xauusdm_0_5pct_usd']:,.0f}"
            )

    e2 = s["experiment_2"]
    print("\n--- EXPERIMENT 2: SYMMETRIC vs ASYMMETRIC L/S ($50k @ 0.5% Replay) ---")
    print(f"Replay vs MTM check: MTM={e2['replay_vs_mtm_check']['mtm_combined_return_pct']:+.2f}% vs Replay={e2['replay_vs_mtm_check']['replay_1x_combined_return_pct']:+.2f}% (diff={e2['replay_vs_mtm_check']['diff_pct_pts']:+.2f} pp)")
    for lbl, key in (("Sym  1.0L/1.0S", "symmetric_1L_1S"), ("Asym 1.0L/0.5S", "asymmetric_1L_05S")):
        d = e2[key]["daily_metrics"]
        t = e2[key]["trades"]
        print(
            f"  {lbl}: Ret={d['total_return_pct']:+.2f}% CAGR={d['cagr_pct']:+.2f}% ShpD={d['sharpe_daily_252']:.3f} "
            f"DD={d['max_drawdown_daily_pct']:.2f}% Cal={d['calmar']:.3f} | PF={t['profit_factor']} ExpW={t['expectancy_r_weighted']:+.3f}R"
        )
    print(f"  Verdict Asymmetric L/S: {e2['verdict']} ({e2['verdict_reason']})")

    e3 = s["experiment_3"]
    print("\n--- EXPERIMENT 3: REGIME & AI SOFT-SIZING v2.0 (OOF IDENTIK) ---")
    print(f"Pool: {e3['pool_summary']} | OOF Window: {e3['oof_window']}")
    print(f"Classification: {e3['classification_metrics']}")
    for f in e3["folds"]:
        print(
            f"  Fold {f['fold']}: cand={f['train_candidates']} purge={f['purged_count']}(H4={f['purged_h4']},D1={f['purged_d1']}) "
            f"used={f['train_used']}(imp={f['train_imputed_rows']}) te={f['test_count']}(imp={f['test_imputed_rows']}) "
            f"AUC={f['roc_auc']} LL={f['log_loss_lr']}/{f['log_loss_dummy']} Br={f['brier_lr']}/{f['brier_dummy']}"
        )
    for lbl, key in (("Unfiltered", "unfiltered_50_50"), ("Rule-Based", "rule_based_regime"), ("AI Soft v2", "ai_soft_sizing_v2")):
        d = e3["variants_oof"][key]["daily_metrics"]
        t = e3["variants_oof"][key]["trades"]
        print(
            f"  OOF {lbl:10s}: Ret={d['total_return_pct']:+.2f}% CAGR={d['cagr_pct']:+.2f}% ShpD={d['sharpe_daily_252']:.3f} "
            f"DD={d['max_drawdown_daily_pct']:.2f}% Cal={d['calmar']:.3f} | avgW={t['avg_weight']:.3f} PF={t['profit_factor']} ExpW={t['expectancy_r_weighted']:+.3f}R"
        )
    print(f"  Last-fold coefs: {e3['last_fold_coefs']} (intercept={e3['last_fold_intercept']})")
    print(f"  Full 6y Rule-Based (descriptive): {e3['descriptive_full_6y_rule_based']['daily_metrics']} choppy={e3['descriptive_full_6y_rule_based']['pct_flagged_choppy']}%")
    print(f"  VERDICT Rule-Based: {e3['verdicts']['rule_based_regime']} ({e3['verdicts']['rule_based_reason']})")
    print(f"  VERDICT AI Soft v2: {e3['verdicts']['ai_soft_sizing_v2']} ({e3['verdicts']['ai_reason']})")
    print(f"Chart: {s['chart']}")


if __name__ == "__main__":
    main()