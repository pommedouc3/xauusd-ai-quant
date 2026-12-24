"""Causal regime features and Purged Walk-Forward AI soft-sizing for Fase 3C (v2.0).

Strictly causal closed-bar indicators (no ``bfill``, no centered windows, no full-sample fit).
Reuses ``purge_train_indices()`` from ``src/meta_labeling.py`` with ``embargo_hours=120``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

try:
    from .meta_labeling import purge_train_indices
    from .risk_manager import EXNESS_XAUUSDM_SPEC, SymbolSpec
    from .strategy_baseline import compute_wilder_atr
except ImportError:
    from meta_labeling import purge_train_indices
    from risk_manager import EXNESS_XAUUSDM_SPEC, SymbolSpec
    from strategy_baseline import compute_wilder_atr

FEATURE_COLUMNS_V2: tuple[str, ...] = (
    "is_d1",
    "direction_is_long",
    "adx_14",
    "kaufman_er_20",
    "vol_ratio",
    "dist_ema200_atr",
    "spread_atr_ratio",
    "bar_range_atr",
)

RULE_ADX_THRESHOLD = 20.0
RULE_ER_THRESHOLD = 0.25
RULE_CHOPPY_WEIGHT = 0.50

AI_P_LOW = 0.25
AI_P_HIGH = 0.50
AI_W_MIN = 0.50
AI_W_MAX = 1.00

DEFAULT_INITIAL_TRAIN_TRADES = 120
DEFAULT_TEST_BLOCK_TRADES = 50
DEFAULT_EMBARGO_HOURS = 120


def compute_wilder_adx(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute strictly causal Wilder ADX(period) on closed OHLC bars."""
    if period <= 0:
        raise ValueError(f"period ADX harus > 0, diterima: {period}")

    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0),
        index=df.index,
        dtype=float,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0),
        index=df.index,
        dtype=float,
    )
    plus_dm = plus_dm.where(up_move.notna(), np.nan)
    minus_dm = minus_dm.where(down_move.notna(), np.nan)

    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)

    alpha = 1.0 / float(period)
    tr_rma = tr.ewm(alpha=alpha, adjust=False, min_periods=period).mean()
    plus_rma = plus_dm.ewm(alpha=alpha, adjust=False, min_periods=period).mean()
    minus_rma = minus_dm.ewm(alpha=alpha, adjust=False, min_periods=period).mean()

    safe_tr = tr_rma.where(tr_rma > 0.0, np.nan)
    plus_di = 100.0 * (plus_rma / safe_tr)
    minus_di = 100.0 * (minus_rma / safe_tr)

    di_sum = plus_di + minus_di
    dx = 100.0 * (plus_di - minus_di).abs() / di_sum.where(di_sum > 0.0, np.nan)
    adx = dx.ewm(alpha=alpha, adjust=False, min_periods=period).mean()
    return adx


def compute_kaufman_er(close: pd.Series, window: int = 20) -> pd.Series:
    """Compute strictly causal Kaufman Efficiency Ratio in ``[0, 1]``."""
    if window <= 0:
        raise ValueError(f"window ER harus > 0, diterima: {window}")

    c = close.astype(float)
    direction = (c - c.shift(window)).abs()
    volatility = c.diff().abs().rolling(window=window, min_periods=window).sum()

    er = direction / volatility.where(volatility > 0.0, np.nan)
    # Zero movement over a warm window implies zero efficiency (0.0), not missing data.
    zero_vol_warm = (volatility == 0.0) & direction.notna()
    er = er.where(~zero_vol_warm, 0.0)
    return er.clip(lower=0.0, upper=1.0)


