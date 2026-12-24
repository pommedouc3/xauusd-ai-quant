"""Causal Baseline v1.0 strategy: H1 Session Trend-Breakout (EMA + Donchian).

All indicators and signals at row ``t`` depend strictly on closed-bar information
up to and including row ``t``. Trade execution occurs at bar ``t+1`` open inside
``src/backtest.py``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


DEFAULT_ALLOWED_HOURS_UTC: tuple[int, ...] = tuple(range(7, 17))  # 07:00-16:00 UTC (LDN - early NY)
DEFAULT_BLOCKED_HOURS_UTC: tuple[int, ...] = (19, 20, 21, 22)     # Pre-rollover / daily break


@dataclass(frozen=True)
class BaselineParams:
    """Pre-registered Baseline v1.0 parameters (no parameter tuning)."""

    ema_fast: int = 50
    ema_slow: int = 200
    donchian_window: int = 20
    atr_period: int = 14
    sl_atr_mult: float = 1.5
    tp_atr_mult: float = 3.0
    max_spread_points: int = 300
    allowed_hours_utc: tuple[int, ...] = DEFAULT_ALLOWED_HOURS_UTC
    blocked_hours_utc: tuple[int, ...] = DEFAULT_BLOCKED_HOURS_UTC


def compute_wilder_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """Compute strictly causal Wilder ATR using ``close.shift(1)``."""
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - prev_close).abs(),
            (df["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def generate_baseline_signals(
    df: pd.DataFrame,
    params: BaselineParams = BaselineParams(),
) -> pd.DataFrame:
    """Generate causal entry signals (+1 long, -1 short, 0 flat) and ATR-based SL/TP distances.

    Guarantees:
    - Uses ``high.shift(1)`` and ``low.shift(1)`` for Donchian levels.
    - Uses causal EMA (``ewm(adjust=False)``) and Wilder ATR.
    - Never references rows after index ``t`` (zero look-ahead bias).
    """
    required = {"time", "open", "high", "low", "close", "spread"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang untuk sinyal baseline: {sorted(missing)}")

    out = pd.DataFrame(index=df.index)
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)

    ema_fast = close.ewm(span=params.ema_fast, adjust=False, min_periods=params.ema_fast).mean()
    ema_slow = close.ewm(span=params.ema_slow, adjust=False, min_periods=params.ema_slow).mean()

    donchian_high = high.shift(1).rolling(window=params.donchian_window, min_periods=params.donchian_window).max()
    donchian_low = low.shift(1).rolling(window=params.donchian_window, min_periods=params.donchian_window).min()

    atr = compute_wilder_atr(df, period=params.atr_period)

    bar_hour = df["time"].dt.hour
    session_ok = bar_hour.isin(params.allowed_hours_utc) & ~bar_hour.isin(params.blocked_hours_utc)
    spread_ok = df["spread"] <= params.max_spread_points
    indicators_ready = ema_slow.notna() & donchian_high.notna() & donchian_low.notna() & atr.notna() & (atr > 0)

    long_cond = indicators_ready & session_ok & spread_ok & (close > ema_fast) & (ema_fast > ema_slow) & (close > donchian_high)
    short_cond = indicators_ready & session_ok & spread_ok & (close < ema_fast) & (ema_fast < ema_slow) & (close < donchian_low)

    signal = np.where(long_cond, 1, np.where(short_cond, -1, 0))

    out["ema_fast"] = ema_fast
    out["ema_slow"] = ema_slow
    out["donchian_high"] = donchian_high
    out["donchian_low"] = donchian_low
    out["atr14"] = atr
    out["signal"] = signal.astype(int)
    out["sl_distance"] = atr * params.sl_atr_mult
    out["tp_distance"] = atr * params.tp_atr_mult
    return out
