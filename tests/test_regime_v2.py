"""Unit tests for Fase 3C causal regime features, cross-strategy purge, and soft-sizing."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.meta_labeling import purge_train_indices
from src.regime_v2 import (
    AI_W_MAX,
    AI_W_MIN,
    DEFAULT_EMBARGO_HOURS,
    ai_soft_weight,
    build_regime_features,
    rule_based_regime_weight,
)


def _make_synthetic_ohlc(n: int = 260) -> pd.DataFrame:
    rng = np.random.default_rng(7)
    times = pd.date_range("2020-01-01", periods=n, freq="4h", tz="UTC")
    steps = rng.normal(0.15, 2.5, size=n)
    close = 1600.0 + np.cumsum(steps)
    open_ = np.r_[1600.0, close[:-1]]
    spread_w = np.abs(rng.normal(2.0, 0.8, size=n))
    high = np.maximum(open_, close) + spread_w
    low = np.minimum(open_, close) - spread_w
    spread = rng.integers(150, 280, size=n).astype(float)
    return pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "spread": spread,
        }
    )


def test_regime_features_have_no_look_ahead_bias() -> None:
    df_orig = _make_synthetic_ohlc(280)
    df_mut = df_orig.copy()

    cutoff = 230
    df_mut.loc[cutoff + 1 :, "open"] *= 3.0
    df_mut.loc[cutoff + 1 :, "high"] *= 3.5
    df_mut.loc[cutoff + 1 :, "low"] *= 0.4
    df_mut.loc[cutoff + 1 :, "close"] *= 3.2
    df_mut.loc[cutoff + 1 :, "spread"] = 999.0

    feat_orig = build_regime_features(df_orig)
    feat_mut = build_regime_features(df_mut)

    cols = [
        "adx_14",
        "kaufman_er_20",
        "vol_ratio",
        "raw_dist_ema200_atr",
        "spread_atr_ratio",
        "bar_range_atr",
    ]
    for col in cols:
        pd.testing.assert_series_equal(
            feat_orig.loc[:cutoff, col],
            feat_mut.loc[:cutoff, col],
            check_exact=True,
        )


def test_purged_wf_drops_overlapping_h4_and_d1_trades_with_120h_embargo() -> None:
    # Test fold runs 2021-06-10 00:00 -> 2021-06-20 00:00 UTC.
    # With embargo_hours=120 (5 days), forbidden zone is [2021-06-05 00:00, 2021-06-25 00:00].
    trades = pd.DataFrame(
        [
            # idx 0: old H4 trade cleanly before embargo -> KEEP
            {
                "sleeve": "h4",
                "entry_time": pd.Timestamp("2021-05-01T00:00:00+00:00"),
                "exit_time": pd.Timestamp("2021-05-10T00:00:00+00:00"),
            },
            # idx 1: long-holding D1 trade overlapping test fold -> PURGE
            {
                "sleeve": "d1",
                "entry_time": pd.Timestamp("2021-05-20T00:00:00+00:00"),
                "exit_time": pd.Timestamp("2021-06-15T00:00:00+00:00"),
            },
            # idx 2: H4 trade exiting inside the 120h pre-test embargo -> PURGE
            {
                "sleeve": "h4",
                "entry_time": pd.Timestamp("2021-06-01T00:00:00+00:00"),
                "exit_time": pd.Timestamp("2021-06-06T12:00:00+00:00"),
            },
            # idx 3: test fold trade
            {
                "sleeve": "h4",
                "entry_time": pd.Timestamp("2021-06-10T00:00:00+00:00"),
                "exit_time": pd.Timestamp("2021-06-20T00:00:00+00:00"),
            },
        ]
    )

    kept, purged_count = purge_train_indices(
        trades,
        train_candidate_indices=[0, 1, 2],
        test_indices=[3],
        embargo_hours=DEFAULT_EMBARGO_HOURS,
    )
    assert list(kept) == [0]
    assert purged_count == 2


def test_rule_based_regime_weight_and_ai_weight_bounds() -> None:
    pool = pd.DataFrame(
        {
            "adx_14": [15.0, 28.0, 25.0, 18.0, np.nan],
            "kaufman_er_20": [0.40, 0.15, 0.40, 0.10, np.nan],
        }
    )
    w_rule = rule_based_regime_weight(pool)
    assert list(w_rule) == [0.5, 0.5, 1.0, 0.5, 1.0]

    probs = np.array([-0.10, 0.00, 0.25, 0.375, 0.50, 0.75, 1.20])
    w_ai = ai_soft_weight(probs)
    assert np.all(w_ai >= AI_W_MIN)
    assert np.all(w_ai <= AI_W_MAX)
    assert np.isclose(w_ai[2], 0.50)
    assert np.isclose(w_ai[3], 0.75)
    assert np.isclose(w_ai[4], 1.00)
    assert np.isclose(w_ai[-1], 1.00)