def build_regime_features(
    df: pd.DataFrame,
    spec: SymbolSpec = EXNESS_XAUUSDM_SPEC,
) -> pd.DataFrame:
    """Compute strictly causal closed-bar regime state features aligned to bar ``t``."""
    required = {"time", "high", "low", "close", "spread"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang untuk fitur rezim v2.0: {sorted(missing)}")

    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)
    spread_price = df["spread"].astype(float) * spec.point

    adx14 = compute_wilder_adx(df, period=14)
    er20 = compute_kaufman_er(close, window=20)
    atr14 = compute_wilder_atr(df, period=14)
    atr100 = compute_wilder_atr(df, period=100)
    ema200 = close.ewm(span=200, adjust=False, min_periods=200).mean()

    safe_atr14 = atr14.where(atr14 > 0.0, np.nan)
    safe_atr100 = atr100.where(atr100 > 0.0, np.nan)

    feats = pd.DataFrame(index=df.index)
    feats["time"] = pd.to_datetime(df["time"], utc=True)
    feats["adx_14"] = adx14
    feats["kaufman_er_20"] = er20
    feats["vol_ratio"] = atr14 / safe_atr100
    feats["raw_dist_ema200_atr"] = (close - ema200) / safe_atr14
    feats["spread_atr_ratio"] = spread_price / safe_atr14
    feats["bar_range_atr"] = (high - low) / safe_atr14
    return feats


def _entry_equity_lookup(res: dict[str, Any], initial_equity: float) -> dict[pd.Timestamp, float]:
    times = pd.to_datetime(res["times"], utc=True)
    eq = res["equity_curve"].to_numpy(dtype=float)
    lookup: dict[pd.Timestamp, float] = {}
    for pos, ts in enumerate(times):
        lookup[ts] = float(initial_equity) if pos == 0 else float(eq[pos - 1])
    return lookup


def build_pooled_v2_dataset(
    df_h4: pd.DataFrame,
    df_d1: pd.DataFrame,
    res_h4: dict[str, Any],
    res_d1: dict[str, Any],
    spec: SymbolSpec = EXNESS_XAUUSDM_SPEC,
    initial_equity: float = 50_000.0,
) -> pd.DataFrame:
    """Build pooled ``V2-A (H4) + V2-B (D1)`` trade table with 8 causal features and label ``y``."""
    feats_h4 = build_regime_features(df_h4, spec).set_index("time")
    feats_d1 = build_regime_features(df_d1, spec).set_index("time")

    eq_lookup_h4 = _entry_equity_lookup(res_h4, initial_equity)
    eq_lookup_d1 = _entry_equity_lookup(res_d1, initial_equity)

    rows: list[dict[str, Any]] = []
    for sleeve, is_d1, res, feat_tbl, eq_lookup in (
        ("h4", 0.0, res_h4, feats_h4, eq_lookup_h4),
        ("d1", 1.0, res_d1, feats_d1, eq_lookup_d1),
    ):
        for t in res["trades"]:
            f = feat_tbl.loc[t.signal_time]
            direction = float(t.direction)
            eq_entry = eq_lookup.get(t.entry_time, float(initial_equity))
            ret_on_entry = float(t.pnl_money) / eq_entry if eq_entry > 0 else 0.0
            rows.append(
                {
                    "sleeve": sleeve,
                    "signal_time": pd.Timestamp(t.signal_time),
                    "entry_time": pd.Timestamp(t.entry_time),
                    "exit_time": pd.Timestamp(t.exit_time),
                    "direction": int(t.direction),
                    "lots": float(t.lots),
                    "eq_at_entry": float(eq_entry),
                    "initial_risk_money": float(t.initial_risk_money),
                    "pnl_money": float(t.pnl_money),
                    "ret_on_entry": float(ret_on_entry),
                    "total_cost_money": float(t.total_cost_money),
                    "r_multiple": float(t.r_multiple),
                    "exit_reason": str(t.exit_reason),
                    "y": 1 if t.r_multiple > 0 else 0,
                    "is_d1": is_d1,
                    "direction_is_long": 1.0 if t.direction == 1 else 0.0,
                    "adx_14": float(f["adx_14"]),
                    "kaufman_er_20": float(f["kaufman_er_20"]),
                    "vol_ratio": float(f["vol_ratio"]),
                    "dist_ema200_atr": direction * float(f["raw_dist_ema200_atr"]),
                    "spread_atr_ratio": float(f["spread_atr_ratio"]),
                    "bar_range_atr": float(f["bar_range_atr"]),
                }
            )

    pool = pd.DataFrame(rows)
    pool = pool.sort_values(["signal_time", "sleeve", "entry_time"]).reset_index(drop=True)
    return pool


