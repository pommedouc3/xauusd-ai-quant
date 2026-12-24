"""Unit tests for Fase 2C: causal meta-features, cross-strategy purge, and Friday flat."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.backtest import BacktestConfig, run_backtest
from src.meta_labeling import build_causal_bar_features, purge_train_indices
from src.risk_manager import EXNESS_XAUUSDM_SPEC, RiskConfig


def test_meta_features_have_no_look_ahead_bias() -> None:
    n = 300
    times = pd.date_range("2026-01-05T00:00:00Z", periods=n, freq="1h", tz="UTC")
    rng = np.random.default_rng(7)
    closes = 4000.0 + np.cumsum(rng.normal(0.1, 3.0, n))
    opens = np.concatenate([[closes[0] - 0.5], closes[:-1]])
    highs = np.maximum(opens, closes) + np.abs(rng.normal(2.0, 0.8, n))
    lows = np.minimum(opens, closes) - np.abs(rng.normal(2.0, 0.8, n))
    df_base = pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "spread": np.full(n, 200, dtype=int),
        }
    )

    cutoff_idx = 250
    df_mut = df_base.copy()
    df_mut.loc[cutoff_idx + 1 :, ["open", "high", "low", "close"]] *= 3.5
    df_mut.loc[cutoff_idx + 1 :, "spread"] = 9999

    f_base = build_causal_bar_features(df_base, EXNESS_XAUUSDM_SPEC).iloc[: cutoff_idx + 1]
    f_mut = build_causal_bar_features(df_mut, EXNESS_XAUUSDM_SPEC).iloc[: cutoff_idx + 1]

    pd.testing.assert_frame_equal(f_base, f_mut, check_exact=True)


def test_purge_removes_overlapping_and_embargoed_trades_across_strategies() -> None:
    # Construct trades from both strategies A (breakout) and B (pullback).
    trades = pd.DataFrame(
        [
            # idx 0 (breakout): exits well before test_start - 48h -> MUST KEEP
            {
                "strategy": "breakout",
                "entry_time": pd.Timestamp("2026-01-01T10:00:00Z"),
                "exit_time": pd.Timestamp("2026-01-02T10:00:00Z"),
            },
            # idx 1 (pullback): exits inside 48h embargo prior to test start (2026-01-10 10:00) -> MUST PURGE
            {
                "strategy": "pullback",
                "entry_time": pd.Timestamp("2026-01-07T10:00:00Z"),
                "exit_time": pd.Timestamp("2026-01-09T00:00:00Z"),
            },
            # idx 2 (breakout): entered before test fold, stayed open INTO test fold -> MUST PURGE
            {
                "strategy": "breakout",
                "entry_time": pd.Timestamp("2026-01-05T10:00:00Z"),
                "exit_time": pd.Timestamp("2026-01-11T15:00:00Z"),
            },
            # idx 3 (pullback): test fold trade
            {
                "strategy": "pullback",
                "entry_time": pd.Timestamp("2026-01-10T10:00:00Z"),
                "exit_time": pd.Timestamp("2026-01-12T10:00:00Z"),
            },
            # idx 4 (breakout): test fold trade
            {
                "strategy": "breakout",
                "entry_time": pd.Timestamp("2026-01-11T08:00:00Z"),
                "exit_time": pd.Timestamp("2026-01-13T10:00:00Z"),
            },
        ]
    )

    kept, purged_cnt = purge_train_indices(
        trades_df=trades,
        train_candidate_indices=[0, 1, 2],
        test_indices=[3, 4],
        embargo_hours=48,
    )
    assert list(kept) == [0]
    assert purged_cnt == 2


def test_friday_flat_closes_before_weekend_gap_and_blocks_late_entries() -> None:
    # Friday 2026-05-08:
    # - Trade 1 entered at 12:00 UTC (signal 11:00) -> MUST force-close at Friday 20:00 UTC BEFORE Sunday gap!
    # - Signal at 14:00 UTC attempts entry at Friday 15:00 UTC -> MUST be blocked when friday_flat_enabled=True!
    df = pd.DataFrame(
        [
            {"time": "2026-05-08T11:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-05-08T12:00:00Z", "open": 4000.0, "high": 4002.0, "low": 3998.0, "close": 4001.0, "spread": 200},
            {"time": "2026-05-08T20:00:00Z", "open": 4005.0, "high": 4006.0, "low": 4004.0, "close": 4005.0, "spread": 200},
            # Massive Sunday night gap down that would cause SL_GAP if still open!
            {"time": "2026-05-10T22:00:00Z", "open": 3900.0, "high": 3902.0, "low": 3898.0, "close": 3900.0, "spread": 200},
        ]
    )
    df["time"] = pd.to_datetime(df["time"], utc=True)
    signals = pd.DataFrame(
        {"signal": [1, 0, 0, 0], "sl_distance": [20.0, np.nan, np.nan, np.nan], "tp_distance": [40.0, np.nan, np.nan, np.nan]}
    )

    res_off = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, BacktestConfig(friday_flat_enabled=False))
    res_on = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, BacktestConfig(friday_flat_enabled=True))

    assert res_off["trades"][0].exit_reason == "SL_GAP"
    assert res_on["trades"][0].exit_reason == "FRIDAY_FLAT"
    assert res_on["trades"][0].exit_time == pd.Timestamp("2026-05-08T20:00:00Z")
    assert res_on["trades"][0].exit_price == pytest.approx(4005.0)
    assert res_on["trades"][0].pnl_money > 0

    # Verify late Friday entry block (>= 15:00 UTC).
    df_late = pd.DataFrame(
        [
            {"time": "2026-05-08T14:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-05-08T15:00:00Z", "open": 4000.0, "high": 4002.0, "low": 3998.0, "close": 4001.0, "spread": 200},
        ]
    )
    df_late["time"] = pd.to_datetime(df_late["time"], utc=True)
    sig_late = pd.DataFrame({"signal": [1, 0], "sl_distance": [20.0, np.nan], "tp_distance": [40.0, np.nan]})
    res_late = run_backtest(
        df_late,
        sig_late,
        EXNESS_XAUUSDM_SPEC,
        BacktestConfig(risk=RiskConfig(0.005, 0.02, 300), friday_flat_enabled=True),
    )
    assert res_late["metrics"]["total_trades"] == 0
    assert res_late["metrics"]["skipped_friday_flat"] == 1
