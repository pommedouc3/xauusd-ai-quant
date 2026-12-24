"""Weekend gap ablation and Fase 2C AI Meta-Labeling (Purged Walk-Forward, IS Only).

Strictly locked to In-Sample H1 bars (``<= 2026-06-30 23:00 UTC``).
Never loads, evaluates, or prints Out-of-Sample bars (``>= 2026-07-01 UTC``).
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
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score, roc_curve
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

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
    from .compare_baselines import _daily_equity, _daily_metrics
    from .risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig, SymbolSpec
    from .strategy_baseline import BaselineParams, compute_wilder_atr, generate_baseline_signals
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
    from compare_baselines import _daily_equity, _daily_metrics
    from risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig, SymbolSpec
    from strategy_baseline import BaselineParams, compute_wilder_atr, generate_baseline_signals
    from strategy_pullback import PullbackParams, generate_pullback_signals

PROJECT_ROOT = Path(__file__).resolve().parent.parent

FEATURE_COLUMNS: tuple[str, ...] = (
    "strategy_is_breakout",
    "direction_is_long",
    "atr_pct",
    "ema_spread_atr",
    "dist_ema20_atr",
    "spread_to_atr",
    "bar_range_atr",
    "hour_sin",
    "hour_cos",
)

INITIAL_TRAIN_TRADES = 100
TEST_BLOCK_TRADES = 45
EMBARGO_HOURS = 48
BINARY_THRESHOLD = 0.40
SOFT_P_LOW = 0.30
SOFT_P_HIGH = 0.55
SOFT_W_MIN = 0.25
SOFT_W_MAX = 1.00


def build_causal_bar_features(
    df: pd.DataFrame,
    spec: SymbolSpec = EXNESS_XAUUSDM_SPEC,
) -> pd.DataFrame:
    """Compute strictly causal bar-level state features on closed bar ``t``."""
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    spread_price = df["spread"].astype(float) * spec.point

    ema20 = close.ewm(span=20, adjust=False, min_periods=20).mean()
    ema50 = close.ewm(span=50, adjust=False, min_periods=50).mean()
    ema200 = close.ewm(span=200, adjust=False, min_periods=200).mean()
    atr14 = compute_wilder_atr(df, period=14)

    hour = df["time"].dt.hour.astype(float)
    angle = 2.0 * math.pi * hour / 24.0

    feats = pd.DataFrame(index=df.index)
    feats["time"] = df["time"]
    feats["atr_pct"] = atr14 / close
    feats["raw_ema_spread_atr"] = (ema50 - ema200) / atr14
    feats["raw_dist_ema20_atr"] = (close - ema20) / atr14
    feats["spread_to_atr"] = spread_price / atr14
    feats["bar_range_atr"] = (high - low) / atr14
    feats["hour_sin"] = np.sin(angle)
    feats["hour_cos"] = np.cos(angle)
    return feats


def build_pooled_trade_dataset(
    df_is: pd.DataFrame,
    res_a: dict[str, Any],
    res_b: dict[str, Any],
    spec: SymbolSpec = EXNESS_XAUUSDM_SPEC,
) -> pd.DataFrame:
    """Build pooled A + B trade table with 9 causal signal-bar features and binary meta-label."""
    bar_feats = build_causal_bar_features(df_is, spec).set_index("time")

    rows: list[dict[str, Any]] = []
    for strategy_name, is_breakout, res in (
        ("breakout", 1.0, res_a),
        ("pullback", 0.0, res_b),
    ):
        for t in res["trades"]:
            f = bar_feats.loc[t.signal_time]
            direction = float(t.direction)
            rows.append(
                {
                    "strategy": strategy_name,
                    "signal_time": t.signal_time,
                    "entry_time": t.entry_time,
                    "exit_time": t.exit_time,
                    "direction": int(t.direction),
                    "lots": float(t.lots),
                    "initial_risk_money": float(t.initial_risk_money),
                    "pnl_money": float(t.pnl_money),
                    "r_multiple": float(t.r_multiple),
                    "exit_reason": t.exit_reason,
                    "y": 1 if t.r_multiple > 0 else 0,
                    "strategy_is_breakout": is_breakout,
                    "direction_is_long": 1.0 if t.direction == 1 else 0.0,
                    "atr_pct": float(f["atr_pct"]),
                    "ema_spread_atr": direction * float(f["raw_ema_spread_atr"]),
                    "dist_ema20_atr": direction * float(f["raw_dist_ema20_atr"]),
                    "spread_to_atr": float(f["spread_to_atr"]),
                    "bar_range_atr": float(f["bar_range_atr"]),
                    "hour_sin": float(f["hour_sin"]),
                    "hour_cos": float(f["hour_cos"]),
                }
            )

    pool = pd.DataFrame(rows)
    pool = pool.sort_values(["signal_time", "strategy"]).reset_index(drop=True)
    return pool


def purge_train_indices(
    trades_df: pd.DataFrame,
    train_candidate_indices: np.ndarray | list[int],
    test_indices: np.ndarray | list[int],
    embargo_hours: int = EMBARGO_HOURS,
) -> tuple[np.ndarray, int]:
    """Remove any training trade whose interval overlaps the embargoed test window (cross-strategy)."""
    embargo = pd.Timedelta(hours=embargo_hours)
    test_slice = trades_df.iloc[list(test_indices)]
    test_start = test_slice["entry_time"].min() - embargo
    test_end = test_slice["exit_time"].max() + embargo

    kept: list[int] = []
    purged_count = 0
    for idx in train_candidate_indices:
        row = trades_df.iloc[int(idx)]
        overlaps = (row["entry_time"] <= test_end) and (row["exit_time"] >= test_start)
        if overlaps:
            purged_count += 1
        else:
            kept.append(int(idx))
    return np.array(kept, dtype=int), purged_count


def soft_size_weight(probs: np.ndarray) -> np.ndarray:
    """Linearly map probability [0.30, 0.55] to [0.25, 1.00] without tuning."""
    scaled = SOFT_W_MIN + (SOFT_W_MAX - SOFT_W_MIN) * (probs - SOFT_P_LOW) / (SOFT_P_HIGH - SOFT_P_LOW)
    return np.clip(scaled, SOFT_W_MIN, SOFT_W_MAX)


def _make_logreg() -> Pipeline:
    # Default LogisticRegression penalty is L2 across sklearn 1.x (avoids deprecation in sklearn 1.10+).
    return Pipeline(
        [
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(C=0.5, max_iter=1000, random_state=42)),
        ]
    )


def _make_rf() -> RandomForestClassifier:
    return RandomForestClassifier(
        n_estimators=200,
        max_depth=3,
        min_samples_leaf=15,
        random_state=42,
    )


def run_purged_walk_forward(
    pool: pd.DataFrame,
    initial_train_trades: int = INITIAL_TRAIN_TRADES,
    test_block_trades: int = TEST_BLOCK_TRADES,
    embargo_hours: int = EMBARGO_HOURS,
) -> dict[str, Any]:
    """Run expanding purged & embargoed walk-forward CV across pooled A + B trades."""
    n = len(pool)
    if n <= initial_train_trades:
        raise ValueError(f"Jumlah trade ({n}) tidak cukup untuk initial_train_trades={initial_train_trades}.")

    x_all = pool[list(FEATURE_COLUMNS)].to_numpy(dtype=float)
    y_all = pool["y"].to_numpy(dtype=int)

    oof_indices: list[int] = []
    oof_p_dummy: list[float] = []
    oof_p_lr: list[float] = []
    oof_p_rf: list[float] = []
    fold_logs: list[dict[str, Any]] = []
    last_lr_coefs: dict[str, float] = {}

    fold_num = 1
    test_start_idx = initial_train_trades
    while test_start_idx < n:
        test_end_idx = min(test_start_idx + test_block_trades, n)
        cand_train = np.arange(0, test_start_idx)
        test_idx = np.arange(test_start_idx, test_end_idx)

        purged_train, purged_cnt = purge_train_indices(
            pool,
            cand_train,
            test_idx,
            embargo_hours=embargo_hours,
        )
        if len(purged_train) < 20 or len(np.unique(y_all[purged_train])) < 2:
            test_start_idx = test_end_idx
            continue

        x_tr, y_tr = x_all[purged_train], y_all[purged_train]
        x_te, y_te = x_all[test_idx], y_all[test_idx]

        base_rate = float(y_tr.mean())
        p_dummy = np.full(len(test_idx), base_rate, dtype=float)

        lr = _make_logreg()
        lr.fit(x_tr, y_tr)
        p_lr = lr.predict_proba(x_te)[:, 1]
        last_lr_coefs = {
            col: round(float(c), 4) for col, c in zip(FEATURE_COLUMNS, lr.named_steps["clf"].coef_[0])
        }

        rf = _make_rf()
        rf.fit(x_tr, y_tr)
        p_rf = rf.predict_proba(x_te)[:, 1]

        oof_indices.extend(test_idx.tolist())
        oof_p_dummy.extend(p_dummy.tolist())
        oof_p_lr.extend(p_lr.tolist())
        oof_p_rf.extend(p_rf.tolist())

        has_both = len(np.unique(y_te)) == 2
        fold_logs.append(
            {
                "fold": fold_num,
                "train_candidates": int(len(cand_train)),
                "purged_count": int(purged_cnt),
                "train_kept": int(len(purged_train)),
                "test_size": int(len(test_idx)),
                "test_start_signal_utc": pool.iloc[test_idx[0]]["signal_time"].isoformat(),
                "test_end_signal_utc": pool.iloc[test_idx[-1]]["signal_time"].isoformat(),
                "train_pos_rate": round(base_rate, 3),
                "test_pos_rate": round(float(y_te.mean()), 3),
                "lr_auc": round(float(roc_auc_score(y_te, p_lr)), 3) if has_both else None,
                "rf_auc": round(float(roc_auc_score(y_te, p_rf)), 3) if has_both else None,
                "dummy_logloss": round(float(log_loss(y_te, p_dummy, labels=[0, 1])), 4),
                "lr_logloss": round(float(log_loss(y_te, p_lr, labels=[0, 1])), 4),
                "rf_logloss": round(float(log_loss(y_te, p_rf, labels=[0, 1])), 4),
            }
        )

        fold_num += 1
        test_start_idx = test_end_idx

    oof_df = pool.iloc[oof_indices].copy().reset_index(drop=True)
    oof_df["p_dummy"] = oof_p_dummy
    oof_df["p_lr"] = oof_p_lr
    oof_df["p_rf"] = oof_p_rf

    y_oof = oof_df["y"].to_numpy(dtype=int)

    def _clf_metrics(probs: np.ndarray) -> dict[str, float]:
        return {
            "roc_auc": round(float(roc_auc_score(y_oof, probs)), 4),
            "log_loss": round(float(log_loss(y_oof, probs, labels=[0, 1])), 4),
            "brier_score": round(float(brier_score_loss(y_oof, probs)), 4),
            "prob_min": round(float(np.min(probs)), 4),
            "prob_mean": round(float(np.mean(probs)), 4),
            "prob_max": round(float(np.max(probs)), 4),
        }

    return {
        "oof_df": oof_df,
        "folds": fold_logs,
        "clf_metrics": {
            "dummy_base_rate": _clf_metrics(oof_df["p_dummy"].to_numpy()),
            "logistic_regression": _clf_metrics(oof_df["p_lr"].to_numpy()),
            "random_forest": _clf_metrics(oof_df["p_rf"].to_numpy()),
        },
        "last_fold_lr_coefs": last_lr_coefs,
        "oof_pos_rate": round(float(y_oof.mean()), 4),
    }


def _simulate_weighted_oof_portfolio(
    oof_df: pd.DataFrame,
    weights: np.ndarray,
    trading_days: pd.DatetimeIndex,
    initial_equity: float = DEFAULT_INITIAL_EQUITY,
) -> tuple[pd.Series, dict[str, Any]]:
    """Simulate 50/50 Breakout + Pullback portfolio on the exact OOF window using trade weights.

    Avoids ``volume_min=0.01`` floor distortion when applying fractional soft-sizing weights
    (0.25x..1.00x) on a $10k account, crediting each weighted sleeve return on its exit UTC date.
    """
    work = oof_df.copy()
    work["w"] = weights
    work["exit_date"] = pd.to_datetime(work["exit_time"], utc=True).dt.normalize()

    sleeve_ret = {
        "breakout": pd.Series(0.0, index=trading_days),
        "pullback": pd.Series(0.0, index=trading_days),
    }
    for strat in ("breakout", "pullback"):
        sub = work[(work["strategy"] == strat) & (work["w"] > 0)]
        for _, row in sub.iterrows():
            dt = row["exit_date"]
            if dt in sleeve_ret[strat].index:
                # Fractional return relative to baseline sleeve capital ($10,000).
                sleeve_ret[strat].loc[dt] += float(row["w"]) * (float(row["pnl_money"]) / initial_equity)

    comb_rets = 0.5 * sleeve_ret["breakout"] + 0.5 * sleeve_ret["pullback"]
    daily_eq = pd.Series(initial_equity * (1.0 + comb_rets).cumprod(), index=trading_days)
    dm = _daily_metrics(daily_eq)

    active = work[work["w"] > 0]
    w_arr = active["w"].to_numpy(dtype=float)
    r_arr = active["r_multiple"].to_numpy(dtype=float)
    pnl_w = active["pnl_money"].to_numpy(dtype=float) * w_arr

    wins = pnl_w[pnl_w > 0]
    losses = pnl_w[pnl_w <= 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) and abs(losses.sum()) > 0 else float("inf")
    w_exp_r = float(np.sum(w_arr * r_arr) / np.sum(w_arr)) if len(active) else 0.0
    win_rate = float((active["r_multiple"] > 0).mean() * 100.0) if len(active) else 0.0
    worst_r = float(active["r_multiple"].min()) if len(active) else 0.0

    return daily_eq, {
        **dm,
        "kept_trades": int(len(active)),
        "total_oof_trades": int(len(work)),
        "kept_pct": round(len(active) / len(work) * 100.0, 2) if len(work) else 0.0,
        "avg_weight": round(float(np.mean(weights)), 3),
        "win_rate_pct": round(win_rate, 2),
        "profit_factor_weighted": round(pf, 3) if math.isfinite(pf) else None,
        "expectancy_r_weighted": round(w_exp_r, 3),
        "worst_trade_r": round(worst_r, 3),
    }


def _replay_binary_filter_mtm(
    df_is: pd.DataFrame,
    sig_a_full: pd.DataFrame,
    sig_b_full: pd.DataFrame,
    oof_df: pd.DataFrame,
    prob_col: str,
    threshold: float,
    oof_start_ts: pd.Timestamp,
    config: BacktestConfig,
) -> dict[str, Any]:
    """Cross-check binary filter using exact mark-to-market ``run_backtest`` on OOF window."""
    keep_a = set(oof_df.loc[(oof_df["strategy"] == "breakout") & (oof_df[prob_col] >= threshold), "signal_time"])
    keep_b = set(oof_df.loc[(oof_df["strategy"] == "pullback") & (oof_df[prob_col] >= threshold), "signal_time"])

    df_oof = df_is.loc[df_is["time"] >= oof_start_ts].reset_index(drop=True)
    sa = sig_a_full.loc[df_is["time"] >= oof_start_ts].copy().reset_index(drop=True)
    sb = sig_b_full.loc[df_is["time"] >= oof_start_ts].copy().reset_index(drop=True)

    # Zero out rejected signals so run_backtest replays exact accepted trades MTM.
    sa.loc[~df_oof["time"].isin(keep_a), "signal"] = 0
    sb.loc[~df_oof["time"].isin(keep_b), "signal"] = 0

    ra = run_backtest(df_oof, sa, EXNESS_XAUUSDM_SPEC, config)
    rb = run_backtest(df_oof, sb, EXNESS_XAUUSDM_SPEC, config)
    da = _daily_equity(ra["equity_curve"], ra["times"])
    db = _daily_equity(rb["equity_curve"], rb["times"])
    aligned = pd.DataFrame({"a": da.pct_change(), "b": db.pct_change()}).dropna()
    comb = pd.Series(
        [config.initial_equity] + list(config.initial_equity * (1.0 + 0.5 * aligned["a"] + 0.5 * aligned["b"]).cumprod()),
        index=da.index,
    )
    return _daily_metrics(comb)


def run_friday_flat_ablation(
    df_is: pd.DataFrame,
    sig_a: pd.DataFrame,
    sig_b: pd.DataFrame,
) -> dict[str, Any]:
    """Compare Friday flat-before-close OFF vs ON on Baseline A, B, and Combined 50/50."""
    results: dict[str, Any] = {}
    curves: dict[str, pd.Series] = {}

    for label, enabled in (("off", False), ("on", True)):
        cfg = BacktestConfig(
            initial_equity=DEFAULT_INITIAL_EQUITY,
            extra_cost_points=DEFAULT_EXTRA_COST_POINTS,
            risk=RiskConfig(0.005, 0.020, 300),
            friday_flat_enabled=enabled,
        )
        ra = run_backtest(df_is, sig_a, EXNESS_XAUUSDM_SPEC, cfg)
        rb = run_backtest(df_is, sig_b, EXNESS_XAUUSDM_SPEC, cfg)

        da = _daily_equity(ra["equity_curve"], ra["times"])
        db = _daily_equity(rb["equity_curve"], rb["times"])
        aligned = pd.DataFrame({"a": da.pct_change(), "b": db.pct_change()}).dropna()
        dcomb = pd.Series(
            [DEFAULT_INITIAL_EQUITY]
            + list(DEFAULT_INITIAL_EQUITY * (1.0 + 0.5 * aligned["a"] + 0.5 * aligned["b"]).cumprod()),
            index=da.index,
        )
        curves[f"a_{label}"] = da
        curves[f"b_{label}"] = db
        curves[f"comb_{label}"] = dcomb

        def _pack(res: dict[str, Any], daily_eq: pd.Series) -> dict[str, Any]:
            trades = res["trades"]
            r_vals = [t.r_multiple for t in trades]
            ex = res["metrics"]["exit_reasons"]
            return {
                "metrics": res["metrics"],
                "daily_metrics": _daily_metrics(daily_eq),
                "worst_trade_r": round(min(r_vals), 3) if r_vals else 0.0,
                "best_trade_r": round(max(r_vals), 3) if r_vals else 0.0,
                "sl_gap_count": int(ex.get("SL_GAP", 0)),
                "tp_gap_count": int(ex.get("TP_GAP", 0)),
                "friday_flat_exits": int(ex.get("FRIDAY_FLAT", 0)),
            }

        results[label] = {
            "baseline_a": _pack(ra, da),
            "baseline_b": _pack(rb, db),
            "combined_50_50": {
                "daily_metrics": _daily_metrics(dcomb),
                "worst_trade_r": round(
                    min(
                        min((t.r_multiple for t in ra["trades"]), default=0.0),
                        min((t.r_multiple for t in rb["trades"]), default=0.0),
                    ),
                    3,
                ),
                "sl_gap_total": int(
                    ra["metrics"]["exit_reasons"].get("SL_GAP", 0)
                    + rb["metrics"]["exit_reasons"].get("SL_GAP", 0)
                ),
                "tp_gap_total": int(
                    ra["metrics"]["exit_reasons"].get("TP_GAP", 0)
                    + rb["metrics"]["exit_reasons"].get("TP_GAP", 0)
                ),
                "friday_flat_exits_total": int(
                    ra["metrics"]["exit_reasons"].get("FRIDAY_FLAT", 0)
                    + rb["metrics"]["exit_reasons"].get("FRIDAY_FLAT", 0)
                ),
            },
            "_raw_a": ra,
            "_raw_b": rb,
        }

    # Pre-registered KEEP/DROP rule on Combined 50/50.
    off_c = results["off"]["combined_50_50"]
    on_c = results["on"]["combined_50_50"]
    sharpe_delta = on_c["daily_metrics"]["sharpe_daily_252"] - off_c["daily_metrics"]["sharpe_daily_252"]
    worst_improved = on_c["worst_trade_r"] > off_c["worst_trade_r"]
    dd_improved = on_c["daily_metrics"]["max_drawdown_daily_pct"] <= off_c["daily_metrics"]["max_drawdown_daily_pct"]
    verdict = "KEEP" if ((worst_improved or dd_improved) and sharpe_delta >= -0.10) else "DROP"

    return {
        "results": results,
        "curves": curves,
        "verdict": verdict,
        "sharpe_delta_combined": round(sharpe_delta, 3),
    }


def _plot_ablation(ablation: dict[str, Any], out_path: Path) -> None:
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

    c = ablation["curves"]
    off_c = ablation["results"]["off"]["combined_50_50"]["daily_metrics"]
    on_c = ablation["results"]["on"]["combined_50_50"]["daily_metrics"]
    off_a = ablation["results"]["off"]["baseline_a"]
    on_a = ablation["results"]["on"]["baseline_a"]
    off_b = ablation["results"]["off"]["baseline_b"]
    on_b = ablation["results"]["on"]["baseline_b"]

    fig, axes = plt.subplots(1, 2, figsize=(12.8, 5.2), gridspec_kw={"width_ratios": [1.55, 1.0]})

    ax = axes[0]
    ax.plot(c["comb_off"].index, c["comb_off"], color="#6b7280", linestyle="--", linewidth=1.6, label=f"Combined OFF ({off_c['total_return_pct']:+.2f}%, ShpD {off_c['sharpe_daily_252']:.2f})")
    ax.plot(c["comb_on"].index, c["comb_on"], color="#7c3aed", linewidth=2.0, label=f"Combined ON ({on_c['total_return_pct']:+.2f}%, ShpD {on_c['sharpe_daily_252']:.2f})")
    ax.plot(c["a_off"].index, c["a_off"], color="#93c5fd", linestyle=":", linewidth=1.2, label=f"A OFF ({off_a['daily_metrics']['total_return_pct']:+.2f}%)")
    ax.plot(c["a_on"].index, c["a_on"], color="#1d4ed8", linewidth=1.35, label=f"A ON ({on_a['daily_metrics']['total_return_pct']:+.2f}%)")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=25)
    ax.set_ylabel("Equity Harian (USD)")
    ax.set_title("A. Kurva Ekuitas: Friday Flat OFF vs ON", fontsize=10.8, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.1)

    ax = axes[1]
    labels = ["A: Breakout", "B: Pullback", "Combined"]
    x = np.arange(len(labels))
    off_wr = [abs(off_a["worst_trade_r"]), abs(off_b["worst_trade_r"]), abs(ablation["results"]["off"]["combined_50_50"]["worst_trade_r"])]
    on_wr = [abs(on_a["worst_trade_r"]), abs(on_b["worst_trade_r"]), abs(ablation["results"]["on"]["combined_50_50"]["worst_trade_r"])]
    ax.bar(x - 0.19, off_wr, width=0.36, color="#ef4444", alpha=0.80, label="OFF (Worst |R|)")
    ax.bar(x + 0.19, on_wr, width=0.36, color="#10b981", alpha=0.85, label="ON (Worst |R|)")
    for xi, v1, v2 in zip(x, off_wr, on_wr):
        ax.text(xi - 0.19, v1 + 0.05, f"-{v1:.2f}R", ha="center", va="bottom", fontsize=7.8)
        ax.text(xi + 0.19, v2 + 0.05, f"-{v2:.2f}R", ha="center", va="bottom", fontsize=7.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, max(max(off_wr), max(on_wr)) * 1.25)
    ax.set_ylabel("Kerugian Terburuk Single-Trade (|R|)")
    ax.set_title(f"B. Ekor Risiko Terburuk (Verdict: {ablation['verdict']})", fontsize=10.8, fontweight="bold")
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.2)

    fig.suptitle("Ablation Risiko Akhir Pekan (Friday Flat: Blokir >=15:00, Tutup 20:00 UTC) — IS Only", fontsize=12.0, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def _plot_meta_labeling(
    oof_df: pd.DataFrame,
    curves: dict[str, pd.Series],
    port_metrics: dict[str, dict[str, Any]],
    clf_metrics: dict[str, dict[str, float]],
    verdict_lr: str,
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

    fig, axes = plt.subplots(2, 2, figsize=(12.6, 8.4))

    # Panel A: OOF Equity curves (exact same date window!)
    ax = axes[0, 0]
    for key, label_prefix, color, ls, lw in (
        ("unfiltered", "No-Filter 50/50", "#111827", "--", 1.7),
        ("lr_binary", "LogReg p>=0.40", "#1d4ed8", "-", 1.9),
        ("lr_soft", "LogReg Soft", "#0d9488", "-", 1.8),
        ("rf_binary", "RF p>=0.40", "#f59e0b", ":", 1.6),
    ):
        pm = port_metrics[key]
        ax.plot(
            curves[key].index,
            curves[key],
            color=color,
            linestyle=ls,
            linewidth=lw,
            label=f"{label_prefix} ({pm['total_return_pct']:+.2f}%, ShpD {pm['sharpe_daily_252']:.2f})",
        )
    ax.axhline(DEFAULT_INITIAL_EQUITY, color="#9ca3af", linewidth=0.7, linestyle=":")
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=20)
    ax.set_ylabel("Equity OOF (USD)")
    ax.set_title("A. Ekuitas Walk-Forward OOF (IS Only, Window Identik)", fontsize=10.4, fontweight="bold")
    ax.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.9, fontsize=7.8)

    # Panel B: Drawdown %
    ax = axes[0, 1]
    for key, label_prefix, color, ls, lw in (
        ("unfiltered", "No-Filter", "#111827", "--", 1.4),
        ("lr_binary", "LogReg p>=0.40", "#1d4ed8", "-", 1.5),
        ("lr_soft", "LogReg Soft", "#0d9488", "-", 1.4),
        ("rf_binary", "RF p>=0.40", "#f59e0b", ":", 1.3),
    ):
        pm = port_metrics[key]
        ax.plot(
            curves[key].index,
            _dd(curves[key]),
            color=color,
            linestyle=ls,
            linewidth=lw,
            label=f"{label_prefix} (Max -{pm['max_drawdown_daily_pct']:.2f}%)",
        )
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=20)
    ax.set_ylabel("Drawdown (%)")
    ax.set_title("B. Drawdown Walk-Forward OOF", fontsize=10.4, fontweight="bold")
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.9, fontsize=7.8)

    # Panel C: ROC curves
    ax = axes[1, 0]
    y_true = oof_df["y"].to_numpy(dtype=int)
    fpr_lr, tpr_lr, _ = roc_curve(y_true, oof_df["p_lr"].to_numpy())
    fpr_rf, tpr_rf, _ = roc_curve(y_true, oof_df["p_rf"].to_numpy())
    ax.plot(fpr_lr, tpr_lr, color="#1d4ed8", linewidth=1.9, label=f"LogReg (AUC={clf_metrics['logistic_regression']['roc_auc']:.3f})")
    ax.plot(fpr_rf, tpr_rf, color="#f59e0b", linewidth=1.7, label=f"RandomForest (AUC={clf_metrics['random_forest']['roc_auc']:.3f})")
    ax.plot([0, 1], [0, 1], color="#6b7280", linestyle="--", linewidth=1.1, label="Dummy / Random (AUC=0.500)")
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("C. Kurva ROC Out-of-Fold (Purged WF CV)", fontsize=10.4, fontweight="bold")
    ax.legend(loc="lower right", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.0)

    # Panel D: Probability histogram by actual outcome (LogReg OOF)
    ax = axes[1, 1]
    p_win = oof_df.loc[oof_df["y"] == 1, "p_lr"].to_numpy()
    p_loss = oof_df.loc[oof_df["y"] == 0, "p_lr"].to_numpy()
    bins = np.linspace(0.0, 1.0, 17)
    ax.hist(p_loss, bins=bins, alpha=0.55, color="#dc2626", label=f"Loss (y=0, n={len(p_loss)})")
    ax.hist(p_win, bins=bins, alpha=0.55, color="#10b981", label=f"Win (y=1, n={len(p_win)})")
    ax.axvline(BINARY_THRESHOLD, color="#111827", linestyle="--", linewidth=1.4, label=f"Threshold p={BINARY_THRESHOLD:.2f}")
    ax.set_xlabel("Prediksi Probabilitas p_oof (LogReg)")
    ax.set_ylabel("Jumlah Trade")
    ax.set_title(f"D. Distribusi Probabilitas LogReg (Verdict: {verdict_lr})", fontsize=10.4, fontweight="bold")
    ax.legend(loc="upper right", frameon=True, facecolor="white", framealpha=0.9, fontsize=8.0)

    fig.suptitle(
        "Fase 2C — AI Meta-Labeling (Expanding Purged & Embargoed WF CV, IS Only)",
        fontsize=12.6,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.965])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def _clean_ablation_for_json(ablation: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"verdict": ablation["verdict"], "sharpe_delta_combined": ablation["sharpe_delta_combined"]}
    for mode in ("off", "on"):
        out[mode] = {
            "baseline_a": ablation["results"][mode]["baseline_a"],
            "baseline_b": ablation["results"][mode]["baseline_b"],
            "combined_50_50": ablation["results"][mode]["combined_50_50"],
        }
    return out


def run_phase2c_is() -> dict[str, Any]:
    """Execute Weekend Gap Ablation and Fase 2C AI Meta-Labeling strictly inside IS."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_is = load_h1_in_sample(H1_PATH, IS_END_UTC)

    sig_a = generate_baseline_signals(df_is, BaselineParams())
    sig_b = generate_pullback_signals(df_is, PullbackParams())

    # 1. Weekend Gap Ablation (Friday flat OFF vs ON).
    ablation = run_friday_flat_ablation(df_is, sig_a, sig_b)
    ablation_chart = RESULTS_DIR / "friday_flat_ablation_is.png"
    _plot_ablation(ablation, ablation_chart)

    # 2. AI Meta-Labeling on default baseline pool (friday_flat=False to isolate AI effect cleanly).
    res_a_base = ablation["results"]["off"]["_raw_a"]
    res_b_base = ablation["results"]["off"]["_raw_b"]
    pool = build_pooled_trade_dataset(df_is, res_a_base, res_b_base, EXNESS_XAUUSDM_SPEC)

    wf = run_purged_walk_forward(
        pool,
        initial_train_trades=INITIAL_TRAIN_TRADES,
        test_block_trades=TEST_BLOCK_TRADES,
        embargo_hours=EMBARGO_HOURS,
    )
    oof_df = wf["oof_df"]

    oof_start_ts = oof_df["signal_time"].min().normalize()
    all_days = pd.DatetimeIndex(sorted(df_is["time"].dt.normalize().unique()))
    oof_days = all_days[all_days >= oof_start_ts]

    w_unfiltered = np.ones(len(oof_df), dtype=float)
    w_lr_bin = (oof_df["p_lr"].to_numpy() >= BINARY_THRESHOLD).astype(float)
    w_lr_soft = soft_size_weight(oof_df["p_lr"].to_numpy())
    w_rf_bin = (oof_df["p_rf"].to_numpy() >= BINARY_THRESHOLD).astype(float)
    w_rf_soft = soft_size_weight(oof_df["p_rf"].to_numpy())

    curves: dict[str, pd.Series] = {}
    port_metrics: dict[str, dict[str, Any]] = {}
    for key, weights in (
        ("unfiltered", w_unfiltered),
        ("lr_binary", w_lr_bin),
        ("lr_soft", w_lr_soft),
        ("rf_binary", w_rf_bin),
        ("rf_soft", w_rf_soft),
    ):
        curves[key], port_metrics[key] = _simulate_weighted_oof_portfolio(
            oof_df,
            weights,
            oof_days,
            DEFAULT_INITIAL_EQUITY,
        )

    # Mark-to-market cross-check on exact same OOF window for binary filter.
    base_cfg = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=DEFAULT_EXTRA_COST_POINTS,
        risk=RiskConfig(0.005, 0.020, 300),
    )
    mtm_unfiltered = _replay_binary_filter_mtm(df_is, sig_a, sig_b, oof_df, "p_dummy", 0.0, oof_start_ts, base_cfg)
    mtm_lr_binary = _replay_binary_filter_mtm(df_is, sig_a, sig_b, oof_df, "p_lr", BINARY_THRESHOLD, oof_start_ts, base_cfg)
    mtm_rf_binary = _replay_binary_filter_mtm(df_is, sig_a, sig_b, oof_df, "p_rf", BINARY_THRESHOLD, oof_start_ts, base_cfg)

    # Honest KEEP vs DROP verdict per pre-registered rules.
    def _verdict(model_key: str, bin_key: str, soft_key: str) -> tuple[str, dict[str, bool]]:
        cm = wf["clf_metrics"][model_key]
        dm = wf["clf_metrics"]["dummy_base_rate"]
        unf = port_metrics["unfiltered"]
        pm_bin = port_metrics[bin_key]
        pm_soft = port_metrics[soft_key]
        checks = {
            "auc_gt_052": cm["roc_auc"] > 0.52,
            "logloss_beats_dummy": cm["log_loss"] < dm["log_loss"],
            "brier_beats_dummy": cm["brier_score"] < dm["brier_score"],
            "portfolio_sharpe_improves": (
                pm_bin["sharpe_daily_252"] > unf["sharpe_daily_252"]
                or pm_soft["sharpe_daily_252"] > unf["sharpe_daily_252"]
            ),
            "portfolio_exp_or_dd_improves": (
                pm_bin["expectancy_r_weighted"] > unf["expectancy_r_weighted"]
                or pm_soft["expectancy_r_weighted"] > unf["expectancy_r_weighted"]
                or pm_bin["max_drawdown_daily_pct"] < unf["max_drawdown_daily_pct"]
                or pm_soft["max_drawdown_daily_pct"] < unf["max_drawdown_daily_pct"]
            ),
        }
        return ("KEEP" if all(checks.values()) else "DROP"), checks

    verdict_lr, checks_lr = _verdict("logistic_regression", "lr_binary", "lr_soft")
    verdict_rf, checks_rf = _verdict("random_forest", "rf_binary", "rf_soft")

    meta_chart = RESULTS_DIR / "meta_labeling_wf_is.png"
    _plot_meta_labeling(oof_df, curves, port_metrics, wf["clf_metrics"], verdict_lr, meta_chart)

    summary = {
        "segment": "IN_SAMPLE_ONLY",
        "is_lock_end_utc": IS_END_UTC.isoformat(),
        "bars": int(len(df_is)),
        "pool_total_trades": int(len(pool)),
        "pool_breakout_trades": int((pool["strategy"] == "breakout").sum()),
        "pool_pullback_trades": int((pool["strategy"] == "pullback").sum()),
        "pool_pos_rate": round(float(pool["y"].mean()), 4),
        "friday_flat_ablation": _clean_ablation_for_json(ablation),
        "meta_labeling": {
            "features": list(FEATURE_COLUMNS),
            "initial_train_trades": INITIAL_TRAIN_TRADES,
            "test_block_trades": TEST_BLOCK_TRADES,
            "embargo_hours": EMBARGO_HOURS,
            "binary_threshold": BINARY_THRESHOLD,
            "soft_sizing_rule": f"linear p in [{SOFT_P_LOW}, {SOFT_P_HIGH}] -> weight [{SOFT_W_MIN}, {SOFT_W_MAX}]",
            "oof_window_start_utc": oof_start_ts.isoformat(),
            "oof_window_end_utc": oof_days[-1].isoformat(),
            "oof_trades": int(len(oof_df)),
            "oof_pos_rate": wf["oof_pos_rate"],
            "folds": wf["folds"],
            "clf_metrics": wf["clf_metrics"],
            "last_fold_lr_coefs": wf["last_fold_lr_coefs"],
            "oof_portfolio_weighted": port_metrics,
            "oof_portfolio_mtm_crosscheck": {
                "unfiltered_50_50": mtm_unfiltered,
                "lr_binary_p040": mtm_lr_binary,
                "rf_binary_p040": mtm_rf_binary,
            },
            "verdicts": {
                "logistic_regression": {"decision": verdict_lr, "checks": checks_lr},
                "random_forest": {"decision": verdict_rf, "checks": checks_rf},
            },
        },
        "charts": [
            str(ablation_chart.relative_to(PROJECT_ROOT)),
            str(meta_chart.relative_to(PROJECT_ROOT)),
        ],
    }

    out_json = RESULTS_DIR / "meta_labeling_and_weekend_is_summary.json"
    out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    s = run_phase2c_is()
    ab = s["friday_flat_ablation"]
    print("=== FRIDAY FLAT-BEFORE-CLOSE ABLATION (IS ONLY) ===")
    for mode in ("off", "on"):
        a = ab[mode]["baseline_a"]
        b = ab[mode]["baseline_b"]
        c = ab[mode]["combined_50_50"]
        print(
            f"[{mode.upper()}] A: Ret={a['daily_metrics']['total_return_pct']:+.2f}% ShpD={a['daily_metrics']['sharpe_daily_252']:.3f} "
            f"DD={a['daily_metrics']['max_drawdown_daily_pct']:.2f}% worstR={a['worst_trade_r']:+.3f} SLg={a['sl_gap_count']} TPg={a['tp_gap_count']} FF={a['friday_flat_exits']}"
        )
        print(
            f"[{mode.upper()}] B: Ret={b['daily_metrics']['total_return_pct']:+.2f}% ShpD={b['daily_metrics']['sharpe_daily_252']:.3f} "
            f"DD={b['daily_metrics']['max_drawdown_daily_pct']:.2f}% worstR={b['worst_trade_r']:+.3f} SLg={b['sl_gap_count']} TPg={b['tp_gap_count']} FF={b['friday_flat_exits']}"
        )
        print(
            f"[{mode.upper()}] Comb50/50: Ret={c['daily_metrics']['total_return_pct']:+.2f}% ShpD={c['daily_metrics']['sharpe_daily_252']:.3f} "
            f"DD={c['daily_metrics']['max_drawdown_daily_pct']:.2f}% worstR={c['worst_trade_r']:+.3f} SLg={c['sl_gap_total']} TPg={c['tp_gap_total']} FF={c['friday_flat_exits_total']}"
        )
    print(f"Friday Flat Verdict: {ab['verdict']} (delta Sharpe Combined={ab['sharpe_delta_combined']:+.3f})")

    ml = s["meta_labeling"]
    print("\n=== FASE 2C: AI META-LABELING (PURGED WF CV, IS ONLY) ===")
    print(f"Pool: {s['pool_total_trades']} (A={s['pool_breakout_trades']}, B={s['pool_pullback_trades']}) | OOF: {ml['oof_trades']} trades | pos_rate={ml['oof_pos_rate']:.3f}")
    for f in ml["folds"]:
        print(f"  Fold {f['fold']}: cand={f['train_candidates']} purged={f['purged_count']} kept={f['train_kept']} test={f['test_size']} | LR_AUC={f['lr_auc']} RF_AUC={f['rf_auc']} | LL(dum/lr/rf)={f['dummy_logloss']}/{f['lr_logloss']}/{f['rf_logloss']}")
    print("Clf OOF Metrics:", ml["clf_metrics"])
    print("Last-fold LR Coefs:", ml["last_fold_lr_coefs"])
    for key, pm in ml["oof_portfolio_weighted"].items():
        print(
            f"  [OOF {key}] Ret={pm['total_return_pct']:+.2f}% ShpD={pm['sharpe_daily_252']:.3f} "
            f"DD={pm['max_drawdown_daily_pct']:.2f}% kept={pm['kept_trades']}/{pm['total_oof_trades']} ({pm['kept_pct']}%) "
            f"avgW={pm['avg_weight']} PF={pm['profit_factor_weighted']} ExpR={pm['expectancy_r_weighted']:+.3f}"
        )
    print("MTM Cross-check:", ml["oof_portfolio_mtm_crosscheck"])
    print("Verdicts:", ml["verdicts"])
    print("Charts:", s["charts"])


if __name__ == "__main__":
    main()
