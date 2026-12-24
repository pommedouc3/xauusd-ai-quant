"""Causal higher-timeframe trend-following strategies for v2.0 (H4 & D1).

Zero parameter optimization — textbook defaults matching
``docs/01-hypotheses/06-v2-higher-tf-trend-following.md``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

try:
    from .strategy_baseline import compute_wilder_atr
except ImportError:
    from strategy_baseline import compute_wilder_atr


@dataclass(frozen=True)
class H4ChandelierParams:
    """Candidate V2-A: H4 Chandelier Trend-Breakout."""

    ema_slow: int = 200
    donchian_entry: int = 20
    atr_period: int = 14
    initial_sl_atr_mult: float = 2.0
    trailing_atr_mult: float = 3.0
    allowed_hours_utc: tuple[int, ...] = (0, 4, 8, 12, 16)
    blocked_hours_utc: tuple[int, ...] = (20,)


@dataclass(frozen=True)
class D1TurtleParams:
    """Candidate V2-B: D1 Classic Turtle System 1."""

    donchian_entry: int = 20
    donchian_exit: int = 10
    atr_period: int = 14
    initial_sl_atr_mult: float = 2.0


def generate_h4_chandelier_signals(
    df_h4: pd.DataFrame,
    params: H4ChandelierParams = H4ChandelierParams(),
) -> pd.DataFrame:
    """Generate causal H4 Chandelier Trend-Breakout signals (uncapped TP).

    Executes on ``open[t+1]`` inside ``src/backtest.py`` with ``trailing_atr_mult=3.0``.
    """
    required = {"time", "open", "high", "low", "close", "spread"}
    missing = required - set(df_h4.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang untuk V2-A H4: {sorted(missing)}")

    close = df_h4["close"].astype(float)
    high = df_h4["high"].astype(float)
    low = df_h4["low"].astype(float)

    ema_slow = close.ewm(span=params.ema_slow, adjust=False, min_periods=params.ema_slow).mean()
    don_high = high.shift(1).rolling(window=params.donchian_entry, min_periods=params.donchian_entry).max()
    don_low = low.shift(1).rolling(window=params.donchian_entry, min_periods=params.donchian_entry).min()
    atr = compute_wilder_atr(df_h4, period=params.atr_period)

    bar_hour = df_h4["time"].dt.hour
    session_ok = bar_hour.isin(params.allowed_hours_utc) & ~bar_hour.isin(params.blocked_hours_utc)
    ready = ema_slow.notna() & don_high.notna() & don_low.notna() & atr.notna() & (atr > 0)

    long_cond = ready & session_ok & (close > ema_slow) & (close > don_high)
    short_cond = ready & session_ok & (close < ema_slow) & (close < don_low)

    out = pd.DataFrame(index=df_h4.index)
    out["ema_slow"] = ema_slow
    out["donchian_high"] = don_high
    out["donchian_low"] = don_low
    out["atr14"] = atr
    out["signal"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(int)
    out["sl_distance"] = atr * params.initial_sl_atr_mult
    out["tp_distance"] = np.nan  # Uncapped TP (exits via Chandelier trailing stop)
    return out


def generate_d1_turtle_s1_signals(
    df_d1: pd.DataFrame,
    params: D1TurtleParams = D1TurtleParams(),
) -> pd.DataFrame:
    """Generate causal D1 Classic Turtle System 1 signals (uncapped TP + Donchian-10 exit).

    At closed bar ``t``, ``trail_stop_long`` holds ``low.rolling(10).min()`` and
    ``trail_stop_short`` holds ``high.rolling(10).max()``; applied from bar ``t+1`` open
    inside ``src/backtest.py``, this strictly equals ``Donchian 10 shift(1)`` with zero
    look-ahead bias and monotonic SL ratcheting.
    """
    required = {"time", "open", "high", "low", "close", "spread"}
    missing = required - set(df_d1.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang untuk V2-B D1: {sorted(missing)}")

    close = df_d1["close"].astype(float)
    high = df_d1["high"].astype(float)
    low = df_d1["low"].astype(float)

    don_entry_high = high.shift(1).rolling(window=params.donchian_entry, min_periods=params.donchian_entry).max()
    don_entry_low = low.shift(1).rolling(window=params.donchian_entry, min_periods=params.donchian_entry).min()
    atr = compute_wilder_atr(df_d1, period=params.atr_period)

    # Closed-bar 10-day channel stops applied from bar t+1 onward inside run_backtest().
    trail_long = low.rolling(window=params.donchian_exit, min_periods=params.donchian_exit).min()
    trail_short = high.rolling(window=params.donchian_exit, min_periods=params.donchian_exit).max()

    ready = don_entry_high.notna() & don_entry_low.notna() & atr.notna() & (atr > 0)
    long_cond = ready & (close > don_entry_high)
    short_cond = ready & (close < don_entry_low)

    out = pd.DataFrame(index=df_d1.index)
    out["donchian_high"] = don_entry_high
    out["donchian_low"] = don_entry_low
    out["atr14"] = atr
    out["signal"] = np.where(long_cond, 1, np.where(short_cond, -1, 0)).astype(int)
    out["sl_distance"] = atr * params.initial_sl_atr_mult
    out["tp_distance"] = np.nan  # Uncapped TP (exits via catastrophe SL or Donchian-10 trail)
    out["trail_stop_long"] = trail_long
    out["trail_stop_short"] = trail_short
    return out
