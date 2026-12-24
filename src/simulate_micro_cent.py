"""What-if micro Standard Cent (``XAUUSDc``) sizing simulation — pure analysis only.

Does NOT modify ``backtest.py``, ``risk_manager.py``, ``strategy_trend_v2.py``, or
``live_runner.py``. Reuses frozen causal resampling & signal generators to test
whether small micro-Cent balances (``1,000`` / ``2,000`` / ``10,000 USC``) survive
``Frozen v2.0`` with Exness ``XAUUSDc`` constraints (``1 oz/lot``, ``min_lot=0.01``,
``slippage=50 pts/side``, ``max_spread_atr_ratio=0.15``, ``FF=OFF``).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

try:
    from .backtest import H1_MULTIYEAR_PATH, sanitize_spread_causal
    from .data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from .risk_manager import (
        DailyLossGuard,
        EXNESS_XAUUSDC_SPEC,
        calculate_lot_size,
        loss_per_lot,
    )
    from .strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )
except ImportError:
    from backtest import H1_MULTIYEAR_PATH, sanitize_spread_causal
    from data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from risk_manager import (
        DailyLossGuard,
        EXNESS_XAUUSDC_SPEC,
        calculate_lot_size,
        loss_per_lot,
    )
    from strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )

SLIPPAGE_POINTS = 50.0
MAX_SPREAD_ATR_RATIO = 0.15
BUST_RATIO = 0.20  # Bust if equity drops to <= 20% of initial equity
SPEC = EXNESS_XAUUSDC_SPEC


@dataclass(frozen=True)
class ScenarioSpec:
    label: str
    sleeve: str  # "V2A_H4" or "V2B_D1"
    initial_usc: float
    mode: str  # "disciplined" or "fixed_001"
    base_risk_pct: float = 0.005
    asym_short_mult: float = 0.5  # Frozen v2.0: 1.0x Long / 0.5x Short
    hard_cap_risk_pct: float | None = None  # For fixed 0.01 lot mode: skip if single-trade SL risk > cap


def _price_diff_to_usc(diff: float, lots: float) -> float:
    return (diff / SPEC.trade_tick_size) * SPEC.trade_tick_value * lots


def _longest_losing_streak(pnls: list[float]) -> int:
    best = 0
    cur = 0
    for p in pnls:
        if p <= 0.0:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def simulate_scenario(
    df: pd.DataFrame,
    sig_df: pd.DataFrame,
    scenario: ScenarioSpec,
) -> dict[str, Any]:
    h4_params = H4ChandelierParams()
    allowed_hours = set(h4_params.allowed_hours_utc) if scenario.sleeve == "V2A_H4" else set(range(24))
    blocked_hours = set(h4_params.blocked_hours_utc) if scenario.sleeve == "V2A_H4" else set()
    trail_atr_mult = h4_params.trailing_atr_mult if scenario.sleeve == "V2A_H4" else None

    times = pd.to_datetime(df["time"], utc=True)
    opens = df["open"].to_numpy(dtype=float)
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    closes = df["close"].to_numpy(dtype=float)
    spreads = sanitize_spread_causal(df["spread"]).to_numpy(dtype=float)

    sig_arr = sig_df["signal"].to_numpy(dtype=int)
    sl_arr = sig_df["sl_distance"].to_numpy(dtype=float)
    atr_arr = sig_df["atr14"].to_numpy(dtype=float)
    tr_long_arr = sig_df["trail_stop_long"].to_numpy(dtype=float) if "trail_stop_long" in sig_df.columns else None
    tr_short_arr = sig_df["trail_stop_short"].to_numpy(dtype=float) if "trail_stop_short" in sig_df.columns else None

    slip_price = SLIPPAGE_POINTS * SPEC.point
    guard = DailyLossGuard(max_daily_loss_pct=0.020)
    balance = float(scenario.initial_usc)
    peak_eq = balance
    min_eq = balance
    max_dd_pct = 0.0
    bust_floor = balance * BUST_RATIO
    busted = False

    pos: dict[str, Any] | None = None
    pnls: list[float] = []
    trade_eq_pcts: list[float] = []
    skipped_size = 0
    skipped_daily = 0
    skipped_spread = 0

    guard.on_new_bar(times.iloc[0].date(), balance)

    for i in range(1, len(df)):
        t = times.iloc[i]
        o, h, lo, c = opens[i], highs[i], lows[i], closes[i]
        spr_pts = spreads[i]
        spr_price = spr_pts * SPEC.point

        open_unreal = 0.0
        if pos is not None:
            open_unreal = _price_diff_to_usc((o - pos["entry"]) if pos["dir"] == 1 else (pos["entry"] - (o + spr_price)), pos["lots"])
        guard.on_new_bar(t.date(), balance + open_unreal)

        exited = False
        if pos is not None:
            # Ratchet causal trailing stop from bar i-1 before bar i evaluation.
            if pos["dir"] == 1:
                if tr_long_arr is not None and math.isfinite(tr_long_arr[i - 1]):
                    pos["sl"] = max(pos["sl"], float(tr_long_arr[i - 1]))
                if trail_atr_mult is not None and math.isfinite(atr_arr[i - 1]) and atr_arr[i - 1] > 0:
                    pos["sl"] = max(pos["sl"], pos["extreme"] - trail_atr_mult * float(atr_arr[i - 1]))
                if o <= pos["sl"]:
                    exit_p = o - slip_price
                    exited = True
                elif lo <= pos["sl"]:
                    exit_p = pos["sl"] - slip_price
                    exited = True
            else:
                if tr_short_arr is not None and math.isfinite(tr_short_arr[i - 1]):
                    pos["sl"] = min(pos["sl"], float(tr_short_arr[i - 1]))
                if trail_atr_mult is not None and math.isfinite(atr_arr[i - 1]) and atr_arr[i - 1] > 0:
                    pos["sl"] = min(pos["sl"], pos["extreme"] + trail_atr_mult * float(atr_arr[i - 1]))
                ask_o, ask_h = o + spr_price, h + spr_price
                if ask_o >= pos["sl"]:
                    exit_p = ask_o + slip_price
                    exited = True
                elif ask_h >= pos["sl"]:
                    exit_p = pos["sl"] + slip_price
                    exited = True

            if exited:
                pnl = _price_diff_to_usc((exit_p - pos["entry"]) if pos["dir"] == 1 else (pos["entry"] - exit_p), pos["lots"])
                eq_pct = (pnl / pos["eq_at_entry"]) * 100.0 if pos["eq_at_entry"] > 0 else 0.0
                balance += pnl
                pnls.append(pnl)
                trade_eq_pcts.append(eq_pct)
                pos = None
                guard.check_equity(balance)
            else:
                pos["extreme"] = max(pos["extreme"], h) if pos["dir"] == 1 else min(pos["extreme"], lo)

        prev_sig = int(sig_arr[i - 1])
        if pos is None and not exited and not busted and prev_sig != 0:
            hr = int(t.hour)
            if hr in allowed_hours and hr not in blocked_hours:
                prev_atr = float(atr_arr[i - 1])
                sl_dist = float(sl_arr[i - 1])
                if not math.isfinite(prev_atr) or prev_atr <= 0 or (spr_price / prev_atr) > MAX_SPREAD_ATR_RATIO:
                    skipped_spread += 1
                elif not guard.can_open_new_trade(balance):
                    skipped_daily += 1
                elif not (math.isfinite(sl_dist) and sl_dist > 0):
                    skipped_size += 1
                else:
                    lots = 0.0
                    if scenario.mode == "disciplined":
                        eff_risk = scenario.base_risk_pct * (1.0 if prev_sig == 1 else scenario.asym_short_mult)
                        lots = calculate_lot_size(balance, sl_dist, SPEC, risk_per_trade_pct=eff_risk)
                    else:
                        risk_001 = loss_per_lot(sl_dist, SPEC) * 0.01
                        if scenario.hard_cap_risk_pct is not None and (risk_001 / balance) > scenario.hard_cap_risk_pct:
                            lots = 0.0
                        else:
                            lots = 0.01

                    if lots <= 0.0:
                        skipped_size += 1
                    else:
                        if prev_sig == 1:
                            ref = o + spr_price
                            sl_p = ref - sl_dist
                            entry_p = ref + slip_price
                        else:
                            ref = o
                            sl_p = ref + sl_dist
                            entry_p = ref - slip_price
                        pos = {
                            "dir": prev_sig,
                            "lots": lots,
                            "entry": entry_p,
                            "sl": sl_p,
                            "extreme": entry_p,
                            "eq_at_entry": balance,
                        }

        close_unreal = 0.0
        if pos is not None:
            close_unreal = _price_diff_to_usc((c - pos["entry"]) if pos["dir"] == 1 else (pos["entry"] - (c + spr_price)), pos["lots"])
        eq_now = balance + close_unreal
        peak_eq = max(peak_eq, eq_now)
        min_eq = min(min_eq, eq_now)
        if peak_eq > 0:
            max_dd_pct = max(max_dd_pct, ((peak_eq - eq_now) / peak_eq) * 100.0)
        if eq_now <= bust_floor:
            busted = True
            if pos is not None:
                exit_p = (c - slip_price) if pos["dir"] == 1 else (c + spr_price + slip_price)
                pnl = _price_diff_to_usc((exit_p - pos["entry"]) if pos["dir"] == 1 else (pos["entry"] - exit_p), pos["lots"])
                eq_pct = (pnl / pos["eq_at_entry"]) * 100.0 if pos["eq_at_entry"] > 0 else 0.0
                balance += pnl
                pnls.append(pnl)
                trade_eq_pcts.append(eq_pct)
                pos = None

    final_eq = balance + (
        _price_diff_to_usc((closes[-1] - pos["entry"]) if pos["dir"] == 1 else (pos["entry"] - (closes[-1] + spreads[-1] * SPEC.point)), pos["lots"])
        if pos is not None
        else 0.0
    )
    executed = len(pnls)
    total_eligible = executed + skipped_size + skipped_daily + skipped_spread
    skip_pct = ((skipped_size) / total_eligible * 100.0) if total_eligible > 0 else 0.0
    return {
        "scenario": scenario.label,
        "sleeve": scenario.sleeve,
        "initial_usc": scenario.initial_usc,
        "final_usc": round(final_eq, 1),
        "ret_pct": round(((final_eq / scenario.initial_usc) - 1.0) * 100.0, 2),
        "max_dd_pct": round(max_dd_pct, 2),
        "lose_streak": _longest_losing_streak(pnls),
        "worst_trade_pct": round(min(trade_eq_pcts), 2) if trade_eq_pcts else 0.0,
        "executed": executed,
        "skipped_size": skipped_size,
        "skipped_daily": skipped_daily,
        "skip_size_pct": round(skip_pct, 1),
        "status": "BUST" if (busted or final_eq <= bust_floor or min_eq <= bust_floor) else "SURVIVED",
    }


def _load_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    df_h1 = pd.read_csv(H1_MULTIYEAR_PATH)
    df_h1["time"] = pd.to_datetime(df_h1["time"], utc=True)
    df_h1 = df_h1.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)

    df_h4 = resample_ohlcv_causal(df_h1, "4h")
    df_d1 = resample_ohlcv_causal(df_h1, "1D", d1_session_offset_hours=DEFAULT_D1_SESSION_OFFSET_HOURS)
    sig_h4 = generate_h4_chandelier_signals(df_h4, H4ChandelierParams())
    sig_d1 = generate_d1_turtle_s1_signals(df_d1, D1TurtleParams())
    return df_h4, sig_h4, df_d1, sig_d1


def main() -> None:
    df_h4, sig_h4, df_d1, sig_d1 = _load_data()

    scenarios = [
        ScenarioSpec("1k USC ($10) | H4 | 0.5% disp.", "V2A_H4", 1_000.0, "disciplined", base_risk_pct=0.005),
        ScenarioSpec("1k USC ($10) | D1 | 0.5% disp.", "V2B_D1", 1_000.0, "disciplined", base_risk_pct=0.005),
        ScenarioSpec("1k USC ($10) | H4 | fix 0.01 (no cap)", "V2A_H4", 1_000.0, "fixed_001", hard_cap_risk_pct=None),
        ScenarioSpec("1k USC ($10) | H4 | fix 0.01 (cap 6%)", "V2A_H4", 1_000.0, "fixed_001", hard_cap_risk_pct=0.06),
        ScenarioSpec("2k USC ($20) | H4 | fix 0.01 (no cap)", "V2A_H4", 2_000.0, "fixed_001", hard_cap_risk_pct=None),
        ScenarioSpec("2k USC ($20) | H4 | fix 0.01 (cap 3%)", "V2A_H4", 2_000.0, "fixed_001", hard_cap_risk_pct=0.03),
        ScenarioSpec("10k USC ($100) | H4 | 1.0% risk", "V2A_H4", 10_000.0, "disciplined", base_risk_pct=0.010),
    ]

    periods = [
        ("2018-2023 (IS)", pd.Timestamp("2018-01-01T00:00:00+00:00"), pd.Timestamp("2023-12-31T23:59:59+00:00")),
        ("2024-2026 (Holdout)", pd.Timestamp("2024-01-05T00:00:00+00:00"), pd.Timestamp("2026-12-24T23:59:59+00:00")),
        ("2018-2026 (9 Tahun)", pd.Timestamp("2018-01-01T00:00:00+00:00"), pd.Timestamp("2026-12-24T23:59:59+00:00")),
    ]

    print("=== SIMULASI WHAT-IF MICRO STANDARD CENT (XAUUSDc: 1 oz/lot, min_lot=0.01, slip=50 pts/sisi, Asym 1.0L/0.5S) ===")
    header = f"{'Skenario':<39} {'Final(USC)':>10} {'Ret%':>8} {'MaxDD%':>7} {'LStrk':>5} {'Worst%':>8} {'Exec/Skip(Sz%)':>16} {'Status':>9}"
    for pname, start_ts, end_ts in periods:
        print(f"\n--- PERIODE: {pname} ---")
        print(header)
        print("-" * len(header))
        for sc in scenarios:
            base_df = df_h4 if sc.sleeve == "V2A_H4" else df_d1
            base_sig = sig_h4 if sc.sleeve == "V2A_H4" else sig_d1
            m = (base_df["time"] >= start_ts) & (base_df["time"] <= end_ts)
            r = simulate_scenario(base_df.loc[m].reset_index(drop=True), base_sig.loc[m].reset_index(drop=True), sc)
            ex_sk = f"{r['executed']}/{r['skipped_size']} ({r['skip_size_pct']:.0f}%)"
            print(
                f"{r['scenario']:<39} {r['final_usc']:>10,.1f} {r['ret_pct']:>+7.2f}% {r['max_dd_pct']:>6.2f}% "
                f"{r['lose_streak']:>5d} {r['worst_trade_pct']:>+7.2f}% {ex_sk:>16} {r['status']:>9}"
            )


if __name__ == "__main__":
    main()
