"""Real-time Frozen v2.0 runner for MT5 Demo forward testing (shadow & demo-live).

Safety guarantees:
- Defaults to ``--mode shadow`` (100% read-only MT5 — safe when Algo Trading is off).
- Always enforces ``TRADING_MODE == "DEMO"`` and
  ``account_info().trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO`` (fail-closed).
- ``--mode demo-live`` additionally requires explicit ``--confirm-demo-orders`` flag.
- Uses separate magic numbers (``202604`` for ``V2A_H4``, ``202601`` for ``V2B_D1``),
  mandatory Stop Loss on every order, anti-duplicate checks (DB + MT5 broker),
  daily loss circuit breaker (``2.0%``), and persistent kill switch (``10.0%`` DD).
- Never prints or stores ``MT5_PASSWORD``.
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from .data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from .mt5_client import (
        ENV_PATH,
        _connect_and_verify_demo,
        _ensure_demo_account,
        _mask_login,
        _normalize_rates_df,
        load_config,
    )
    from .risk_manager import DailyLossGuard, SymbolSpec, calculate_lot_size
    from .state_store import DEFAULT_DB_PATH, StateStore
    from .strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )
    from .telegram_notifier import TelegramNotifier, scrub_secret
except ImportError:
    from data_utils import DEFAULT_D1_SESSION_OFFSET_HOURS, resample_ohlcv_causal
    from mt5_client import (
        ENV_PATH,
        _connect_and_verify_demo,
        _ensure_demo_account,
        _mask_login,
        _normalize_rates_df,
        load_config,
    )
    from risk_manager import DailyLossGuard, SymbolSpec, calculate_lot_size
    from state_store import DEFAULT_DB_PATH, StateStore
    from strategy_trend_v2 import (
        D1TurtleParams,
        H4ChandelierParams,
        generate_d1_turtle_s1_signals,
        generate_h4_chandelier_signals,
    )
    from telegram_notifier import TelegramNotifier, scrub_secret

STRATEGY_VERSION = "Frozen v2.0"
FREEZE_COMMIT = "4b57366"

SLEEVE_H4 = "V2A_H4"
SLEEVE_D1 = "V2B_D1"
MAGIC_V2A_H4 = 202604
MAGIC_V2B_D1 = 202601

BASE_RISK_PCT = 0.005          # 0.5% per sleeve in Frozen v2.0
PORTFOLIO_SLEEVE_SHARE = 0.5   # Combined 50/50 -> effective 0.25% LONG / 0.125% SHORT on single account equity
LONG_WEIGHT = 1.0
SHORT_WEIGHT = 0.5
MAX_DAILY_LOSS_PCT = 0.020
MAX_KILL_SWITCH_DD_PCT = 0.100
MAX_SPREAD_ATR_RATIO = 0.15
SHADOW_SLIPPAGE_POINTS = 50.0
DEFAULT_SHADOW_EQUITY = 50_000.0
H1_WARMUP_BARS = 8_000
H1_FALLBACK_COUNTS = (8_000, 5_000, 3_000, 1_500)


@dataclass
class MarketSnapshot:
    """Point-in-time market and Demo account snapshot passed to ``LiveCycleEngine``."""

    now_utc: datetime
    symbol: str
    server: str
    login_masked: str
    account_currency: str
    account_balance: float
    account_equity: float
    spec: SymbolSpec
    swap_long: float
    swap_short: float
    swap_mode: int
    swap_rollover3days: int
    trade_stops_level: int
    bid: float
    ask: float
    spread_points: float
    df_h1_closed: pd.DataFrame
    terminal_trade_allowed: bool = False


def filter_completed_buckets(
    df_resampled: pd.DataFrame,
    timeframe: str,
    now_utc: datetime,
    d1_session_offset_hours: int = DEFAULT_D1_SESSION_OFFSET_HOURS,
) -> pd.DataFrame:
    """Drop only the currently-forming bucket relative to ``now_utc``."""
    if df_resampled.empty:
        return df_resampled.copy()
    now_ts = pd.Timestamp(now_utc)
    if now_ts.tzinfo is None:
        now_ts = now_ts.tz_localize("UTC")
    else:
        now_ts = now_ts.tz_convert("UTC")

    if timeframe == "4h":
        current_bucket = now_ts.floor("4h")
    elif timeframe == "1D":
        current_bucket = (now_ts + pd.Timedelta(hours=d1_session_offset_hours)).floor("1D")
    else:
        raise ValueError(f"Timeframe tidak didukung: {timeframe!r}")

    return df_resampled.loc[df_resampled["time"] < current_bucket].reset_index(drop=True)


def estimate_daily_swap_money(
    direction: str,
    lots: float,
    swap_long: float,
    swap_short: float,
    swap_mode: int,
    rollover_3days: int,
    rollover_date: date,
    spec: SymbolSpec,
) -> float:
    """Estimate overnight swap for one NY-rollover date from MT5 ``symbol_info`` fields."""
    if swap_long == 0.0 and swap_short == 0.0:
        return 0.0
    raw = float(swap_long) if direction == "LONG" else float(swap_short)
    # MT5 rollover3days: 0=Sun, 1=Mon, ..., 6=Sat. Python weekday(): 0=Mon, ..., 6=Sun.
    mt5_dow = (rollover_date.weekday() + 1) % 7
    mult = 3.0 if mt5_dow == int(rollover_3days) else 1.0

    if int(swap_mode) == 1:
        # SYMBOL_SWAP_MODE_POINTS
        value_per_point = (spec.point / spec.trade_tick_size) * spec.trade_tick_value
        return raw * value_per_point * lots * mult
    if int(swap_mode) in (2, 3):
        # Currency per lot modes (base / margin / deposit currency approximation)
        return raw * lots * mult
    return 0.0


def _price_diff_to_money(price_diff: float, lots: float, spec: SymbolSpec) -> float:
    return (price_diff / spec.trade_tick_size) * spec.trade_tick_value * lots


def _session_date_str(dt_utc: datetime, offset_hours: int = DEFAULT_D1_SESSION_OFFSET_HOURS) -> str:
    ts = pd.Timestamp(dt_utc)
    if ts.tzinfo is None:
        ts = ts.tz_localize("UTC")
    else:
        ts = ts.tz_convert("UTC")
    return (ts + pd.Timedelta(hours=offset_hours)).floor("1D").strftime("%Y-%m-%d")


class MT5DemoAdapter:
    """Thin MetaTrader 5 adapter enforcing fail-closed Demo checks."""

    def __init__(self, env_path: Path = ENV_PATH) -> None:
        import MetaTrader5 as mt5

        self.mt5 = mt5
        self.env_path = env_path
        self.config = load_config(env_path)
        self._connected = False

    def connect(self) -> Any:
        account_info = _connect_and_verify_demo(self.config)
        self._connected = True
        return account_info

    def shutdown(self) -> None:
        if self._connected:
            self.mt5.shutdown()
            self._connected = False

    def fetch_snapshot(self) -> MarketSnapshot:
        mt5 = self.mt5
        account_info = mt5.account_info()
        _ensure_demo_account(account_info, self.config)

        symbol = self.config.symbol
        if not mt5.symbol_select(symbol, True):
            raise RuntimeError(f"mt5.symbol_select('{symbol}', True) gagal: {mt5.last_error()}")

        info = mt5.symbol_info(symbol)
        if info is None:
            raise RuntimeError(f"mt5.symbol_info('{symbol}') mengembalikan None: {mt5.last_error()}")

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            raise RuntimeError(f"mt5.symbol_info_tick('{symbol}') mengembalikan None: {mt5.last_error()}")

        rates = None
        for count in H1_FALLBACK_COUNTS:
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_H1, 1, count)
            if rates is not None and len(rates) > 0:
                break
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"Gagal menarik bar H1 tertutup dari MT5: {mt5.last_error()}")

        df_h1 = _normalize_rates_df(rates)
        term = mt5.terminal_info()
        spec = SymbolSpec(
            symbol=symbol,
            point=float(info.point),
            trade_tick_value=float(info.trade_tick_value),
            trade_tick_size=float(info.trade_tick_size),
            volume_min=float(info.volume_min),
            volume_step=float(info.volume_step),
            volume_max=float(info.volume_max),
            trade_contract_size=float(info.trade_contract_size),
            currency_profit=str(info.currency_profit),
            digits=int(info.digits),
        )
        spread_pts = ((float(tick.ask) - float(tick.bid)) / spec.point) if spec.point > 0 else float(info.spread)
        return MarketSnapshot(
            now_utc=datetime.now(timezone.utc),
            symbol=symbol,
            server=str(account_info.server),
            login_masked=_mask_login(int(account_info.login)),
            account_currency=str(account_info.currency),
            account_balance=float(account_info.balance),
            account_equity=float(account_info.equity),
            spec=spec,
            swap_long=float(getattr(info, "swap_long", 0.0)),
            swap_short=float(getattr(info, "swap_short", 0.0)),
            swap_mode=int(getattr(info, "swap_mode", 0)),
            swap_rollover3days=int(getattr(info, "swap_rollover3days", 3)),
            trade_stops_level=int(getattr(info, "trade_stops_level", 0)),
            bid=float(tick.bid),
            ask=float(tick.ask),
            spread_points=round(spread_pts, 2),
            df_h1_closed=df_h1,
            terminal_trade_allowed=bool(getattr(term, "trade_allowed", False)) if term else False,
        )

    def get_open_positions_by_magic(self, symbol: str, magic: int) -> list[Any]:
        mt5 = self.mt5
        pos = mt5.positions_get(symbol=symbol)
        if not pos:
            return []
        return [p for p in pos if int(p.magic) == int(magic)]

    def _pick_filling_mode(self, symbol: str) -> int:
        mt5 = self.mt5
        info = mt5.symbol_info(symbol)
        fm = int(getattr(info, "filling_mode", 0)) if info else 0
        if fm & 1:
            return mt5.ORDER_FILLING_FOK
        if fm & 2:
            return mt5.ORDER_FILLING_IOC
        return mt5.ORDER_FILLING_RETURN

    def send_market_order(
        self,
        symbol: str,
        direction: str,
        lots: float,
        sl_price: float,
        magic: int,
        comment: str,
    ) -> dict[str, Any]:
        mt5 = self.mt5
        _ensure_demo_account(mt5.account_info(), self.config)
        term = mt5.terminal_info()
        if not (term and getattr(term, "trade_allowed", False)):
            raise RuntimeError("MT5 Algo Trading dimatikan di terminal. Aktifkan untuk mode demo-live.")
        if sl_price <= 0 or not math.isfinite(sl_price):
            raise ValueError("Stop Loss wajib valid dan > 0 sebelum mengirim order Demo.")

        info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol)
        if info is None or tick is None:
            raise RuntimeError(f"Gagal membaca symbol/tick '{symbol}': {mt5.last_error()}")

        order_type = mt5.ORDER_TYPE_BUY if direction == "LONG" else mt5.ORDER_TYPE_SELL
        price = float(tick.ask) if direction == "LONG" else float(tick.bid)
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": float(lots),
            "type": order_type,
            "price": price,
            "sl": round(float(sl_price), int(info.digits)),
            "deviation": 50,
            "magic": int(magic),
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._pick_filling_mode(symbol),
        }
        res = mt5.order_send(request)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            raise RuntimeError(f"order_send Demo gagal: retcode={getattr(res, 'retcode', None)}, comment={getattr(res, 'comment', None)}")
        return {"ticket": int(res.order), "price": float(res.price), "volume": float(res.volume)}

    def modify_position_sl(self, symbol: str, ticket: int, new_sl: float, magic: int) -> bool:
        mt5 = self.mt5
        _ensure_demo_account(mt5.account_info(), self.config)
        info = mt5.symbol_info(symbol)
        if info is None or new_sl <= 0:
            return False
        req = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": symbol,
            "position": int(ticket),
            "sl": round(float(new_sl), int(info.digits)),
            "magic": int(magic),
        }
        res = mt5.order_send(req)
        return bool(res is not None and res.retcode == mt5.TRADE_RETCODE_DONE)

    def fetch_closed_deal_for_position(self, ticket: int) -> dict[str, Any] | None:
        mt5 = self.mt5
        deals = mt5.history_deals_get(position=int(ticket))
        if not deals:
            return None
        exit_deals = [d for d in deals if int(d.entry) in (mt5.DEAL_ENTRY_OUT, mt5.DEAL_ENTRY_OUT_BY)]
        if not exit_deals:
            return None
        last = exit_deals[-1]
        total_profit = sum(float(d.profit) for d in deals)
        total_swap = sum(float(d.swap) for d in deals)
        total_comm = sum(float(d.commission) for d in deals)
        return {
            "exit_time_utc": pd.to_datetime(int(last.time), unit="s", utc=True).isoformat(),
            "exit_price": float(last.price),
            "pnl_money": total_profit + total_swap + total_comm,
            "swap_money": total_swap,
        }


class LiveCycleEngine:
    """Testable Frozen v2.0 cycle engine shared by shadow and demo-live execution."""

    def __init__(
        self,
        store: StateStore,
        run_id: str,
        mode: str = "SHADOW",
        symbol: str = "XAUUSDm",
        initial_equity: float = DEFAULT_SHADOW_EQUITY,
        slippage_points: float = SHADOW_SLIPPAGE_POINTS,
        max_daily_loss_pct: float = MAX_DAILY_LOSS_PCT,
        kill_switch_dd_pct: float = MAX_KILL_SWITCH_DD_PCT,
        base_risk_pct: float = BASE_RISK_PCT,
        max_spread_atr_ratio: float = MAX_SPREAD_ATR_RATIO,
        demo_adapter: Any | None = None,
        swap_free_override: bool = False,
        notifier: TelegramNotifier | None = None,
    ) -> None:
        self.store = store
        self.run_id = run_id
        self.mode = mode.upper()
        self.symbol = symbol
        self.initial_equity = float(initial_equity)
        self.slippage_points = float(slippage_points)
        self.max_daily_loss_pct = float(max_daily_loss_pct)
        self.kill_switch_dd_pct = float(kill_switch_dd_pct)
        self.base_risk_pct = float(base_risk_pct)
        self.max_spread_atr_ratio = float(max_spread_atr_ratio)
        self.demo_adapter = demo_adapter
        self.swap_free_override = bool(swap_free_override)
        self.notifier = notifier
        self.daily_guard = DailyLossGuard(max_daily_loss_pct=self.max_daily_loss_pct)

    def _post_exit_equity_and_roi(self, snapshot: MarketSnapshot) -> tuple[float, float]:
        run = self.store.get_latest_run(self.run_id)
        if run is None:
            return snapshot.account_equity, 0.0
        init_eq = float(run["initial_equity"])
        if self.mode == "DEMO_LIVE":
            eq = float(snapshot.account_equity)
        else:
            _, eq, _, _ = self._compute_shadow_equity(run)
        roi = ((eq / init_eq) - 1.0) * 100.0 if init_eq > 0 else 0.0
        return eq, roi

    def _emit_exit_alert(
        self,
        *,
        snapshot: MarketSnapshot,
        sleeve: str,
        direction: str,
        exit_reason: str,
        exit_price: float,
        pnl_money: float,
        r_multiple: float,
        swap_money: float,
    ) -> None:
        if self.notifier is None:
            return
        eq, roi = self._post_exit_equity_and_roi(snapshot)
        self.notifier.notify_exit(
            mode=self.mode,
            sleeve=sleeve,
            direction=direction,
            exit_reason=exit_reason,
            exit_price=exit_price,
            pnl_money=pnl_money,
            r_multiple=r_multiple,
            swap_money=swap_money,
            equity=eq,
            roi_pct=roi,
            symbol=snapshot.symbol,
        )

    def _compute_shadow_equity(self, run: dict[str, Any]) -> tuple[float, float, float, float]:
        totals = self.store.get_realized_totals(self.run_id)
        balance = float(run["initial_equity"]) + totals["pnl_money"]
        open_pos = self.store.get_open_positions(self.run_id)
        unreal = sum(float(p["unrealized_pnl_money"]) for p in open_pos)
        swap_open = sum(float(p["swap_accrued_money"]) for p in open_pos)
        equity = balance + unreal + swap_open
        return balance, equity, unreal, swap_open

    def _update_open_position(
        self,
        snapshot: MarketSnapshot,
        sleeve: str,
        magic: int,
        df_closed: pd.DataFrame,
        sig_df: pd.DataFrame,
        current_sess: str,
    ) -> None:
        pos = self.store.get_open_position(self.run_id, sleeve)
        if pos is None:
            return

        direction = str(pos["direction"])
        entry_price = float(pos["entry_price"])
        lots = float(pos["lot"])
        sl_price = float(pos["sl_price"])
        extreme_price = float(pos["extreme_price"])
        swap_accrued = float(pos["swap_accrued_money"])
        last_swap_date = str(pos["last_swap_date_utc"] or current_sess)
        init_risk = float(pos["initial_risk_money"])

        # Handle Demo-live broker closure sync first.
        if self.mode == "DEMO_LIVE" and self.demo_adapter is not None and pos["ticket"] is not None:
            broker_open = self.demo_adapter.get_open_positions_by_magic(snapshot.symbol, magic)
            if not broker_open:
                deal = self.demo_adapter.fetch_closed_deal_for_position(int(pos["ticket"]))
                exit_time = deal["exit_time_utc"] if deal else snapshot.now_utc.isoformat()
                exit_price = float(deal["exit_price"]) if deal else (snapshot.bid if direction == "LONG" else snapshot.ask)
                pnl_money = float(deal["pnl_money"]) if deal else 0.0
                swap_money = float(deal["swap_money"]) if deal else swap_accrued
                r_mult = pnl_money / init_risk if init_risk > 0 else 0.0
                self.store.close_position_and_record_trade(
                    position_id=int(pos["position_id"]),
                    exit_time_utc=exit_time,
                    exit_price=exit_price,
                    exit_reason="BROKER_CLOSE",
                    pnl_money=pnl_money,
                    r_multiple=r_mult,
                    spread_points=snapshot.spread_points,
                    slippage_points=0.0,
                    swap_money=swap_money,
                    trailing_sl=sl_price,
                )
                self.store.log_event(
                    self.run_id, "EXIT", f"{sleeve} {direction} ditutup di MT5 Demo (PnL={pnl_money:+.2f}, R={r_mult:+.3f})",
                    sleeve=sleeve, payload={"exit_price": exit_price, "pnl_money": pnl_money},
                )
                self._emit_exit_alert(
                    snapshot=snapshot, sleeve=sleeve, direction=direction,
                    exit_reason="BROKER_CLOSE", exit_price=exit_price,
                    pnl_money=pnl_money, r_multiple=r_mult, swap_money=swap_money,
                )
                return

        # Daily rollover swap accrual (shadow simulation — idempotent per NY session date).
        if self.mode == "SHADOW" and last_swap_date != current_sess:
            if self.swap_free_override:
                daily_swap = 0.0
            else:
                daily_swap = estimate_daily_swap_money(
                    direction=direction,
                    lots=lots,
                    swap_long=snapshot.swap_long,
                    swap_short=snapshot.swap_short,
                    swap_mode=snapshot.swap_mode,
                    rollover_3days=snapshot.swap_rollover3days,
                    rollover_date=snapshot.now_utc.date(),
                    spec=snapshot.spec,
                )
            swap_accrued += daily_swap
            last_swap_date = current_sess

        # Update causal extreme & monotonic trailing stop from latest closed bar.
        if not df_closed.empty and not sig_df.empty:
            last_high = float(df_closed["high"].iloc[-1])
            last_low = float(df_closed["low"].iloc[-1])
            last_atr = float(sig_df["atr14"].iloc[-1]) if "atr14" in sig_df.columns else math.nan
            if direction == "LONG":
                extreme_price = max(extreme_price, last_high)
            else:
                extreme_price = min(extreme_price, last_low)

            cand_sl = sl_price
            if sleeve == SLEEVE_H4 and math.isfinite(last_atr) and last_atr > 0:
                params_h4 = H4ChandelierParams()
                cand_sl = (
                    extreme_price - params_h4.trailing_atr_mult * last_atr
                    if direction == "LONG"
                    else extreme_price + params_h4.trailing_atr_mult * last_atr
                )
            elif sleeve == SLEEVE_D1:
                col = "trail_stop_long" if direction == "LONG" else "trail_stop_short"
                if col in sig_df.columns:
                    val = float(sig_df[col].iloc[-1])
                    if math.isfinite(val):
                        cand_sl = val

            new_sl = max(sl_price, cand_sl) if direction == "LONG" else min(sl_price, cand_sl)
            if abs(new_sl - sl_price) > 1e-6:
                min_stop_dist = float(snapshot.trade_stops_level) * snapshot.spec.point
                can_modify = (
                    (direction == "LONG" and (snapshot.bid - new_sl) > min_stop_dist)
                    or (direction == "SHORT" and (new_sl - snapshot.ask) > min_stop_dist)
                )
                if self.mode == "DEMO_LIVE" and self.demo_adapter is not None and pos["ticket"] is not None:
                    if can_modify and self.demo_adapter.modify_position_sl(snapshot.symbol, int(pos["ticket"]), new_sl, magic):
                        old_sl = sl_price
                        sl_price = new_sl
                        self.store.log_event(
                            self.run_id, "TRAIL_UPDATE", f"{sleeve} {direction} SL diperbarui -> {new_sl:.3f}",
                            sleeve=sleeve, payload={"ticket": pos["ticket"], "old_sl": old_sl, "new_sl": new_sl},
                        )
                        if self.notifier is not None:
                            self.notifier.notify_trail_update(
                                mode=self.mode, sleeve=sleeve, direction=direction,
                                old_sl=old_sl, new_sl=new_sl, symbol=snapshot.symbol,
                            )
                else:
                    old_sl = sl_price
                    sl_price = new_sl
                    self.store.log_event(
                        self.run_id, "TRAIL_UPDATE", f"{sleeve} {direction} trail ratchet -> {new_sl:.3f}",
                        sleeve=sleeve, payload={"old_sl": old_sl, "new_sl": new_sl},
                    )
                    if self.notifier is not None:
                        self.notifier.notify_trail_update(
                            mode=self.mode, sleeve=sleeve, direction=direction,
                            old_sl=old_sl, new_sl=new_sl, symbol=snapshot.symbol,
                        )

        # Compute mark-to-market unrealized PnL & check shadow SL exit on actual Bid/Ask.
        if self.mode == "DEMO_LIVE" and self.demo_adapter is not None and pos["ticket"] is not None:
            broker_open = self.demo_adapter.get_open_positions_by_magic(snapshot.symbol, magic)
            if broker_open:
                unreal = float(broker_open[0].profit)
                swap_accrued = float(broker_open[0].swap)
            else:
                unreal = 0.0
        else:
            slip_price = self.slippage_points * snapshot.spec.point
            if direction == "LONG":
                unreal = _price_diff_to_money(snapshot.bid - entry_price, lots, snapshot.spec)
                if snapshot.bid <= sl_price:
                    exit_price = snapshot.bid - slip_price
                    pnl_money = _price_diff_to_money(exit_price - entry_price, lots, snapshot.spec) + swap_accrued
                    reason = "TRAIL_SL" if sl_price > float(pos["initial_sl"]) + 1e-6 else "SL"
                    r_mult = pnl_money / init_risk if init_risk > 0 else 0.0
                    self.store.close_position_and_record_trade(
                        position_id=int(pos["position_id"]),
                        exit_time_utc=snapshot.now_utc.isoformat(),
                        exit_price=exit_price,
                        exit_reason=reason,
                        pnl_money=pnl_money,
                        r_multiple=r_mult,
                        spread_points=snapshot.spread_points,
                        slippage_points=self.slippage_points,
                        swap_money=swap_accrued,
                        trailing_sl=sl_price,
                    )
                    self.store.log_event(
                        self.run_id, "EXIT", f"{sleeve} {direction} {reason} @ {exit_price:.3f} (PnL={pnl_money:+.2f}, R={r_mult:+.3f})",
                        sleeve=sleeve, payload={"exit_price": exit_price, "pnl_money": pnl_money, "r_multiple": r_mult},
                    )
                    self._emit_exit_alert(
                        snapshot=snapshot, sleeve=sleeve, direction=direction,
                        exit_reason=reason, exit_price=exit_price,
                        pnl_money=pnl_money, r_multiple=r_mult, swap_money=swap_accrued,
                    )
                    return
            else:
                unreal = _price_diff_to_money(entry_price - snapshot.ask, lots, snapshot.spec)
                if snapshot.ask >= sl_price:
                    exit_price = snapshot.ask + slip_price
                    pnl_money = _price_diff_to_money(entry_price - exit_price, lots, snapshot.spec) + swap_accrued
                    reason = "TRAIL_SL" if sl_price < float(pos["initial_sl"]) - 1e-6 else "SL"
                    r_mult = pnl_money / init_risk if init_risk > 0 else 0.0
                    self.store.close_position_and_record_trade(
                        position_id=int(pos["position_id"]),
                        exit_time_utc=snapshot.now_utc.isoformat(),
                        exit_price=exit_price,
                        exit_reason=reason,
                        pnl_money=pnl_money,
                        r_multiple=r_mult,
                        spread_points=snapshot.spread_points,
                        slippage_points=self.slippage_points,
                        swap_money=swap_accrued,
                        trailing_sl=sl_price,
                    )
                    self.store.log_event(
                        self.run_id, "EXIT", f"{sleeve} {direction} {reason} @ {exit_price:.3f} (PnL={pnl_money:+.2f}, R={r_mult:+.3f})",
                        sleeve=sleeve, payload={"exit_price": exit_price, "pnl_money": pnl_money, "r_multiple": r_mult},
                    )
                    self._emit_exit_alert(
                        snapshot=snapshot, sleeve=sleeve, direction=direction,
                        exit_reason=reason, exit_price=exit_price,
                        pnl_money=pnl_money, r_multiple=r_mult, swap_money=swap_accrued,
                    )
                    return

        self.store.update_position_state(
            position_id=int(pos["position_id"]),
            sl_price=sl_price,
            trailing_sl=sl_price,
            extreme_price=extreme_price,
            swap_accrued_money=swap_accrued,
            unrealized_pnl_money=unreal,
            last_swap_date_utc=last_swap_date,
        )

    def _evaluate_new_bar(
        self,
        snapshot: MarketSnapshot,
        sleeve: str,
        magic: int,
        df_closed: pd.DataFrame,
        sig_df: pd.DataFrame,
        current_equity: float,
        kill_switch_active: bool,
        current_sess: str,
    ) -> tuple[float | None, bool]:
        if df_closed.empty or sig_df.empty:
            return None, False
        last_bar_ts = pd.Timestamp(df_closed["time"].iloc[-1])
        bar_iso = last_bar_ts.isoformat()
        last_atr = float(sig_df["atr14"].iloc[-1]) if "atr14" in sig_df.columns else math.nan
        spr_price = snapshot.spread_points * snapshot.spec.point
        spr_atr = (spr_price / last_atr) if (math.isfinite(last_atr) and last_atr > 0) else None

        if self.store.is_bar_processed(self.run_id, sleeve, bar_iso):
            return spr_atr, False

        self.store.mark_bar_processed(self.run_id, sleeve, bar_iso)
        sig = int(sig_df["signal"].iloc[-1])
        sl_dist = float(sig_df["sl_distance"].iloc[-1])
        self.store.log_event(
            self.run_id, "BAR_CHECK",
            f"{sleeve} bar tertutup baru {bar_iso} | signal={sig} | spr/ATR={f'{spr_atr:.4f}' if spr_atr is not None else 'n/a'}",
            sleeve=sleeve, bar_time_utc=bar_iso,
        )
        if sig == 0:
            return spr_atr, True

        direction = "LONG" if sig == 1 else "SHORT"
        weight = LONG_WEIGHT if sig == 1 else SHORT_WEIGHT
        self.store.log_event(
            self.run_id, "SIGNAL",
            f"{sleeve} sinyal {direction} (weight={weight}x) pada bar {bar_iso}",
            sleeve=sleeve, bar_time_utc=bar_iso,
        )

        # Anti-duplicate check (DB + broker in demo-live).
        if self.store.get_open_position(self.run_id, sleeve) is not None:
            self.store.log_event(
                self.run_id, "SKIP_DUPLICATE", f"{sleeve} sudah memiliki posisi terbuka.",
                level="WARN", sleeve=sleeve, bar_time_utc=bar_iso,
            )
            return spr_atr, True
        if self.mode == "DEMO_LIVE" and self.demo_adapter is not None:
            if self.demo_adapter.get_open_positions_by_magic(snapshot.symbol, magic):
                self.store.log_event(
                    self.run_id, "SKIP_DUPLICATE", f"{sleeve} memiliki posisi aktif di broker (magic={magic}).",
                    level="WARN", sleeve=sleeve, bar_time_utc=bar_iso,
                )
                return spr_atr, True

        if kill_switch_active:
            self.store.log_event(
                self.run_id, "SKIP_KILL_SWITCH", f"{sleeve} sinyal diblokir karena Kill Switch aktif.",
                level="WARN", sleeve=sleeve, bar_time_utc=bar_iso,
            )
            return spr_atr, True

        if not self.daily_guard.can_open_new_trade(current_equity):
            msg = f"{sleeve} sinyal diblokir oleh batas rugi harian ({self.max_daily_loss_pct*100:.1f}%)."
            self.store.log_event(
                self.run_id, "SKIP_DAILY_GUARD", msg,
                level="WARN", sleeve=sleeve, bar_time_utc=bar_iso,
            )
            if self.notifier is not None:
                self.notifier.notify_critical_alert(
                    mode=self.mode, alert_type="DAILY_LOSS_GUARD", message=msg, symbol=snapshot.symbol,
                )
            return spr_atr, True

        if spr_atr is None or spr_atr > self.max_spread_atr_ratio:
            self.store.log_event(
                self.run_id, "SKIP_SPREAD",
                f"{sleeve} spread/ATR={spr_atr} melewati batas {self.max_spread_atr_ratio}.",
                level="WARN", sleeve=sleeve, bar_time_utc=bar_iso,
            )
            return spr_atr, True

        effective_risk_pct = self.base_risk_pct * PORTFOLIO_SLEEVE_SHARE * weight
        lots = calculate_lot_size(current_equity, sl_dist, snapshot.spec, risk_per_trade_pct=effective_risk_pct)
        if lots <= 0.0:
            self.store.log_event(
                self.run_id, "SKIP_MIN_LOT",
                f"{sleeve} {direction} dilewati: lot < volume_min ({snapshot.spec.volume_min}) untuk risk {effective_risk_pct*100:.3f}% (SL=${sl_dist:.2f}/oz).",
                level="WARN", sleeve=sleeve, bar_time_utc=bar_iso,
            )
            return spr_atr, True

        slip_price = self.slippage_points * snapshot.spec.point
        if direction == "LONG":
            ref_entry = snapshot.ask
            initial_sl = ref_entry - sl_dist
            fill_price = ref_entry + slip_price
        else:
            ref_entry = snapshot.bid
            initial_sl = ref_entry + sl_dist
            fill_price = ref_entry - slip_price

        ticket: int | None = None
        if self.mode == "DEMO_LIVE" and self.demo_adapter is not None:
            order_res = self.demo_adapter.send_market_order(
                symbol=snapshot.symbol,
                direction=direction,
                lots=lots,
                sl_price=initial_sl,
                magic=magic,
                comment=f"v2_{sleeve}_{direction}",
            )
            ticket = int(order_res["ticket"])
            fill_price = float(order_res["price"])

        init_risk_money = _price_diff_to_money(sl_dist, lots, snapshot.spec)
        pos_id = self.store.insert_position(
            run_id=self.run_id,
            sleeve=sleeve,
            magic=magic,
            direction=direction,
            signal_bar_time_utc=bar_iso,
            entry_time_utc=snapshot.now_utc.isoformat(),
            entry_price=fill_price,
            lot=lots,
            weight=weight,
            initial_sl=initial_sl,
            sl_price=initial_sl,
            trailing_sl=initial_sl,
            extreme_price=fill_price,
            initial_risk_money=init_risk_money,
            entry_spread_points=snapshot.spread_points,
            slippage_points=0.0 if self.mode == "DEMO_LIVE" else self.slippage_points,
            last_swap_date_utc=current_sess,
            ticket=ticket,
        )
        if pos_id is not None:
            self.store.log_event(
                self.run_id, "ENTRY",
                f"{sleeve} {direction} {lots:.2f} lot @ {fill_price:.3f} | SL={initial_sl:.3f} | risk={effective_risk_pct*100:.3f}%",
                sleeve=sleeve, bar_time_utc=bar_iso,
                payload={"lot": lots, "weight": weight, "entry_price": fill_price, "sl": initial_sl, "ticket": ticket},
            )
            if self.notifier is not None:
                self.notifier.notify_entry(
                    mode=self.mode, sleeve=sleeve, direction=direction,
                    entry_price=fill_price, initial_sl=initial_sl, lot=lots,
                    spread_atr=spr_atr, symbol=snapshot.symbol,
                )
        return spr_atr, True

    def step(self, snapshot: MarketSnapshot) -> dict[str, Any]:
        init_eq = snapshot.account_equity if self.mode == "DEMO_LIVE" else self.initial_equity
        run = self.store.get_or_create_run(
            run_id=self.run_id,
            mode=self.mode,
            symbol=snapshot.symbol,
            initial_equity=init_eq,
            strategy_version=STRATEGY_VERSION,
            freeze_commit=FREEZE_COMMIT,
            account_currency=snapshot.account_currency,
        )
        kill_active = bool(run["kill_switch_active"])
        kill_reason = run["kill_switch_reason"]

        df_h4_all = resample_ohlcv_causal(snapshot.df_h1_closed, "4h")
        df_d1_all = resample_ohlcv_causal(snapshot.df_h1_closed, "1D", d1_session_offset_hours=DEFAULT_D1_SESSION_OFFSET_HOURS)
        df_h4 = filter_completed_buckets(df_h4_all, "4h", snapshot.now_utc)
        df_d1 = filter_completed_buckets(df_d1_all, "1D", snapshot.now_utc, DEFAULT_D1_SESSION_OFFSET_HOURS)

        sig_h4 = generate_h4_chandelier_signals(df_h4, H4ChandelierParams()) if not df_h4.empty else pd.DataFrame()
        sig_d1 = generate_d1_turtle_s1_signals(df_d1, D1TurtleParams()) if not df_d1.empty else pd.DataFrame()

        current_sess = _session_date_str(snapshot.now_utc)

        # 1. Update open positions & check exits / trailing stops.
        self._update_open_position(snapshot, SLEEVE_H4, MAGIC_V2A_H4, df_h4, sig_h4, current_sess)
        self._update_open_position(snapshot, SLEEVE_D1, MAGIC_V2B_D1, df_d1, sig_d1, current_sess)

        # 2. Refresh equity & daily guard BEFORE evaluating new entries.
        if self.mode == "DEMO_LIVE":
            balance = snapshot.account_balance
            equity = snapshot.account_equity
            open_pos = self.store.get_open_positions(self.run_id)
            unreal = sum(float(p["unrealized_pnl_money"]) for p in open_pos)
            swap_open = sum(float(p["swap_accrued_money"]) for p in open_pos)
        else:
            balance, equity, unreal, swap_open = self._compute_shadow_equity(run)

        self.daily_guard.on_new_bar(snapshot.now_utc.date(), equity)
        peak_eq = max(float(run["peak_equity"]), equity)
        dd_pct = ((peak_eq - equity) / peak_eq) * 100.0 if peak_eq > 0 else 0.0
        max_dd_pct = max(float(run["max_drawdown_pct"]), dd_pct)

        if not kill_active and dd_pct >= self.kill_switch_dd_pct * 100.0:
            kill_active = True
            kill_reason = f"Drawdown {dd_pct:.2f}% >= batas kill switch {self.kill_switch_dd_pct*100:.1f}%"
            self.store.log_event(self.run_id, "KILL_SWITCH", kill_reason, level="ERROR")
            if self.notifier is not None:
                self.notifier.notify_critical_alert(
                    mode=self.mode, alert_type="KILL_SWITCH", message=kill_reason, symbol=snapshot.symbol,
                )

        # 3. Evaluate newly completed H4 & D1 bars.
        h4_spr_atr, _ = self._evaluate_new_bar(snapshot, SLEEVE_H4, MAGIC_V2A_H4, df_h4, sig_h4, equity, kill_active, current_sess)
        d1_spr_atr, is_new_d1_bar = self._evaluate_new_bar(snapshot, SLEEVE_D1, MAGIC_V2B_D1, df_d1, sig_d1, equity, kill_active, current_sess)

        last_h4_iso = pd.Timestamp(df_h4["time"].iloc[-1]).isoformat() if not df_h4.empty else None
        last_d1_iso = pd.Timestamp(df_d1["time"].iloc[-1]).isoformat() if not df_d1.empty else None

        # Refresh equity after any new entry.
        if self.mode != "DEMO_LIVE":
            balance, equity, unreal, swap_open = self._compute_shadow_equity(run)
        peak_eq = max(peak_eq, equity)
        dd_pct = ((peak_eq - equity) / peak_eq) * 100.0 if peak_eq > 0 else 0.0
        max_dd_pct = max(max_dd_pct, dd_pct)

        self.store.update_run_fields(
            self.run_id,
            balance=balance,
            current_equity=equity,
            peak_equity=peak_eq,
            max_drawdown_pct=round(max_dd_pct, 4),
            kill_switch_active=1 if kill_active else 0,
            kill_switch_reason=kill_reason,
            server=snapshot.server,
            login_masked=snapshot.login_masked,
            account_currency=snapshot.account_currency,
            swap_long=snapshot.swap_long,
            swap_short=snapshot.swap_short,
            swap_mode=snapshot.swap_mode,
            swap_rollover3days=snapshot.swap_rollover3days,
            spread_points=snapshot.spread_points,
            last_bid=snapshot.bid,
            last_ask=snapshot.ask,
            last_h4_bar_utc=last_h4_iso,
            last_d1_bar_utc=last_d1_iso,
            last_h4_spread_atr=round(h4_spr_atr, 5) if h4_spr_atr is not None else None,
            last_d1_spread_atr=round(d1_spr_atr, 5) if d1_spr_atr is not None else None,
        )
        self.store.record_equity_snapshot(
            run_id=self.run_id,
            equity=equity,
            balance=balance,
            unrealized_pnl=unreal,
            swap_accrued=swap_open,
            peak_equity=peak_eq,
            drawdown_pct=round(dd_pct, 4),
            bid=snapshot.bid,
            ask=snapshot.ask,
            spread_points=snapshot.spread_points,
            h4_spread_atr=round(h4_spr_atr, 5) if h4_spr_atr is not None else None,
            d1_spread_atr=round(d1_spr_atr, 5) if d1_spr_atr is not None else None,
        )

        open_positions_now = self.store.get_open_positions(self.run_id)
        if is_new_d1_bar and last_d1_iso is not None and self.notifier is not None:
            init_eq_val = float(run["initial_equity"])
            roi_val = ((equity / init_eq_val) - 1.0) * 100.0 if init_eq_val > 0 else 0.0
            total_trades_val = int(self.store.get_realized_totals(self.run_id)["count"])
            if not open_positions_now:
                active_summary = "FLAT"
            else:
                active_summary = " | ".join(
                    f"{p['sleeve']} {p['direction']} {float(p['lot']):.2f} @ {float(p['entry_price']):.2f} (SL {float(p['trailing_sl']):.2f})"
                    for p in open_positions_now
                )
            self.notifier.notify_daily_heartbeat(
                mode=self.mode,
                d1_bar_utc=last_d1_iso,
                equity=equity,
                roi_pct=roi_val,
                max_dd_pct=max_dd_pct,
                active_summary=active_summary,
                total_trades=total_trades_val,
                symbol=snapshot.symbol,
            )

        return {
            "run_id": self.run_id,
            "mode": self.mode,
            "symbol": snapshot.symbol,
            "server": snapshot.server,
            "login_masked": snapshot.login_masked,
            "account_balance": snapshot.account_balance,
            "account_equity": snapshot.account_equity,
            "swap_long": snapshot.swap_long,
            "swap_short": snapshot.swap_short,
            "swap_mode": snapshot.swap_mode,
            "swap_rollover3days": snapshot.swap_rollover3days,
            "bid": snapshot.bid,
            "ask": snapshot.ask,
            "spread_points": snapshot.spread_points,
            "h4_bar_utc": last_h4_iso,
            "d1_bar_utc": last_d1_iso,
            "h4_spread_atr": round(h4_spr_atr, 4) if h4_spr_atr is not None else None,
            "d1_spread_atr": round(d1_spr_atr, 4) if d1_spr_atr is not None else None,
            "equity": round(equity, 2),
            "max_drawdown_pct": round(max_dd_pct, 3),
            "kill_switch_active": kill_active,
            "open_positions": len(self.store.get_open_positions(self.run_id)),
        }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Frozen v2.0 MT5 Demo forward-test runner.")
    parser.add_argument("--mode", choices=("shadow", "demo-live"), default="shadow", help="Execution mode (default: shadow read-only).")
    parser.add_argument("--confirm-demo-orders", action="store_true", help="Required flag when --mode demo-live.")
    parser.add_argument("--once", action="store_true", help="Run a single cycle and exit.")
    parser.add_argument("--interval-seconds", type=int, default=60, help="Loop interval in seconds (default: 60).")
    parser.add_argument("--shadow-equity", type=float, default=DEFAULT_SHADOW_EQUITY, help="Initial equity for shadow mode (default: 50000).")
    parser.add_argument("--swap-free", action="store_true", help="Record swap_money=0.0 in shadow mode while preserving raw symbol_info swap metadata.")
    parser.add_argument("--run-id", type=str, default=None, help="Explicit run_id (defaults to v2-<mode>).")
    parser.add_argument("--db-path", type=str, default=str(DEFAULT_DB_PATH), help="SQLite DB path (default: data/runs.db).")
    parser.add_argument("--export-journal", action="store_true", help="Export Markdown journal into docs/03-demo-journal/.")
    parser.add_argument("--test-telegram", action="store_true", help="Send one test Telegram message without connecting to MT5 and exit.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    if args.test_telegram:
        notifier = TelegramNotifier(env_path=ENV_PATH)
        ok, msg = notifier.send_test_message()
        if ok:
            print(msg)
            sys.exit(0)
        print(f"TELEGRAM TEST GAGAL: {msg}", file=sys.stderr)
        sys.exit(1)

    if args.mode == "demo-live" and not args.confirm_demo_orders:
        print(
            "DITOLAK (fail-closed): --mode demo-live wajib menyertakan --confirm-demo-orders.\n"
            "Gunakan --mode shadow (default) untuk simulasi murni read-only.",
            file=sys.stderr,
        )
        sys.exit(2)

    mode_key = "DEMO_LIVE" if args.mode == "demo-live" else "SHADOW"
    run_id = args.run_id or f"frozen-v2-{args.mode}"
    store = StateStore(Path(args.db_path))

    def _log_tg_error(safe_err: str) -> None:
        print(f"[WARN] {safe_err}", file=sys.stderr)
        if store.get_latest_run(run_id) is not None:
            store.log_event(run_id, "TELEGRAM_ERROR", safe_err, level="WARN", sleeve="SYSTEM")

    notifier = TelegramNotifier(env_path=ENV_PATH, on_error=_log_tg_error)
    adapter = MT5DemoAdapter(ENV_PATH)

    try:
        adapter.connect()
        snap = adapter.fetch_snapshot()
        engine = LiveCycleEngine(
            store=store,
            run_id=run_id,
            mode=mode_key,
            symbol=snap.symbol,
            initial_equity=args.shadow_equity,
            demo_adapter=adapter if mode_key == "DEMO_LIVE" else None,
            swap_free_override=args.swap_free,
            notifier=notifier,
        )
        if store.get_latest_run(run_id) is None:
            store.get_or_create_run(
                run_id=run_id,
                mode=mode_key,
                symbol=snap.symbol,
                initial_equity=snap.account_equity if mode_key == "DEMO_LIVE" else args.shadow_equity,
                account_currency=snap.account_currency,
            )
            store.log_event(
                run_id, "STARTUP",
                f"Inisialisasi {STRATEGY_VERSION} ({mode_key}) di {snap.server} ({snap.login_masked}) | "
                f"swap_long={snap.swap_long}, swap_short={snap.swap_short}, swap_mode={snap.swap_mode}",
            )

        def _print_res(r: dict[str, Any]) -> None:
            swap_label = (
                f"Swap-Free override (raw L={r['swap_long']}/S={r['swap_short']})"
                if args.swap_free
                else ("Swap-Free (0.0)" if (r["swap_long"] == 0 and r["swap_short"] == 0) else f"L={r['swap_long']}/S={r['swap_short']} (m={r['swap_mode']})")
            )
            print(
                f"[{r['mode']}] {r['symbol']} @ {r['server']} ({r['login_masked']}) | "
                f"DemoBal={r['account_balance']:.2f} DemoEq={r['account_equity']:.2f} | "
                f"Bid/Ask={r['bid']:.3f}/{r['ask']:.3f} Spr={r['spread_points']:.1f} pts | "
                f"Swap={swap_label} | H4={r['h4_bar_utc']} (spr/ATR={r['h4_spread_atr']}) | "
                f"D1={r['d1_bar_utc']} (spr/ATR={r['d1_spread_atr']}) | "
                f"RunEq={r['equity']:.2f} DD={r['max_drawdown_pct']:.2f}% KS={r['kill_switch_active']} Open={r['open_positions']}"
            )

        res = engine.step(snap)
        _print_res(res)
        if args.export_journal:
            jp = store.export_journal_markdown(run_id)
            print(f"Journal exported: {jp}")

        if not args.once:
            interval = max(10, int(args.interval_seconds))
            print(f"Loop aktif (interval={interval}s). Tekan Ctrl+C untuk berhenti.")
            while True:
                time.sleep(interval)
                snap = adapter.fetch_snapshot()
                res = engine.step(snap)
                _print_res(res)
    except KeyboardInterrupt:
        print("\nDihentikan oleh pengguna.")
    except Exception as exc:
        safe_exc = scrub_secret(str(exc), notifier.config.bot_token)
        notifier.notify_critical_alert(
            mode=mode_key,
            alert_type="MT5_ERROR",
            message=f"{type(exc).__name__}: {safe_exc}",
        )
        raise
    finally:
        adapter.shutdown()


if __name__ == "__main__":
    main()
