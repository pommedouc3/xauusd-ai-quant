"""Causal Baseline B strategy: H1 Confirmed Trend-Pullback (EMA 20/50/200).

All indicators and signals at row ``t`` depend strictly on closed-bar information
up to and including row ``t``. Designed to plug directly into ``src/backtest.py``
without modifying the backtest engine or risk manager.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

try:
    from .strategy_baseline import (
        DEFAULT_ALLOWED_HOURS_UTC,
        DEFAULT_BLOCKED_HOURS_UTC,
        compute_wilder_atr,
    )
except ImportError:
    from strategy_baseline import (
        DEFAULT_ALLOWED_HOURS_UTC,
        DEFAULT_BLOCKED_HOURS_UTC,
        compute_wilder_atr,
    )


@dataclass(frozen=True)
class PullbackParams:
    """Pre-registered Baseline B (Confirmed Trend-Pullback) parameters."""

    ema_pullback: int = 20
    ema_fast: int = 50
    ema_slow: int = 200
    lookback_bars: int = 3
    ema200_max_breach_atr: float = 0.5
    atr_period: int = 14
    sl_atr_mult: float = 1.5
    tp_atr_mult: float = 3.0
    max_spread_points: int = 300
    allowed_hours_utc: tuple[int, ...] = DEFAULT_ALLOWED_HOURS_UTC
    blocked_hours_utc: tuple[int, ...] = DEFAULT_BLOCKED_HOURS_UTC


def generate_pullback_signals(
    df: pd.DataFrame,
    params: PullbackParams = PullbackParams(),
) -> pd.DataFrame:
    """Generate causal pullback-confirmation signals (+1 long, -1 short, 0 flat).

    Rules:
    - Macro trend: ``EMA_50 > EMA_200`` (long) / ``EMA_50 < EMA_200`` (short).
    - Pullback in prior ``1..lookback_bars`` (``shift(1).rolling(lookback_bars)``):
      price touched the ``EMA_20`` or ``EMA_50`` zone without deeply breaking ``EMA_200``.
    - Confirmation at bar ``t``: closes back past ``EMA_20`` in trend direction with a
      matching candle body (``close > open`` for long, ``close < open`` for short).
    - Session/rollover and spread filters match Baseline A exactly.
    """
    required = {"time", "open", "high", "low", "close", "spread"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang untuk sinyal pullback: {sorted(missing)}")

    out = pd.DataFrame(index=df.index)
    open_p = df["open"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    close = df["close"].astype(float)

    ema_pb = close.ewm(span=params.ema_pullback, adjust=False, min_periods=params.ema_pullback).mean()
    ema_fast = close.ewm(span=params.ema_fast, adjust=False, min_periods=params.ema_fast).mean()
    ema_slow = close.ewm(span=params.ema_slow, adjust=False, min_periods=params.ema_slow).mean()
    atr = compute_wilder_atr(df, period=params.atr_period)

    breach_buf = atr * params.ema200_max_breach_atr

    # Touch zone checks strictly on prior completed bars [t-lookback_bars .. t-1].
    long_zone_touch = (low <= np.maximum(ema_pb, ema_fast)).astype(float)
    short_zone_touch = (high >= np.minimum(ema_pb, ema_fast)).astype(float)
    recent_long_touch = (
        long_zone_touch.shift(1).rolling(window=params.lookback_bars, min_periods=params.lookback_bars).max() == 1.0
    )
    recent_short_touch = (
        short_zone_touch.shift(1).rolling(window=params.lookback_bars, min_periods=params.lookback_bars).max() == 1.0
    )

    # Prior pullback bars must not close deeply against EMA_200.
    long_not_broken = (
        (close >= (ema_slow - breach_buf)).astype(float)
        .shift(1)
        .rolling(window=params.lookback_bars, min_periods=params.lookback_bars)
        .min()
        == 1.0
    )
    short_not_broken = (
        (close <= (ema_slow + breach_buf)).astype(float)
        .shift(1)
        .rolling(window=params.lookback_bars, min_periods=params.lookback_bars)
        .min()
        == 1.0
    )

    bar_hour = df["time"].dt.hour
    session_ok = bar_hour.isin(params.allowed_hours_utc) & ~bar_hour.isin(params.blocked_hours_utc)
    spread_ok = df["spread"] <= params.max_spread_points
    indicators_ready = ema_slow.notna() & atr.notna() & (atr > 0)

    long_cond = (
        indicators_ready
        & session_ok
        & spread_ok
        & (ema_fast > ema_slow)
        & recent_long_touch
        & long_not_broken
        & (close > ema_slow)
        & (close > ema_pb)
        & (close > open_p)
    )
    short_cond = (
        indicators_ready
        & session_ok
        & spread_ok
        & (ema_fast < ema_slow)
        & recent_short_touch
        & short_not_broken
        & (close < ema_slow)
        & (close < ema_pb)
        & (close < open_p)
    )

    signal = np.where(long_cond, 1, np.where(short_cond, -1, 0))

    out["ema_pullback"] = ema_pb
    out["ema_fast"] = ema_fast
    out["ema_slow"] = ema_slow
    out["atr14"] = atr
    out["signal"] = signal.astype(int)
    out["sl_distance"] = atr * params.sl_atr_mult
    out["tp_distance"] = atr * params.tp_atr_mult
    return out
