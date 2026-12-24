"""Unit & integration tests for anti look-ahead bias, lot sizing, and risk guards."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from src.backtest import (
    BacktestConfig,
    IS_END_UTC,
    V2_IS_END_UTC,
    load_h1_in_sample,
    load_h1_multiyear_in_sample,
    run_backtest,
    sanitize_spread_causal,
)
from src.data_utils import resample_ohlcv_causal
from src.risk_manager import (
    DailyLossGuard,
    EXNESS_XAUUSDC_SPEC,
    EXNESS_XAUUSDM_SPEC,
    RiskConfig,
    SymbolSpec,
    calculate_lot_size,
    loss_per_lot,
)
from src.strategy_baseline import BaselineParams, generate_baseline_signals
from src.strategy_pullback import PullbackParams, generate_pullback_signals


def _make_ohlcv(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    return df


def _make_synthetic_trend_df(n_bars: int = 300, start: str = "2026-01-05T00:00:00Z") -> pd.DataFrame:
    times = pd.date_range(start=start, periods=n_bars, freq="1h", tz="UTC")
    rng = np.random.default_rng(42)
    drift = np.linspace(0.0, 220.0, n_bars)
    wave = np.sin(np.arange(n_bars) / 9.0) * 6.0
    noise = rng.normal(0.0, 2.0, n_bars)
    closes = 4000.0 + drift + wave + noise
    opens = np.concatenate([[closes[0] - 1.0], closes[:-1]])
    highs = np.maximum(opens, closes) + np.abs(rng.normal(2.5, 1.0, n_bars))
    lows = np.minimum(opens, closes) - np.abs(rng.normal(2.5, 1.0, n_bars))
    spreads = np.full(n_bars, 200, dtype=int)
    return pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "tick_volume": np.full(n_bars, 5000, dtype=int),
            "spread": spreads,
        }
    )


def test_signals_have_no_look_ahead_bias() -> None:
    df_base = _make_synthetic_trend_df(320)
    cutoff_idx = 260

    df_mutated = df_base.copy()
    df_mutated.loc[cutoff_idx + 1 :, ["open", "high", "low", "close"]] *= 5.0
    df_mutated.loc[cutoff_idx + 1 :, "spread"] = 9999

    params = BaselineParams()
    sig_base = generate_baseline_signals(df_base, params).iloc[: cutoff_idx + 1]
    sig_mut = generate_baseline_signals(df_mutated, params).iloc[: cutoff_idx + 1]

    pd.testing.assert_frame_equal(sig_base, sig_mut, check_exact=True)


def test_backtest_equity_and_exited_trades_ignore_future_bars() -> None:
    df_base = _make_synthetic_trend_df(320)
    cutoff_idx = 265
    cutoff_time = df_base["time"].iloc[cutoff_idx]

    df_mutated = df_base.copy()
    df_mutated.loc[cutoff_idx + 1 :, ["open", "high", "low", "close"]] = 99999.0
    df_mutated.loc[cutoff_idx + 1 :, "low"] = 1.0
    df_mutated.loc[cutoff_idx + 1 :, "spread"] = 1500

    params = BaselineParams()
    res_base = run_backtest(df_base, generate_baseline_signals(df_base, params), EXNESS_XAUUSDM_SPEC)
    res_mut = run_backtest(df_mutated, generate_baseline_signals(df_mutated, params), EXNESS_XAUUSDM_SPEC)

    pd.testing.assert_series_equal(
        res_base["equity_curve"].iloc[: cutoff_idx + 1],
        res_mut["equity_curve"].iloc[: cutoff_idx + 1],
        check_exact=True,
    )
    trades_base = [t for t in res_base["trades"] if t.exit_time <= cutoff_time]
    trades_mut = [t for t in res_mut["trades"] if t.exit_time <= cutoff_time]
    assert trades_base == trades_mut


def test_signal_executes_at_next_bar_open_with_exact_costs() -> None:
    df = _make_ohlcv(
        [
            {"time": "2026-02-02T11:00:00Z", "open": 4000.0, "high": 4005.0, "low": 3995.0, "close": 4002.0, "spread": 200},
            {"time": "2026-02-02T12:00:00Z", "open": 4010.0, "high": 4012.0, "low": 4008.0, "close": 4011.0, "spread": 240},
            {"time": "2026-02-02T13:00:00Z", "open": 4011.0, "high": 4015.0, "low": 4009.0, "close": 4014.0, "spread": 200},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 0],
            "sl_distance": [20.0, np.nan, np.nan],
            "tp_distance": [40.0, np.nan, np.nan],
        },
        index=df.index,
    )
    config = BacktestConfig(initial_equity=10_000.0, extra_cost_points=100)
    result = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, config)

    assert len(result["trades"]) == 1
    trade = result["trades"][0]
    assert trade.signal_time == df["time"].iloc[0]
    assert trade.entry_time == df["time"].iloc[1]
    # Long executes at Bid_open[1] + (240 + 100) * 0.001 = 4010.340
    assert trade.entry_price == pytest.approx(4010.340)
    # Risk $50 / ($20 * 100 oz = $2000/lot) = 0.025 -> floored to 0.02 lot
    assert trade.lots == pytest.approx(0.02)
    # Cost = $0.34/oz * 100 oz * 0.02 lot = $0.68
    assert trade.total_cost_money == pytest.approx(0.68)


def test_lot_sizing_standard_usd_xauusdm() -> None:
    # $10,000 * 0.5% = $50; SL $25/oz => loss/lot = $2,500 => exact 0.02 lots
    assert calculate_lot_size(10_000.0, 25.0, EXNESS_XAUUSDM_SPEC, 0.005) == pytest.approx(0.02)
    # $10,000 * 0.5% = $50; SL $20/oz => raw 0.025 => must FLOOR to 0.02 lots
    assert calculate_lot_size(10_000.0, 20.0, EXNESS_XAUUSDM_SPEC, 0.005) == pytest.approx(0.02)
    # Tiny account ($100) => raw 0.0002 < volume_min 0.01 => skip (0.0)
    assert calculate_lot_size(100.0, 25.0, EXNESS_XAUUSDM_SPEC, 0.005) == 0.0
    # Zero / negative SL must fail closed
    with pytest.raises(ValueError):
        calculate_lot_size(10_000.0, 0.0, EXNESS_XAUUSDM_SPEC, 0.005)


def test_lot_sizing_standard_cent_xauusdc() -> None:
    # 10,000 USC ($100) * 0.5% = 50 USC; tick_val=0.1 USC, tick_size=0.001, SL=$25 => 2,500 USC/lot => 0.02 lots
    assert loss_per_lot(25.0, EXNESS_XAUUSDC_SPEC) == pytest.approx(2_500.0)
    assert calculate_lot_size(10_000.0, 25.0, EXNESS_XAUUSDC_SPEC, 0.005) == pytest.approx(0.02)
    # 50,000 USC ($500) * 0.5% = 250 USC => 0.10 cent-lots
    assert calculate_lot_size(50_000.0, 25.0, EXNESS_XAUUSDC_SPEC, 0.005) == pytest.approx(0.10)

    # Alternative Cent tick value convention should still respect risk cap strictly.
    alt_cent = SymbolSpec(
        symbol="XAUUSDc_alt",
        point=0.001,
        trade_tick_value=1.0,
        trade_tick_size=0.01,
        volume_min=0.01,
        volume_step=0.01,
        trade_contract_size=1.0,
        currency_profit="USC",
    )
    lots = calculate_lot_size(10_000.0, 25.0, alt_cent, 0.005)
    assert lots == pytest.approx(0.02)
    assert lots * loss_per_lot(25.0, alt_cent) <= 10_000.0 * 0.005


def test_worst_case_intrabar_sl_hits_first_long_and_short() -> None:
    # LONG: entry Ask = 4000.30, SL = 3990.30, TP = 4020.30; bar touches BOTH 3985 and 4025 -> SL wins!
    df_long = _make_ohlcv(
        [
            {"time": "2026-02-02T11:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-02-02T12:00:00Z", "open": 4000.0, "high": 4025.0, "low": 3985.0, "close": 4022.0, "spread": 200},
        ]
    )
    sig_long = pd.DataFrame({"signal": [1, 0], "sl_distance": [10.0, np.nan], "tp_distance": [20.0, np.nan]})
    res_long = run_backtest(df_long, sig_long, EXNESS_XAUUSDM_SPEC, BacktestConfig(initial_equity=10_000.0, extra_cost_points=100))
    assert len(res_long["trades"]) == 1
    assert res_long["trades"][0].exit_reason == "SL"
    assert res_long["trades"][0].pnl_money < 0

    # SHORT: entry Bid = 4000.00, SL = 4010.00, TP = 3980.00; Ask hits both 4010.30 and 3975.30 -> SL wins!
    df_short = _make_ohlcv(
        [
            {"time": "2026-02-02T11:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-02-02T12:00:00Z", "open": 4000.0, "high": 4010.0, "low": 3975.0, "close": 3976.0, "spread": 200},
        ]
    )
    sig_short = pd.DataFrame({"signal": [-1, 0], "sl_distance": [10.0, np.nan], "tp_distance": [20.0, np.nan]})
    res_short = run_backtest(df_short, sig_short, EXNESS_XAUUSDM_SPEC, BacktestConfig(initial_equity=10_000.0, extra_cost_points=100))
    assert len(res_short["trades"]) == 1
    assert res_short["trades"][0].exit_reason == "SL"
    assert res_short["trades"][0].pnl_money < 0


def test_daily_loss_guard_unit_and_backtest_integration() -> None:
    guard = DailyLossGuard(max_daily_loss_pct=0.020)
    day1 = date(2026, 2, 2)
    day2 = date(2026, 2, 3)

    guard.on_new_bar(day1, 10_000.0)
    assert guard.can_open_new_trade(9_801.0) is True   # -1.99% allowed
    assert guard.can_open_new_trade(9_800.0) is False  # -2.00% trips breaker
    assert guard.can_open_new_trade(10_500.0) is False # stays latched same day
    assert guard.trip_count == 1

    guard.on_new_bar(day2, 10_500.0)
    assert guard.can_open_new_trade(10_500.0) is True  # reset on next UTC day

    # Integration: big adverse gap on Day 1 loses >2%, blocks later Day 1 signal, allows Day 2 signal.
    df = _make_ohlcv(
        [
            {"time": "2026-02-02T09:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-02-02T10:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3995.0, "close": 3998.0, "spread": 200},
            # Massive adverse gap down on bar 2 forces >2% loss even with 0.5% nominal SL.
            {"time": "2026-02-02T11:00:00Z", "open": 3930.0, "high": 3935.0, "low": 3928.0, "close": 3932.0, "spread": 200},
            # Signal generated on bar 2 close attempts entry on bar 3 (same UTC day) -> MUST be blocked!
            {"time": "2026-02-02T12:00:00Z", "open": 3932.0, "high": 3936.0, "low": 3930.0, "close": 3934.0, "spread": 200},
            # Signal generated at 2026-02-03 08:00 attempts entry at 09:00 (next UTC day) -> ALLOWED!
            {"time": "2026-02-03T08:00:00Z", "open": 3934.0, "high": 3936.0, "low": 3932.0, "close": 3935.0, "spread": 200},
            {"time": "2026-02-03T09:00:00Z", "open": 3935.0, "high": 3940.0, "low": 3933.0, "close": 3938.0, "spread": 200},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 1, 0, 1, 0],
            "sl_distance": [10.0, np.nan, 10.0, np.nan, 10.0, np.nan],
            "tp_distance": [20.0, np.nan, 20.0, np.nan, 20.0, np.nan],
        },
        index=df.index,
    )
    cfg = BacktestConfig(initial_equity=10_000.0, extra_cost_points=100, risk=RiskConfig(0.005, 0.020, 300))
    res = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, cfg)

    assert res["metrics"]["daily_breaker_trips"] == 1
    assert res["metrics"]["skipped_daily_limit"] == 1
    assert len(res["trades"]) == 2
    assert res["trades"][0].exit_reason == "SL_GAP"
    assert res["trades"][1].entry_time == df["time"].iloc[5]


def test_session_rollover_and_spread_filters_block_entries() -> None:
    df = _make_ohlcv(
        [
            {"time": "2026-02-02T18:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            # Entry bar at 19:00 UTC (blocked rollover hour)
            {"time": "2026-02-02T19:00:00Z", "open": 4000.0, "high": 4002.0, "low": 3998.0, "close": 4001.0, "spread": 200},
            {"time": "2026-02-03T11:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            # Entry bar with excessive spread (350 > 300)
            {"time": "2026-02-03T12:00:00Z", "open": 4000.0, "high": 4002.0, "low": 3998.0, "close": 4001.0, "spread": 350},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 1, 0],
            "sl_distance": [10.0, np.nan, 10.0, np.nan],
            "tp_distance": [20.0, np.nan, 20.0, np.nan],
        },
        index=df.index,
    )
    res = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC)
    assert res["metrics"]["total_trades"] == 0
    assert res["metrics"]["skipped_session"] == 1
    assert res["metrics"]["skipped_spread"] == 1


def test_is_loader_enforces_hard_cutoff() -> None:
    df_is = load_h1_in_sample()
    assert not df_is.empty
    assert df_is["time"].max() <= IS_END_UTC


def test_pullback_signals_have_no_look_ahead_bias() -> None:
    df_base = _make_synthetic_trend_df(320)
    cutoff_idx = 260

    df_mutated = df_base.copy()
    df_mutated.loc[cutoff_idx + 1 :, ["open", "high", "low", "close"]] *= 4.0
    df_mutated.loc[cutoff_idx + 1 :, "spread"] = 9999

    params = PullbackParams()
    sig_base = generate_pullback_signals(df_base, params).iloc[: cutoff_idx + 1]
    sig_mut = generate_pullback_signals(df_mutated, params).iloc[: cutoff_idx + 1]

    pd.testing.assert_frame_equal(sig_base, sig_mut, check_exact=True)


def test_pullback_confirmation_blocks_falling_knife() -> None:
    # Build an uptrend where bar t-1 pulls back into EMA20 zone,
    # bar t is bearish (must NOT trigger), and bar t+1 closes bullish above EMA20 (valid).
    n = 230
    times = pd.date_range("2026-01-05T00:00:00Z", periods=n, freq="1h", tz="UTC")
    closes = np.linspace(4000.0, 4200.0, n)
    opens = closes - 1.0
    highs = closes + 1.5
    lows = opens - 1.5

    # Choose bar idx_bull at 12:00 UTC so session filter allows it.
    idx_touch = next(i for i in range(210, n - 3) if times[i].hour == 10)
    idx_knife = idx_touch + 1  # 11:00 UTC bearish candle -> blocked
    idx_bull = idx_touch + 2   # 12:00 UTC bullish close above EMA20 -> allowed

    # Force EMA20 touch on idx_touch without violating EMA200 deeply.
    lows[idx_touch] = closes[idx_touch] - 25.0
    # Bearish candle closing below open on idx_knife.
    opens[idx_knife] = closes[idx_knife] + 4.0
    highs[idx_knife] = opens[idx_knife] + 1.0
    # Bullish confirmation candle on idx_bull.
    opens[idx_bull] = closes[idx_bull] - 3.0
    lows[idx_bull] = opens[idx_bull] - 1.0

    df = pd.DataFrame(
        {
            "time": times,
            "open": opens,
            "high": highs,
            "low": lows,
            "close": closes,
            "spread": np.full(n, 200, dtype=int),
        }
    )
    sig = generate_pullback_signals(df, PullbackParams())
    assert sig.loc[idx_knife, "signal"] == 0
    assert sig.loc[idx_bull, "signal"] == 1


def test_sanitize_spread_causal_has_no_look_ahead() -> None:
    s_base = pd.Series([0.0, 180.0, 0.0, 220.0, -5.0, 240.0])
    s_mut = pd.Series([0.0, 180.0, 0.0, 220.0, -5.0, 999.0])

    c_base = sanitize_spread_causal(s_base, fallback_points=200.0)
    c_mut = sanitize_spread_causal(s_mut, fallback_points=200.0)

    assert list(c_base) == [200.0, 180.0, 180.0, 220.0, 220.0, 240.0]
    pd.testing.assert_series_equal(c_base.iloc[:5], c_mut.iloc[:5], check_exact=True)


def test_slippage_and_commission_strictly_reduce_pnl_on_sl_and_tp() -> None:
    # Trade 1 (LONG -> TP), Trade 2 (SHORT -> SL).
    df = _make_ohlcv(
        [
            {"time": "2026-02-02T10:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-02-02T11:00:00Z", "open": 4000.0, "high": 4025.0, "low": 3998.0, "close": 4022.0, "spread": 200},
            {"time": "2026-02-02T12:00:00Z", "open": 4022.0, "high": 4023.0, "low": 4021.0, "close": 4022.0, "spread": 200},
            {"time": "2026-02-02T13:00:00Z", "open": 4022.0, "high": 4035.0, "low": 4020.0, "close": 4034.0, "spread": 200},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, -1, 0],
            "sl_distance": [10.0, np.nan, 10.0, np.nan],
            "tp_distance": [20.0, np.nan, 20.0, np.nan],
        },
        index=df.index,
    )

    base = run_backtest(
        df,
        signals,
        EXNESS_XAUUSDM_SPEC,
        BacktestConfig(extra_cost_points=0, slippage_points=0.0, commission_per_lot=0.0),
    )
    slipped = run_backtest(
        df,
        signals,
        EXNESS_XAUUSDM_SPEC,
        BacktestConfig(extra_cost_points=0, slippage_points=50.0, commission_per_lot=0.0),
    )
    comm = run_backtest(
        df,
        signals,
        EXNESS_XAUUSDM_SPEC,
        BacktestConfig(extra_cost_points=0, slippage_points=0.0, commission_per_lot=7.0),
    )

    assert [t.exit_reason for t in base["trades"]] == ["TP", "SL"]
    assert [t.exit_reason for t in slipped["trades"]] == ["TP", "SL"]
    assert [t.exit_reason for t in comm["trades"]] == ["TP", "SL"]

    # TP loses entry slippage only (0.05/oz * 100 * 0.05 lots = $0.25); SL loses entry + exit (0.10/oz).
    assert slipped["metrics"]["net_profit"] < base["metrics"]["net_profit"]
    assert slipped["trades"][0].pnl_money < base["trades"][0].pnl_money
    assert slipped["trades"][1].pnl_money < base["trades"][1].pnl_money
    assert slipped["metrics"]["total_slippage_money"] > 0.0

    # Commission deducts directly per lot on both TP and SL trades.
    expected_comm = sum(t.lots * 7.0 for t in comm["trades"])
    assert comm["metrics"]["total_commission_money"] == pytest.approx(expected_comm)
    assert comm["metrics"]["net_profit"] == pytest.approx(base["metrics"]["net_profit"] - expected_comm, abs=0.02)


def test_max_spread_atr_ratio_filter_works() -> None:
    # Bar 1 spread = 250 pts ($0.25), ATR = $2.00 -> ratio 0.125 <= 0.15 (ALLOWED).
    # Bar 3 spread = 400 pts ($0.40), ATR = $2.00 -> ratio 0.200 > 0.15 (BLOCKED).
    df = _make_ohlcv(
        [
            {"time": "2026-02-02T10:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-02-02T11:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 250},
            {"time": "2026-02-02T12:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 200},
            {"time": "2026-02-02T13:00:00Z", "open": 4000.0, "high": 4001.0, "low": 3999.0, "close": 4000.0, "spread": 400},
        ]
    )
    # Close trade 1 at end of bar 1 so bar 3 evaluates fresh entry cleanly.
    df.loc[1, "high"] = 4025.0
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 1, 0],
            "atr14": [2.0, 2.0, 2.0, 2.0],
            "sl_distance": [10.0, np.nan, 10.0, np.nan],
            "tp_distance": [20.0, np.nan, 20.0, np.nan],
        },
        index=df.index,
    )
    cfg = BacktestConfig(extra_cost_points=0, max_spread_atr_ratio=0.15)
    res = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, cfg)
    assert res["metrics"]["total_trades"] == 1
    assert res["metrics"]["skipped_spread"] == 1


def test_v2_is_loader_enforces_hard_cutoff() -> None:
    df_v2 = load_h1_multiyear_in_sample()
    assert not df_v2.empty
    assert df_v2["time"].max() <= V2_IS_END_UTC
    assert (df_v2["spread"] > 0).all()


def test_resample_ohlcv_causal_no_look_ahead_and_first_spread() -> None:
    # Build two H4 buckets on Sunday 22:00-23:00 (20:00 bucket) + Monday 00:00-03:00 (00:00 bucket)
    rows = [
        {"time": "2023-01-08T22:00:00Z", "open": 1860.0, "high": 1865.0, "low": 1859.0, "close": 1863.0, "tick_volume": 100, "spread": 250},
        {"time": "2023-01-08T23:00:00Z", "open": 1863.0, "high": 1866.0, "low": 1861.0, "close": 1864.0, "tick_volume": 120, "spread": 900},
        {"time": "2023-01-09T00:00:00Z", "open": 1864.0, "high": 1868.0, "low": 1862.0, "close": 1867.0, "tick_volume": 200, "spread": 200},
        {"time": "2023-01-09T01:00:00Z", "open": 1867.0, "high": 1870.0, "low": 1865.0, "close": 1869.0, "tick_volume": 210, "spread": 600},
        {"time": "2023-01-09T02:00:00Z", "open": 1869.0, "high": 1872.0, "low": 1866.0, "close": 1871.0, "tick_volume": 220, "spread": 700},
        {"time": "2023-01-09T03:00:00Z", "open": 1871.0, "high": 1875.0, "low": 1870.0, "close": 1874.0, "tick_volume": 230, "spread": 800},
    ]
    df_h1 = _make_ohlcv(rows)

    h4 = resample_ohlcv_causal(df_h1, "4h")
    assert len(h4) == 2
    assert h4.loc[0, "time"].hour == 20
    # Spread MUST be opening H1 bar's spread (250 and 200), NEVER mean or max!
    assert h4.loc[0, "spread"] == pytest.approx(250.0)
    assert h4.loc[1, "spread"] == pytest.approx(200.0)
    assert h4.loc[1, "tick_volume"] == pytest.approx(860.0)

    # Mutate future H1 bars inside bucket 1 (01:00-03:00) -> open and spread of bucket 1 MUST NOT change.
    df_mut = df_h1.copy()
    df_mut.loc[3:, ["spread"]] = 1500
    df_mut.loc[3:, ["open", "high", "low", "close"]] = 2500.0
    h4_mut = resample_ohlcv_causal(df_mut, "4h")
    pd.testing.assert_series_equal(h4.iloc[0], h4_mut.iloc[0], check_exact=True)
    assert h4_mut.loc[1, "open"] == pytest.approx(h4.loc[1, "open"])
    assert h4_mut.loc[1, "spread"] == pytest.approx(h4.loc[1, "spread"])

    # NY-rollover D1 (offset=+2h) merges Sunday 22:00-23:00 UTC into Monday 2023-01-09 session!
    d1_ny = resample_ohlcv_causal(df_h1, "1D", d1_session_offset_hours=2)
    assert len(d1_ny) == 1
    assert d1_ny.loc[0, "time"] == pd.Timestamp("2023-01-09T00:00:00Z")
    assert d1_ny.loc[0, "open"] == pytest.approx(1860.0)
    assert d1_ny.loc[0, "spread"] == pytest.approx(250.0)

    # Strict UTC midnight D1 yields 2 bars (Sunday stub + Monday).
    d1_utc = resample_ohlcv_causal(df_h1, "1D", d1_session_offset_hours=0)
    assert len(d1_utc) == 2


def test_trailing_stop_ratchets_monotonically_and_is_causal() -> None:
    # Long enters at bar 1 open (4000.20), initial SL=3980.20, no fixed TP, trailing_atr_mult=3.0.
    # Bar 1 rallies to 4060 -> after bar 1 close, stop ratchets to 4060 - 3*10 = 4030.
    # Bar 2 pulls back slowly to 4035 while ATR doubles (stop candidate drops to 4060 - 3*20 = 4000) ->
    # MUST NOT retreat below 4030!
    # Bar 3 drops to 4025 -> MUST exit via TRAIL_SL at 4030 (locking ~+2.98R profit)!
    df_base = _make_ohlcv(
        [
            {"time": "2023-01-09T04:00:00Z", "open": 4000.0, "high": 4002.0, "low": 3998.0, "close": 4000.0, "spread": 200},
            {"time": "2023-01-09T08:00:00Z", "open": 4000.0, "high": 4060.0, "low": 3999.0, "close": 4055.0, "spread": 200},
            {"time": "2023-01-09T12:00:00Z", "open": 4055.0, "high": 4058.0, "low": 4035.0, "close": 4040.0, "spread": 200},
            {"time": "2023-01-09T16:00:00Z", "open": 4040.0, "high": 4042.0, "low": 4025.0, "close": 4028.0, "spread": 200},
            {"time": "2023-01-10T00:00:00Z", "open": 4028.0, "high": 4030.0, "low": 4020.0, "close": 4025.0, "spread": 200},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 0, 0, 0],
            "atr14": [10.0, 10.0, 20.0, 20.0, 20.0],
            "sl_distance": [20.0, np.nan, np.nan, np.nan, np.nan],
            "tp_distance": [np.nan, np.nan, np.nan, np.nan, np.nan],
        },
        index=df_base.index,
    )
    cfg = BacktestConfig(
        extra_cost_points=0,
        slippage_points=0.0,
        commission_per_lot=0.0,
        allowed_hours_utc=(0, 4, 8, 12, 16),
        blocked_hours_utc=(20,),
        trailing_atr_mult=3.0,
    )
    res_base = run_backtest(df_base, signals, EXNESS_XAUUSDM_SPEC, cfg)
    assert len(res_base["trades"]) == 1
    tr = res_base["trades"][0]
    assert tr.tp_price is None
    assert tr.exit_reason == "TRAIL_SL"
    assert tr.exit_price == pytest.approx(4030.0)
    assert tr.sl_price == pytest.approx(4030.0)
    assert tr.pnl_money > 0

    # Causality: distort bar 4 (after exit at bar 3) -> equity & trade up to bar 3 MUST stay identical.
    df_mut = df_base.copy()
    df_mut.loc[4, ["open", "high", "low", "close"]] = 9999.0
    sig_mut = signals.copy()
    sig_mut.loc[4, "atr14"] = 500.0
    res_mut = run_backtest(df_mut, sig_mut, EXNESS_XAUUSDM_SPEC, cfg)
    assert res_mut["trades"] == res_base["trades"]
    pd.testing.assert_series_equal(
        res_base["equity_curve"].iloc[:4],
        res_mut["equity_curve"].iloc[:4],
        check_exact=True,
    )


def test_channel_exit_uncapped_tp_with_slippage_and_commission() -> None:
    df = _make_ohlcv(
        [
            {"time": "2023-01-09T00:00:00Z", "open": 1800.0, "high": 1805.0, "low": 1795.0, "close": 1800.0, "spread": 200},
            {"time": "2023-01-10T00:00:00Z", "open": 1800.0, "high": 1900.0, "low": 1799.0, "close": 1895.0, "spread": 200},
            {"time": "2023-01-11T00:00:00Z", "open": 1895.0, "high": 1920.0, "low": 1880.0, "close": 1915.0, "spread": 200},
            {"time": "2023-01-12T00:00:00Z", "open": 1915.0, "high": 1918.0, "low": 1860.0, "close": 1865.0, "spread": 200},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 0, 0],
            "atr14": [10.0, 10.0, 10.0, 10.0],
            "sl_distance": [20.0, np.nan, np.nan, np.nan],
            "tp_distance": [np.nan, np.nan, np.nan, np.nan],
            # Bar 2 close raises channel stop to 1875.0 -> triggers TRAIL_SL on bar 3!
            "trail_stop_long": [1770.0, 1785.0, 1875.0, 1850.0],
            "trail_stop_short": [np.nan, np.nan, np.nan, np.nan],
        },
        index=df.index,
    )
    base_cfg = BacktestConfig(
        extra_cost_points=0,
        allowed_hours_utc=tuple(range(24)),
        blocked_hours_utc=(),
        slippage_points=0.0,
        commission_per_lot=0.0,
    )
    cost_cfg = BacktestConfig(
        extra_cost_points=0,
        allowed_hours_utc=tuple(range(24)),
        blocked_hours_utc=(),
        slippage_points=50.0,
        commission_per_lot=7.0,
    )
    res_base = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, base_cfg)
    res_cost = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, cost_cfg)

    t_b = res_base["trades"][0]
    t_c = res_cost["trades"][0]
    assert t_b.exit_reason == "TRAIL_SL"
    assert t_b.r_multiple > 3.0  # Uncapped TP ran past 3R!
    assert t_c.exit_reason == "TRAIL_SL"
    assert t_c.exit_price == pytest.approx(1875.0 - 0.05)
    assert t_c.pnl_money < t_b.pnl_money
    assert res_cost["metrics"]["total_slippage_money"] > 0.0
    assert res_cost["metrics"]["total_commission_money"] == pytest.approx(t_c.lots * 7.0)


def test_metrics_include_gross_net_hold_and_r_distribution() -> None:
    df = _make_ohlcv(
        [
            {"time": "2023-01-09T00:00:00Z", "open": 1800.0, "high": 1802.0, "low": 1798.0, "close": 1800.0, "spread": 200},
            {"time": "2023-01-10T00:00:00Z", "open": 1800.0, "high": 1805.0, "low": 1799.0, "close": 1803.0, "spread": 200},
            {"time": "2023-01-12T00:00:00Z", "open": 1803.0, "high": 1825.0, "low": 1802.0, "close": 1822.0, "spread": 200},
        ]
    )
    signals = pd.DataFrame(
        {
            "signal": [1, 0, 0],
            "sl_distance": [10.0, np.nan, np.nan],
            "tp_distance": [20.0, np.nan, np.nan],
        },
        index=df.index,
    )
    cfg = BacktestConfig(
        extra_cost_points=0,
        slippage_points=50.0,
        commission_per_lot=5.0,
        allowed_hours_utc=tuple(range(24)),
        blocked_hours_utc=(),
    )
    m = run_backtest(df, signals, EXNESS_XAUUSDM_SPEC, cfg)["metrics"]
    assert m["gross_pnl_money"] - m["total_cost_money"] == pytest.approx(m["net_pnl_money"], abs=0.02)
    assert m["avg_hold_days"] == pytest.approx(2.0)
    for key in ("median_r", "p90_r", "max_r", "worst_r"):
        assert key in m