def rule_based_regime_weight(pool: pd.DataFrame) -> np.ndarray:
    """Apply fixed textbook choppy-market soft-sizing: ``0.5x`` if ADX<20 or ER<0.25 else ``1.0x``."""
    adx = pool["adx_14"].to_numpy(dtype=float)
    er = pool["kaufman_er_20"].to_numpy(dtype=float)
    # Only flag choppy when feature is finite and below threshold; otherwise stay neutral 1.0x.
    choppy = (np.isfinite(adx) & (adx < RULE_ADX_THRESHOLD)) | (np.isfinite(er) & (er < RULE_ER_THRESHOLD))
    return np.where(choppy, RULE_CHOPPY_WEIGHT, 1.0).astype(float)


def ai_soft_weight(probs: np.ndarray) -> np.ndarray:
    """Linearly map predicted win probability ``[0.25, 0.50]`` to clipped ``[0.50, 1.00]``."""
    p = np.asarray(probs, dtype=float)
    scaled = AI_W_MIN + (AI_W_MAX - AI_W_MIN) * (p - AI_P_LOW) / (AI_P_HIGH - AI_P_LOW)
    return np.clip(scaled, AI_W_MIN, AI_W_MAX)


def _make_logreg_v2() -> Pipeline:
    # sklearn 1.10+ uses `alpha` (= 1 / C) for L2 strength; alpha=2.0 equals C=0.5 with zero warnings.
    return Pipeline(
        [
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(alpha=2.0, max_iter=1000, random_state=42)),
        ]
    )


