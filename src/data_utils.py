"""Causal OHLCV resampling utilities (H1 -> H4 / D1) with zero look-ahead bias."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

SUPPORTED_TIMEFRAMES = {"4h", "1D"}
DEFAULT_D1_SESSION_OFFSET_HOURS = 2  # Merges Sunday 22:00-23:00 UTC Exness open into Monday session
DEFAULT_SPREAD_FALLBACK_POINTS = 200.0


def _sanitize_spread_series(
    spread: pd.Series,
    fallback_points: float = DEFAULT_SPREAD_FALLBACK_POINTS,
) -> pd.Series:
    if fallback_points <= 0 or not math.isfinite(fallback_points):
        raise ValueError(f"fallback_points harus > 0, diterima: {fallback_points}")
    cleaned = spread.astype(float).copy()
    return cleaned.where(cleaned > 0.0, np.nan).ffill().fillna(float(fallback_points))


def resample_ohlcv_causal(
    df_h1: pd.DataFrame,
    timeframe: str,
    d1_session_offset_hours: int = DEFAULT_D1_SESSION_OFFSET_HOURS,
    spread_fallback_points: float = DEFAULT_SPREAD_FALLBACK_POINTS,
    drop_incomplete_last: bool = False,
) -> pd.DataFrame:
    """Resample closed H1 OHLCV bars to ``'4h'`` or ``'1D'`` causally in UTC.

    Anti look-ahead rules:
    - ``open = first``, ``high = max``, ``low = min``, ``close = last``, ``tick_volume = sum``.
    - ``spread = first`` (opening H1 bar's actual sanitized spread — NEVER ``mean`` or ``max``
      from future H1 bars within the same H4/D1 bucket).
    - For ``'4h'``, left-closed UTC buckets start at ``00, 04, 08, 12, 16, 20 UTC`` so weekday
      rollover hours and Sunday ``22:00-23:00 UTC`` opens both map to ``hour == 20``.
    - For ``'1D'``, ``d1_session_offset_hours=2`` aligns the session day with NY rollover
      (merging tiny Sunday ``22:00-23:00 UTC`` stub candles into Monday's session bar).
      Pass ``d1_session_offset_hours=0`` for strict UTC midnight bucketing.
    """
    if timeframe not in SUPPORTED_TIMEFRAMES:
        raise ValueError(f"Timeframe tidak didukung: {timeframe!r}. Pilih dari {sorted(SUPPORTED_TIMEFRAMES)}.")

    required = {"time", "open", "high", "low", "close", "tick_volume", "spread"}
    missing = required - set(df_h1.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang untuk resample: {sorted(missing)}")

    if df_h1.empty:
        return df_h1.copy()

    work = df_h1.copy()
    work["time"] = pd.to_datetime(work["time"], utc=True)
    work = work.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)
    work["spread"] = _sanitize_spread_series(work["spread"], fallback_points=spread_fallback_points)

    if timeframe == "4h":
        bucket_time = work["time"].dt.floor("4h")
    else:
        # Shift by +offset hours so 22:00 UTC rollover lands at 00:00 of the next session day.
        bucket_time = (work["time"] + pd.Timedelta(hours=d1_session_offset_hours)).dt.floor("1D")

    work["_bucket_time"] = bucket_time

    agg_spec: dict[str, str] = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "tick_volume": "sum",
        "spread": "first",
    }
    if "real_volume" in work.columns:
        agg_spec["real_volume"] = "sum"

    out = work.groupby("_bucket_time", sort=True, as_index=False).agg(agg_spec)
    out = out.rename(columns={"_bucket_time": "time"})
    out["time"] = pd.to_datetime(out["time"], utc=True)

    if drop_incomplete_last and len(out) > 1:
        counts = work.groupby("_bucket_time", sort=True)["close"].count()
        expected_min = 4 if timeframe == "4h" else 20
        if int(counts.iloc[-1]) < expected_min:
            out = out.iloc[:-1].reset_index(drop=True)

    return out.reset_index(drop=True)
