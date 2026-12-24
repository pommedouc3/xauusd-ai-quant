"""Event-driven bar-by-bar backtest engine for XAUUSDm (In-Sample locked by default).

Strict execution & anti-leakage rules:
- Signal computed on closed bar ``t`` executes on ``open`` of bar ``t+1``.
- Uses actual per-bar MT5 ``spread`` column (in points) + ``extra_cost_points``
  (default ``100`` pts = ``$0.10/oz`` conservative buffer for slippage / Cent spread).
- Worst-case intra-bar resolution: if SL and TP are both touched inside the same bar,
  **SL is assumed to hit first**.
- CLI / ``run_baseline_is()`` enforces a hard In-Sample cutoff ``<= 2026-06-30 23:00 UTC``
  before computing any indicators, signals, or metrics. Out-of-Sample bars are never
  loaded into evaluation or printed.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

try:
    from .risk_manager import (
        DailyLossGuard,
        EXNESS_XAUUSDM_SPEC,
        RiskConfig,
        SymbolSpec,
        calculate_lot_size,
        loss_per_lot,
    )
    from .strategy_baseline import BaselineParams, generate_baseline_signals
except ImportError:
    from risk_manager import (
        DailyLossGuard,
        EXNESS_XAUUSDM_SPEC,
        RiskConfig,
        SymbolSpec,
        calculate_lot_size,
        loss_per_lot,
    )
    from strategy_baseline import BaselineParams, generate_baseline_signals

PROJECT_ROOT = Path(__file__).resolve().parent.parent
H1_PATH = PROJECT_ROOT / "data" / "xauusd_h1.csv"
H1_MULTIYEAR_PATH = PROJECT_ROOT / "data" / "xauusd_h1_multiyear.csv"
RESULTS_DIR = PROJECT_ROOT / "results"

# Hard chronological locks:
# - v1.0 IS cutoff (docs/01-hypotheses/00-eda-xauusd.md)
# - v2.0 IS cutoff (docs/01-hypotheses/05-v2-multiyear-protocol.md; >= 2024-01-01 Holdout LOCKED)
IS_END_UTC = pd.Timestamp("2026-06-30T23:00:00+00:00")
V2_IS_END_UTC = pd.Timestamp("2023-12-31T23:00:00+00:00")
DEFAULT_INITIAL_EQUITY = 10_000.0
DEFAULT_EXTRA_COST_POINTS = 100
DEFAULT_SPREAD_FALLBACK_POINTS = 200.0


def sanitize_spread_causal(
    spread: pd.Series,
    fallback_points: float = DEFAULT_SPREAD_FALLBACK_POINTS,
) -> pd.Series:
    """Causally replace non-positive spreads using forward-fill (no look-ahead).

    Leading ``<= 0`` entries (if any) fall back to ``fallback_points``.
    """
    if fallback_points <= 0 or not math.isfinite(fallback_points):
        raise ValueError(f"fallback_points harus > 0, diterima: {fallback_points}")
    cleaned = spread.astype(float).copy()
    cleaned = cleaned.where(cleaned > 0.0, np.nan).ffill().fillna(float(fallback_points))
    return cleaned


@dataclass(frozen=True)
class BacktestConfig:
    """Configuration for event-driven backtest simulation."""

    initial_equity: float = DEFAULT_INITIAL_EQUITY
    extra_cost_points: int = DEFAULT_EXTRA_COST_POINTS
    risk: RiskConfig = RiskConfig()
    allowed_hours_utc: tuple[int, ...] = tuple(range(7, 17))
    blocked_hours_utc: tuple[int, ...] = (19, 20, 21, 22)
    friday_flat_enabled: bool = False
    friday_block_entry_hour_utc: int = 15
    friday_force_close_hour_utc: int = 20
    # v2.0 realistic cost & relative spread filter options (backward-compatible defaults):
    slippage_points: float = 0.0           # Per-side adverse fill slippage (entry & SL/market exits)
    commission_per_lot: float = 0.0        # Round-trip USD commission per 1.00 lot deducted from PnL
    max_spread_atr_ratio: float | None = None  # If set, replaces static max_spread_points check
    spread_fallback_points: float = DEFAULT_SPREAD_FALLBACK_POINTS
    # v2.1 trailing stop option (backward-compatible default = None):
    trailing_atr_mult: float | None = None  # Causal Chandelier ATR stop using extreme price since entry


@dataclass
class TradeRecord:
    """Completed simulated trade with full cost and R-multiple attribution."""

    direction: int  # +1 long, -1 short
    signal_time: pd.Timestamp
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_price: float
    exit_price: float
    sl_price: float
    tp_price: float | None
    lots: float
    initial_risk_money: float
    entry_spread_pts: float
    exit_spread_pts: float
    extra_cost_pts: int
    total_cost_money: float
    pnl_money: float
    r_multiple: float
    exit_reason: str
    slippage_money: float = 0.0
    commission_money: float = 0.0


@dataclass
class _OpenPosition:
    direction: int
    signal_time: pd.Timestamp
    entry_time: pd.Timestamp
    entry_price: float
    sl_price: float
    tp_price: float | None
    lots: float
    initial_risk_money: float
    entry_spread_pts: float
    entry_cost_price: float
    entry_slip_price: float = 0.0
    initial_sl_price: float = 0.0
    extreme_price: float = 0.0


def load_h1_in_sample(path: Path = H1_PATH, is_end_utc: pd.Timestamp = IS_END_UTC) -> pd.DataFrame:
    """Load H1 dataset and strictly truncate to In-Sample bars (``time <= is_end_utc``)."""
    if not path.is_file():
        raise FileNotFoundError(f"Dataset H1 tidak ditemukan: {path}")

    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("time").drop_duplicates(subset=["time"], keep="last")

    # Hard IS lock: discard all OOS rows immediately before any feature/signal computation.
    df_is = df.loc[df["time"] <= is_end_utc].reset_index(drop=True)
    if df_is.empty:
        raise ValueError(f"Tidak ada data In-Sample pada rentang <= {is_end_utc.isoformat()}.")
    df_is["spread"] = sanitize_spread_causal(df_is["spread"])
    return df_is


def load_h1_multiyear_in_sample(
    path: Path = H1_MULTIYEAR_PATH,
    is_end_utc: pd.Timestamp = V2_IS_END_UTC,
) -> pd.DataFrame:
    """Load multi-year H1 dataset strictly locked to v2.0 IS (``<= 2023-12-31 23:00 UTC``)."""
    return load_h1_in_sample(path=path, is_end_utc=is_end_utc)


def _price_diff_to_money(price_diff: float, lots: float, spec: SymbolSpec) -> float:
    return (price_diff / spec.trade_tick_size) * spec.trade_tick_value * lots


def _bar_cost_price(spread_pts: float, extra_cost_points: int, spec: SymbolSpec) -> float:
    return (float(spread_pts) + float(extra_cost_points)) * spec.point


def _resolve_exit_on_bar(
    pos: _OpenPosition,
    bar_open: float,
    bar_high: float,
    bar_low: float,
    bar_spread_pts: float,
    extra_cost_points: int,
    spec: SymbolSpec,
) -> tuple[float, str, float] | None:
    """Evaluate SL/TP hit conservatively (SL ALWAYS wins intra-bar tie).

    MT5 OHLC candles are Bid quotes:
    - LONG entered at Ask (Bid_open + cost), exits at Bid (direct OHLC quotes).
    - SHORT entered at Bid (Bid_open), exits at Ask (OHLC quotes + cost).
    """
    if pos.direction == 1:
        is_trailed = pos.sl_price > pos.initial_sl_price + 1e-12
        sl_label = "TRAIL_SL" if is_trailed else "SL"
        sl_gap_label = "TRAIL_GAP" if is_trailed else "SL_GAP"
        # Check adverse gap / SL first.
        if bar_open <= pos.sl_price:
            return bar_open, sl_gap_label, 0.0
        sl_hit = bar_low <= pos.sl_price
        tp_hit = (pos.tp_price is not None) and (bar_high >= pos.tp_price)
        if sl_hit:
            return pos.sl_price, sl_label, 0.0
        if pos.tp_price is not None:
            if bar_open >= pos.tp_price:
                return bar_open, "TP_GAP", 0.0
            if tp_hit:
                return pos.tp_price, "TP", 0.0
        return None

    # SHORT: exit evaluated on simulated Ask = Bid + (bar_spread + extra_cost).
    exit_cost = _bar_cost_price(bar_spread_pts, extra_cost_points, spec)
    ask_open = bar_open + exit_cost
    ask_high = bar_high + exit_cost
    ask_low = bar_low + exit_cost
    is_trailed = pos.sl_price < pos.initial_sl_price - 1e-12
    sl_label = "TRAIL_SL" if is_trailed else "SL"
    sl_gap_label = "TRAIL_GAP" if is_trailed else "SL_GAP"

    if ask_open >= pos.sl_price:
        return ask_open, sl_gap_label, exit_cost
    sl_hit = ask_high >= pos.sl_price
    tp_hit = (pos.tp_price is not None) and (ask_low <= pos.tp_price)
    if sl_hit:
        return pos.sl_price, sl_label, exit_cost
    if pos.tp_price is not None:
        if ask_open <= pos.tp_price:
            return ask_open, "TP_GAP", exit_cost
        if tp_hit:
            return pos.tp_price, "TP", exit_cost
    return None


def _unrealized_pnl(
    pos: _OpenPosition,
    bid_price: float,
    spread_pts: float,
    extra_cost_points: int,
    spec: SymbolSpec,
) -> float:
    if pos.direction == 1:
        return _price_diff_to_money(bid_price - pos.entry_price, pos.lots, spec)
    ask_price = bid_price + _bar_cost_price(spread_pts, extra_cost_points, spec)
    return _price_diff_to_money(pos.entry_price - ask_price, pos.lots, spec)


def _compute_curve_metrics(equity_series: pd.Series, timestamps: pd.Series) -> dict[str, float]:
    start_eq = float(equity_series.iloc[0])
    end_eq = float(equity_series.iloc[-1])
    total_ret = (end_eq / start_eq) - 1.0

    elapsed_days = (timestamps.iloc[-1] - timestamps.iloc[0]).total_seconds() / 86_400.0
    elapsed_years = elapsed_days / 365.25 if elapsed_days > 0 else 0.0
    cagr = ((end_eq / start_eq) ** (1.0 / elapsed_years) - 1.0) if (elapsed_years > 0 and end_eq > 0) else 0.0

    rets = equity_series.pct_change().dropna()
    bars_per_year = len(rets) / elapsed_years if elapsed_years > 0 else 0.0
    std = float(rets.std(ddof=1)) if len(rets) > 1 else 0.0
    sharpe = (float(rets.mean()) / std) * math.sqrt(bars_per_year) if (std > 0 and bars_per_year > 0) else 0.0

    running_peak = equity_series.cummax()
    drawdown = (equity_series - running_peak) / running_peak
    max_dd = float(drawdown.min())

    return {
        "total_return_pct": round(total_ret * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "sharpe_ratio": round(sharpe, 3),
        "max_drawdown_pct": round(abs(max_dd) * 100.0, 2),
    }


def _compute_buy_and_hold(
    df: pd.DataFrame,
    spec: SymbolSpec,
    config: BacktestConfig,
) -> tuple[pd.Series, dict[str, float]]:
    """Compute realistic Buy & Hold benchmark (1x spread + extra cost on entry) on exact slice."""
    entry_cost = _bar_cost_price(float(df["spread"].iloc[0]), config.extra_cost_points, spec)
    entry_ask = float(df["open"].iloc[0]) + entry_cost
    # Mark-to-market at each bar close (Bid).
    bh_equity = config.initial_equity * (df["close"].astype(float) / entry_ask)
    metrics = _compute_curve_metrics(bh_equity, df["time"])
    return bh_equity, metrics


def _close_position(
    open_pos: _OpenPosition,
    raw_exit_price: float,
    reason: str,
    bar_time: pd.Timestamp,
    bar_spread: float,
    exit_spread_cost_price: float,
    config: BacktestConfig,
    spec: SymbolSpec,
) -> TradeRecord:
    """Finalize trade with direct adverse slippage on SL/market exits and round-trip commission."""
    slip_price = float(config.slippage_points) * spec.point
    apply_exit_slip = reason in {"SL", "SL_GAP", "TRAIL_SL", "TRAIL_GAP", "FRIDAY_FLAT", "END_OF_DATA"}
    exit_slip_price = slip_price if apply_exit_slip else 0.0

    if open_pos.direction == 1:
        exit_price = raw_exit_price - exit_slip_price
        gross_pnl = _price_diff_to_money(exit_price - open_pos.entry_price, open_pos.lots, spec)
        spread_cost_price = open_pos.entry_cost_price
    else:
        exit_price = raw_exit_price + exit_slip_price
        gross_pnl = _price_diff_to_money(open_pos.entry_price - exit_price, open_pos.lots, spec)
        spread_cost_price = exit_spread_cost_price

    slippage_money = _price_diff_to_money(open_pos.entry_slip_price + exit_slip_price, open_pos.lots, spec)
    commission_money = float(config.commission_per_lot) * open_pos.lots
    spread_money = _price_diff_to_money(spread_cost_price, open_pos.lots, spec)
    total_cost_money = spread_money + slippage_money + commission_money
    net_pnl = gross_pnl - commission_money
    r_mult = net_pnl / open_pos.initial_risk_money if open_pos.initial_risk_money > 0 else 0.0

    return TradeRecord(
        direction=open_pos.direction,
        signal_time=open_pos.signal_time,
        entry_time=open_pos.entry_time,
        exit_time=bar_time,
        entry_price=open_pos.entry_price,
        exit_price=exit_price,
        sl_price=open_pos.sl_price,
        tp_price=open_pos.tp_price,
        lots=open_pos.lots,
        initial_risk_money=open_pos.initial_risk_money,
        entry_spread_pts=open_pos.entry_spread_pts,
        exit_spread_pts=bar_spread,
        extra_cost_pts=config.extra_cost_points,
        total_cost_money=total_cost_money,
        pnl_money=net_pnl,
        r_multiple=r_mult,
        exit_reason=reason,
        slippage_money=slippage_money,
        commission_money=commission_money,
    )


def run_backtest(
    df: pd.DataFrame,
    signals_df: pd.DataFrame,
    spec: SymbolSpec = EXNESS_XAUUSDM_SPEC,
    config: BacktestConfig = BacktestConfig(),
) -> dict[str, Any]:
    """Run strictly causal event-driven backtest using ``signal[i-1]`` to enter at ``open[i]``."""
    if len(df) != len(signals_df):
        raise ValueError("Panjang df dan signals_df harus sama persis.")
    if len(df) < 2:
        raise ValueError("Minimal 2 bar dibutuhkan untuk simulasi backtest.")
    if config.slippage_points < 0 or config.commission_per_lot < 0:
        raise ValueError("slippage_points dan commission_per_lot harus >= 0.")

    if config.max_spread_atr_ratio is not None and "atr14" not in signals_df.columns:
        raise ValueError("Kolom 'atr14' wajib ada di signals_df saat max_spread_atr_ratio diaktifkan.")
    if config.trailing_atr_mult is not None:
        if config.trailing_atr_mult <= 0 or not math.isfinite(config.trailing_atr_mult):
            raise ValueError(f"trailing_atr_mult harus > 0, diterima: {config.trailing_atr_mult}")
        if "atr14" not in signals_df.columns:
            raise ValueError("Kolom 'atr14' wajib ada di signals_df saat trailing_atr_mult diaktifkan.")

    guard = DailyLossGuard(max_daily_loss_pct=config.risk.max_daily_loss_pct)
    balance = float(config.initial_equity)
    open_pos: _OpenPosition | None = None
    trades: list[TradeRecord] = []
    equity_values: list[float] = [balance]

    skipped_session = 0
    skipped_spread = 0
    skipped_daily_limit = 0
    skipped_min_lot = 0
    skipped_friday_flat = 0

    # Initialize daily guard on bar 0 UTC date.
    guard.on_new_bar(df["time"].iloc[0].date(), balance)

    times = df["time"]
    opens = df["open"].to_numpy(dtype=float)
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    closes = df["close"].to_numpy(dtype=float)
    spreads = sanitize_spread_causal(df["spread"], config.spread_fallback_points).to_numpy(dtype=float)

    sig_arr = signals_df["signal"].to_numpy(dtype=int)
    sl_dist_arr = signals_df["sl_distance"].to_numpy(dtype=float)
    tp_dist_arr = signals_df["tp_distance"].to_numpy(dtype=float)
    atr_arr = signals_df["atr14"].to_numpy(dtype=float) if "atr14" in signals_df.columns else None
    trail_long_arr = (
        signals_df["trail_stop_long"].to_numpy(dtype=float) if "trail_stop_long" in signals_df.columns else None
    )
    trail_short_arr = (
        signals_df["trail_stop_short"].to_numpy(dtype=float) if "trail_stop_short" in signals_df.columns else None
    )
    slip_price = float(config.slippage_points) * spec.point

    for i in range(1, len(df)):
        bar_time = times.iloc[i]
        bar_open = opens[i]
        bar_high = highs[i]
        bar_low = lows[i]
        bar_close = closes[i]
        bar_spread = spreads[i]

        # 1. Reset daily breaker on UTC day rollover using mark-to-market open equity.
        open_eq = balance + (
            _unrealized_pnl(open_pos, bar_open, bar_spread, config.extra_cost_points, spec)
            if open_pos is not None
            else 0.0
        )
        guard.on_new_bar(bar_time.date(), open_eq)

        exited_this_bar = False

        # 2. If position already open from earlier bar, ratchet causal trailing stop using bar i-1 data.
        if open_pos is not None:
            if open_pos.direction == 1:
                if trail_long_arr is not None:
                    cand_ch = float(trail_long_arr[i - 1])
                    if math.isfinite(cand_ch):
                        open_pos.sl_price = max(open_pos.sl_price, cand_ch)
                if config.trailing_atr_mult is not None and atr_arr is not None:
                    prev_atr = float(atr_arr[i - 1])
                    if math.isfinite(prev_atr) and prev_atr > 0:
                        cand_atr = open_pos.extreme_price - config.trailing_atr_mult * prev_atr
                        open_pos.sl_price = max(open_pos.sl_price, cand_atr)
            else:
                if trail_short_arr is not None:
                    cand_ch = float(trail_short_arr[i - 1])
                    if math.isfinite(cand_ch):
                        open_pos.sl_price = min(open_pos.sl_price, cand_ch)
                if config.trailing_atr_mult is not None and atr_arr is not None:
                    prev_atr = float(atr_arr[i - 1])
                    if math.isfinite(prev_atr) and prev_atr > 0:
                        cand_atr = open_pos.extreme_price + config.trailing_atr_mult * prev_atr
                        open_pos.sl_price = min(open_pos.sl_price, cand_atr)

        # Check Friday flat first then SL/TP (worst-case intra-bar: SL wins ties).
        if (
            open_pos is not None
            and config.friday_flat_enabled
            and int(bar_time.day_of_week) == 4
            and int(bar_time.hour) >= config.friday_force_close_hour_utc
        ):
            exit_cost_price = (
                0.0
                if open_pos.direction == 1
                else _bar_cost_price(bar_spread, config.extra_cost_points, spec)
            )
            raw_exit = bar_open if open_pos.direction == 1 else bar_open + exit_cost_price
            rec = _close_position(open_pos, raw_exit, "FRIDAY_FLAT", bar_time, bar_spread, exit_cost_price, config, spec)
            balance += rec.pnl_money
            trades.append(rec)
            open_pos = None
            exited_this_bar = True
            guard.check_equity(balance)

        if open_pos is not None:
            hit = _resolve_exit_on_bar(
                open_pos,
                bar_open,
                bar_high,
                bar_low,
                bar_spread,
                config.extra_cost_points,
                spec,
            )
            if hit is not None:
                raw_exit, reason, exit_cost_price = hit
                rec = _close_position(open_pos, raw_exit, reason, bar_time, bar_spread, exit_cost_price, config, spec)
                balance += rec.pnl_money
                trades.append(rec)
                open_pos = None
                exited_this_bar = True
                guard.check_equity(balance)

        # 3. Evaluate previous closed bar signal (t = i - 1) for execution at bar i open.
        prev_sig = int(sig_arr[i - 1])
        if open_pos is None and not exited_this_bar and prev_sig != 0:
            bar_hour = int(bar_time.hour)
            sl_dist = float(sl_dist_arr[i - 1])
            tp_dist = float(tp_dist_arr[i - 1])

            if config.max_spread_atr_ratio is not None and atr_arr is not None:
                prev_atr = float(atr_arr[i - 1])
                spread_blocked = (not math.isfinite(prev_atr) or prev_atr <= 0) or (
                    (bar_spread * spec.point) / prev_atr > config.max_spread_atr_ratio
                )
            else:
                spread_blocked = bar_spread > config.risk.max_spread_points

            if bar_hour in config.blocked_hours_utc or bar_hour not in config.allowed_hours_utc:
                skipped_session += 1
            elif (
                config.friday_flat_enabled
                and int(bar_time.day_of_week) == 4
                and bar_hour >= config.friday_block_entry_hour_utc
            ):
                skipped_friday_flat += 1
            elif spread_blocked:
                skipped_spread += 1
            elif not guard.can_open_new_trade(balance):
                skipped_daily_limit += 1
            elif not (math.isfinite(sl_dist) and sl_dist > 0):
                skipped_min_lot += 1
            else:
                lots = calculate_lot_size(
                    equity=balance,
                    sl_distance_price=sl_dist,
                    spec=spec,
                    risk_per_trade_pct=config.risk.risk_per_trade_pct,
                )
                if lots <= 0:
                    skipped_min_lot += 1
                else:
                    has_tp = math.isfinite(tp_dist) and tp_dist > 0
                    entry_cost_price = _bar_cost_price(bar_spread, config.extra_cost_points, spec)
                    if prev_sig == 1:
                        # Anchor SL/TP to pre-slippage market Ask so slippage strictly reduces PnL & R.
                        ref_entry_price = bar_open + entry_cost_price
                        sl_price = ref_entry_price - sl_dist
                        tp_price: float | None = (ref_entry_price + tp_dist) if has_tp else None
                        entry_price = ref_entry_price + slip_price
                    else:
                        # Anchor SL/TP to pre-slippage market Bid so slippage strictly reduces PnL & R.
                        ref_entry_price = bar_open
                        sl_price = ref_entry_price + sl_dist
                        tp_price = (ref_entry_price - tp_dist) if has_tp else None
                        entry_price = ref_entry_price - slip_price

                    init_risk = loss_per_lot(sl_dist, spec) * lots
                    open_pos = _OpenPosition(
                        direction=prev_sig,
                        signal_time=times.iloc[i - 1],
                        entry_time=bar_time,
                        entry_price=entry_price,
                        sl_price=sl_price,
                        tp_price=tp_price,
                        lots=lots,
                        initial_risk_money=init_risk,
                        entry_spread_pts=bar_spread,
                        entry_cost_price=entry_cost_price if prev_sig == 1 else 0.0,
                        entry_slip_price=slip_price,
                        initial_sl_price=sl_price,
                        extreme_price=bar_open,
                    )

                    # Because entry fills at open[i], price can hit SL/TP within bar i itself.
                    hit_same_bar = _resolve_exit_on_bar(
                        open_pos,
                        bar_open,
                        bar_high,
                        bar_low,
                        bar_spread,
                        config.extra_cost_points,
                        spec,
                    )
                    if hit_same_bar is not None:
                        raw_exit, reason, exit_cost_price = hit_same_bar
                        rec = _close_position(open_pos, raw_exit, reason, bar_time, bar_spread, exit_cost_price, config, spec)
                        balance += rec.pnl_money
                        trades.append(rec)
                        open_pos = None
                        guard.check_equity(balance)

        # 4. Update trailing extreme strictly AFTER bar i exit checks (used from bar i+1 onward).
        if open_pos is not None:
            if open_pos.direction == 1:
                open_pos.extreme_price = max(open_pos.extreme_price, bar_high)
            else:
                open_pos.extreme_price = min(open_pos.extreme_price, bar_low)

        # End-of-bar mark-to-market equity snapshot and breaker update.
        close_eq = balance + (
            _unrealized_pnl(open_pos, bar_close, bar_spread, config.extra_cost_points, spec)
            if open_pos is not None
            else 0.0
        )
        guard.check_equity(close_eq)
        equity_values.append(close_eq)

    # Close any open position cleanly at final bar close (Bid for Long, Ask for Short).
    if open_pos is not None:
        last_time = times.iloc[-1]
        last_close = closes[-1]
        last_spread = spreads[-1]
        exit_cost_price = 0.0 if open_pos.direction == 1 else _bar_cost_price(last_spread, config.extra_cost_points, spec)
        raw_exit = last_close if open_pos.direction == 1 else last_close + exit_cost_price
        rec = _close_position(open_pos, raw_exit, "END_OF_DATA", last_time, last_spread, exit_cost_price, config, spec)
        balance += rec.pnl_money
        trades.append(rec)
        equity_values[-1] = balance

    equity_series = pd.Series(equity_values, index=df.index, name="equity")
    curve_metrics = _compute_curve_metrics(equity_series, times)
    bh_equity, bh_metrics = _compute_buy_and_hold(df, spec, config)

    pnls = np.array([t.pnl_money for t in trades], dtype=float)
    r_mults = np.array([t.r_multiple for t in trades], dtype=float)
    wins = pnls[pnls > 0]
    losses = pnls[pnls <= 0]
    gross_profit = float(wins.sum()) if len(wins) else 0.0
    gross_loss = float(abs(losses.sum())) if len(losses) else 0.0
    profit_factor = round(gross_profit / gross_loss, 3) if gross_loss > 0 else (None if gross_profit == 0 else float("inf"))

    win_r = r_mults[r_mults > 0]
    loss_r = r_mults[r_mults <= 0]
    exit_counts: dict[str, int] = {}
    for t in trades:
        exit_counts[t.exit_reason] = exit_counts.get(t.exit_reason, 0) + 1

    total_cost_money = sum(t.total_cost_money for t in trades)
    net_pnl_money = sum(t.pnl_money for t in trades)
    gross_pnl_money = net_pnl_money + total_cost_money
    hold_days = [(t.exit_time - t.entry_time).total_seconds() / 86_400.0 for t in trades]

    metrics: dict[str, Any] = {
        "initial_equity": round(config.initial_equity, 2),
        "final_equity": round(balance, 2),
        "net_profit": round(balance - config.initial_equity, 2),
        "gross_pnl_money": round(gross_pnl_money, 2),
        "net_pnl_money": round(net_pnl_money, 2),
        **curve_metrics,
        "total_trades": len(trades),
        "long_trades": sum(1 for t in trades if t.direction == 1),
        "short_trades": sum(1 for t in trades if t.direction == -1),
        "win_rate_pct": round(float((pnls > 0).mean() * 100.0), 2) if len(pnls) else 0.0,
        "profit_factor": profit_factor,
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "expectancy_r": round(float(r_mults.mean()), 3) if len(r_mults) else 0.0,
        "avg_win_r": round(float(win_r.mean()), 3) if len(win_r) else 0.0,
        "avg_loss_r": round(float(loss_r.mean()), 3) if len(loss_r) else 0.0,
        "median_r": round(float(np.median(r_mults)), 3) if len(r_mults) else 0.0,
        "p90_r": round(float(np.percentile(r_mults, 90)), 3) if len(r_mults) else 0.0,
        "max_r": round(float(np.max(r_mults)), 3) if len(r_mults) else 0.0,
        "worst_r": round(float(np.min(r_mults)), 3) if len(r_mults) else 0.0,
        "avg_hold_days": round(float(np.mean(hold_days)), 2) if hold_days else 0.0,
        "total_cost_money": round(total_cost_money, 2),
        "total_slippage_money": round(sum(t.slippage_money for t in trades), 2),
        "total_commission_money": round(sum(t.commission_money for t in trades), 2),
        "avg_entry_spread_pts": round(float(np.mean([t.entry_spread_pts for t in trades])), 1) if trades else 0.0,
        "exit_reasons": exit_counts,
        "daily_breaker_trips": guard.trip_count,
        "skipped_session": skipped_session,
        "skipped_spread": skipped_spread,
        "skipped_daily_limit": skipped_daily_limit,
        "skipped_min_lot": skipped_min_lot,
        "skipped_friday_flat": skipped_friday_flat,
        "buy_and_hold": bh_metrics,
    }

    return {
        "equity_curve": equity_series,
        "buy_and_hold_curve": bh_equity,
        "times": times,
        "trades": trades,
        "metrics": metrics,
    }


def plot_equity_and_drawdown(
    times: pd.Series,
    equity: pd.Series,
    bh_equity: pd.Series,
    metrics: dict[str, Any],
    out_path: Path,
) -> None:
    """Save 2-panel equity curve (vs Buy & Hold) and drawdown PNG chart."""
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

    running_peak = equity.cummax()
    dd_pct = ((equity - running_peak) / running_peak) * 100.0
    bh_peak = bh_equity.cummax()
    bh_dd_pct = ((bh_equity - bh_peak) / bh_peak) * 100.0

    fig, axes = plt.subplots(2, 1, figsize=(11.8, 7.6), sharex=True, gridspec_kw={"height_ratios": [1.55, 1.0]})

    ax1 = axes[0]
    ax1.plot(
        times,
        equity,
        color="#1d4ed8",
        linewidth=1.8,
        label=f"Baseline v1.0 ({metrics['total_return_pct']:+.2f}%, Sharpe {metrics['sharpe_ratio']:.2f})",
    )
    bh = metrics["buy_and_hold"]
    ax1.plot(
        times,
        bh_equity,
        color="#6b7280",
        linewidth=1.25,
        linestyle="--",
        label=f"Buy & Hold XAUUSDm ({bh['total_return_pct']:+.2f}%, Sharpe {bh['sharpe_ratio']:.2f})",
    )
    ax1.axhline(metrics["initial_equity"], color="#111827", linewidth=0.7, linestyle=":")
    ax1.set_ylabel("Equity (USD)")
    ax1.set_title(
        "Baseline v1.0 H1 Session Trend-Breakout — In-Sample Only (OOS Terkunci >= 2026-07-01)",
        fontsize=12.0,
        fontweight="bold",
        pad=14,
    )
    subtitle = (
        f"{times.iloc[0].strftime('%Y-%m-%d')} s.d. {times.iloc[-1].strftime('%Y-%m-%d')} UTC | "
        f"Trades: {metrics['total_trades']} | PF: {metrics['profit_factor']} | "
        f"WR: {metrics['win_rate_pct']:.1f}% | Exp: {metrics['expectancy_r']:+.3f}R | "
        f"Max DD: {metrics['max_drawdown_pct']:.2f}%"
    )
    ax1.text(0.5, 1.015, subtitle, transform=ax1.transAxes, ha="center", fontsize=8.5, color="#4b5563")
    ax1.legend(loc="upper left", frameon=True, facecolor="white", framealpha=0.90, fontsize=8.6)

    ax2 = axes[1]
    ax2.fill_between(times, dd_pct, 0, color="#dc2626", alpha=0.28, label=f"Baseline DD (Max -{metrics['max_drawdown_pct']:.2f}%)")
    ax2.plot(times, dd_pct, color="#b91c1c", linewidth=1.2)
    ax2.plot(times, bh_dd_pct, color="#6b7280", linewidth=1.0, linestyle="--", label=f"Buy & Hold DD (Max -{bh['max_drawdown_pct']:.2f}%)")
    ax2.set_ylabel("Drawdown (%)")
    ax2.set_xlabel("Tanggal (UTC)")
    ax2.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax2.tick_params(axis="x", rotation=25)
    ax2.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.90, fontsize=8.4)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def run_baseline_is() -> dict[str, Any]:
    """Load IS-only H1 data, execute Baseline v1.0 backtest, save chart + JSON summary."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df_is = load_h1_in_sample(H1_PATH, IS_END_UTC)

    params = BaselineParams()
    config = BacktestConfig(
        initial_equity=DEFAULT_INITIAL_EQUITY,
        extra_cost_points=DEFAULT_EXTRA_COST_POINTS,
        risk=RiskConfig(
            risk_per_trade_pct=0.005,
            max_daily_loss_pct=0.020,
            max_spread_points=params.max_spread_points,
        ),
        allowed_hours_utc=params.allowed_hours_utc,
        blocked_hours_utc=params.blocked_hours_utc,
    )

    signals_df = generate_baseline_signals(df_is, params)
    result = run_backtest(df_is, signals_df, spec=EXNESS_XAUUSDM_SPEC, config=config)

    chart_path = RESULTS_DIR / "baseline_v1_is.png"
    plot_equity_and_drawdown(
        result["times"],
        result["equity_curve"],
        result["buy_and_hold_curve"],
        result["metrics"],
        chart_path,
    )

    summary_payload = {
        "segment": "IN_SAMPLE_ONLY",
        "is_lock_end_utc": IS_END_UTC.isoformat(),
        "bars": int(len(df_is)),
        "start_utc": df_is["time"].iloc[0].isoformat(),
        "end_utc": df_is["time"].iloc[-1].isoformat(),
        "strategy_params": asdict(params),
        "backtest_config": {
            "initial_equity": config.initial_equity,
            "extra_cost_points": config.extra_cost_points,
            "risk_per_trade_pct": config.risk.risk_per_trade_pct,
            "max_daily_loss_pct": config.risk.max_daily_loss_pct,
            "max_spread_points": config.risk.max_spread_points,
        },
        "symbol_spec": asdict(EXNESS_XAUUSDM_SPEC),
        "metrics": result["metrics"],
        "chart": str(chart_path.relative_to(PROJECT_ROOT)),
    }
    summary_path = RESULTS_DIR / "baseline_v1_is_summary.json"
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    return summary_payload