def run_purged_wf_v2(
    pool: pd.DataFrame,
    initial_train_trades: int = DEFAULT_INITIAL_TRAIN_TRADES,
    test_block_trades: int = DEFAULT_TEST_BLOCK_TRADES,
    embargo_hours: int = DEFAULT_EMBARGO_HOURS,
) -> dict[str, Any]:
    """Run expanding purged & embargoed walk-forward CV across pooled H4 + D1 trades."""
    n = len(pool)
    if n <= initial_train_trades:
        raise ValueError(f"Jumlah trade ({n}) tidak cukup untuk initial_train_trades={initial_train_trades}.")

    x_all = pool[list(FEATURE_COLUMNS_V2)].to_numpy(dtype=float)
    y_all = pool["y"].to_numpy(dtype=int)

    oof_indices: list[int] = []
    oof_p_dummy: list[float] = []
    oof_p_lr: list[float] = []
    fold_logs: list[dict[str, Any]] = []
    last_lr_coefs: dict[str, float] = {}
    last_lr_intercept = 0.0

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
        if len(purged_train) < 30 or len(np.unique(y_all[purged_train])) < 2:
            test_start_idx = test_end_idx
            continue

        x_tr, y_tr = x_all[purged_train], y_all[purged_train]
        x_te, y_te = x_all[test_idx], y_all[test_idx]

        base_rate = float(y_tr.mean())
        p_dummy = np.full(len(test_idx), base_rate, dtype=float)

        pipe = _make_logreg_v2()
        pipe.fit(x_tr, y_tr)
        p_lr = pipe.predict_proba(x_te)[:, 1]

        clf = pipe.named_steps["clf"]
        last_lr_coefs = {
            col: round(float(val), 4)
            for col, val in zip(FEATURE_COLUMNS_V2, clf.coef_[0])
        }
        last_lr_intercept = round(float(clf.intercept_[0]), 4)

        has_both_classes = len(np.unique(y_te)) > 1
        fold_auc = round(float(roc_auc_score(y_te, p_lr)), 4) if has_both_classes else None
        fold_ll_lr = round(float(log_loss(y_te, np.clip(p_lr, 1e-6, 1.0 - 1e-6), labels=[0, 1])), 4)
        fold_ll_dm = round(float(log_loss(y_te, np.clip(p_dummy, 1e-6, 1.0 - 1e-6), labels=[0, 1])), 4)
        fold_br_lr = round(float(brier_score_loss(y_te, p_lr)), 4)
        fold_br_dm = round(float(brier_score_loss(y_te, p_dummy)), 4)

        # Audit exactly how many train/test rows contained non-finite warmup features.
        imputed_tr = int((~np.isfinite(x_tr)).any(axis=1).sum())
        imputed_te = int((~np.isfinite(x_te)).any(axis=1).sum())
        purged_h4 = int((pool.iloc[list(set(cand_train) - set(purged_train))]["sleeve"] == "h4").sum())
        purged_d1 = int((pool.iloc[list(set(cand_train) - set(purged_train))]["sleeve"] == "d1").sum())

        fold_logs.append(
            {
                "fold": fold_num,
                "train_candidates": int(len(cand_train)),
                "purged_count": int(purged_cnt),
                "purged_h4": purged_h4,
                "purged_d1": purged_d1,
                "train_used": int(len(purged_train)),
                "train_imputed_rows": imputed_tr,
                "test_count": int(len(test_idx)),
                "test_imputed_rows": imputed_te,
                "test_start_signal": pool.iloc[test_idx[0]]["signal_time"].isoformat(),
                "test_end_signal": pool.iloc[test_idx[-1]]["signal_time"].isoformat(),
                "train_base_rate": round(base_rate, 4),
                "test_win_rate": round(float(y_te.mean()), 4),
                "roc_auc": fold_auc,
                "log_loss_lr": fold_ll_lr,
                "log_loss_dummy": fold_ll_dm,
                "brier_lr": fold_br_lr,
                "brier_dummy": fold_br_dm,
            }
        )

        oof_indices.extend(int(i) for i in test_idx)
        oof_p_dummy.extend(float(p) for p in p_dummy)
        oof_p_lr.extend(float(p) for p in p_lr)

        fold_num += 1
        test_start_idx = test_end_idx

    if not oof_indices:
        raise ValueError("Tidak ada fold valid yang dihasilkan oleh Purged Walk-Forward CV.")

    oof_idx_arr = np.array(oof_indices, dtype=int)
    y_oof = y_all[oof_idx_arr]
    p_dm_arr = np.array(oof_p_dummy, dtype=float)
    p_lr_arr = np.array(oof_p_lr, dtype=float)

    clf_metrics = {
        "oof_trades": int(len(oof_idx_arr)),
        "oof_win_rate": round(float(y_oof.mean()), 4),
        "dummy": {
            "roc_auc": round(float(roc_auc_score(y_oof, p_dm_arr)), 4),
            "log_loss": round(float(log_loss(y_oof, np.clip(p_dm_arr, 1e-6, 1.0 - 1e-6), labels=[0, 1])), 4),
            "brier": round(float(brier_score_loss(y_oof, p_dm_arr)), 4),
        },
        "logreg": {
            "roc_auc": round(float(roc_auc_score(y_oof, p_lr_arr)), 4),
            "log_loss": round(float(log_loss(y_oof, np.clip(p_lr_arr, 1e-6, 1.0 - 1e-6), labels=[0, 1])), 4),
            "brier": round(float(brier_score_loss(y_oof, p_lr_arr)), 4),
            "pred_min": round(float(p_lr_arr.min()), 4),
            "pred_median": round(float(np.median(p_lr_arr)), 4),
            "pred_max": round(float(p_lr_arr.max()), 4),
        },
    }

    return {
        "feature_columns": list(FEATURE_COLUMNS_V2),
        "initial_train_trades": initial_train_trades,
        "test_block_trades": test_block_trades,
        "embargo_hours": embargo_hours,
        "folds": fold_logs,
        "oof_indices": oof_idx_arr,
        "oof_y": y_oof,
        "oof_p_dummy": p_dm_arr,
        "oof_p_lr": p_lr_arr,
        "oof_weights_ai": ai_soft_weight(p_lr_arr),
        "classification_metrics": clf_metrics,
        "last_fold_coefs": last_lr_coefs,
        "last_fold_intercept": last_lr_intercept,
    }