def main() -> None:
    summary = run_baseline_is()
    m = summary["metrics"]
    bh = m["buy_and_hold"]
    print("=== BASELINE v1.0 BACKTEST (IN-SAMPLE ONLY) ===")
    print(f"Periode IS   : {summary['start_utc']} -> {summary['end_utc']} ({summary['bars']:,} bar)")
    print(f"OOS Status   : TERKUNCI (tidak dimuat / tidak dievaluasi, >= 2026-07-01 UTC)")
    print(f"Biaya        : spread aktual per bar + extra_cost_points={summary['backtest_config']['extra_cost_points']}")
    print(f"Total Return : {m['total_return_pct']:+.2f}% (${m['initial_equity']:,.2f} -> ${m['final_equity']:,.2f})")
    print(f"CAGR         : {m['cagr_pct']:+.2f}% | Sharpe: {m['sharpe_ratio']:.3f} | Max DD: {m['max_drawdown_pct']:.2f}%")
    print(f"Trades       : {m['total_trades']} (L={m['long_trades']}, S={m['short_trades']}) | Win Rate: {m['win_rate_pct']:.2f}%")
    print(f"Profit Factor: {m['profit_factor']} | Expectancy: {m['expectancy_r']:+.3f}R (AvgWin={m['avg_win_r']:+.3f}R, AvgLoss={m['avg_loss_r']:+.3f}R)")
    print(f"Total Biaya  : ${m['total_cost_money']:,.2f} | Avg Entry Spread: {m['avg_entry_spread_pts']} pts")
    print(f"Exit Reasons : {m['exit_reasons']} | Daily Breaker Trips: {m['daily_breaker_trips']}")
    print(f"Skipped      : session={m['skipped_session']}, spread={m['skipped_spread']}, daily_limit={m['skipped_daily_limit']}, min_lot={m['skipped_min_lot']}")
    print(f"Buy & Hold   : {bh['total_return_pct']:+.2f}% | CAGR: {bh['cagr_pct']:+.2f}% | Sharpe: {bh['sharpe_ratio']:.3f} | Max DD: {bh['max_drawdown_pct']:.2f}%")
    print(f"Chart        : {summary['chart']}")


if __name__ == "__main__":
    main()
