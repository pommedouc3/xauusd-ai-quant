"""Dynamic position sizing and daily loss circuit breaker for XAUUSD accounts.

Supports both Exness Standard USD (``XAUUSDm``) and Standard Cent (``XAUUSDc``)
profiles by computing lot size directly from symbol tick specifications in the
same account currency as ``equity``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_FLOOR


@dataclass(frozen=True)
class SymbolSpec:
    """Broker symbol specification relevant to lot sizing and transaction costs."""

    symbol: str
    point: float
    trade_tick_value: float
    trade_tick_size: float
    volume_min: float
    volume_step: float
    volume_max: float = 200.0
    trade_contract_size: float = 100.0
    currency_profit: str = "USD"
    digits: int = 3


# Verified directly from Exness MT5 Demo (`Exness-MT5Trial14`) during Fase 1.
EXNESS_XAUUSDM_SPEC = SymbolSpec(
    symbol="XAUUSDm",
    point=0.001,
    trade_tick_value=0.1,
    trade_tick_size=0.001,
    volume_min=0.01,
    volume_step=0.01,
    volume_max=200.0,
    trade_contract_size=100.0,
    currency_profit="USD",
    digits=3,
)

# Standard Cent reference profile (account currency in USC: 100 USC = 1 USD, contract = 1 oz).
# Confirm live values via `mt5.symbol_info("XAUUSDc")` before any real deployment.
EXNESS_XAUUSDC_SPEC = SymbolSpec(
    symbol="XAUUSDc",
    point=0.001,
    trade_tick_value=0.1,
    trade_tick_size=0.001,
    volume_min=0.01,
    volume_step=0.01,
    volume_max=200.0,
    trade_contract_size=1.0,
    currency_profit="USC",
    digits=3,
)


@dataclass(frozen=True)
class RiskConfig:
    """Explicit risk parameters (no magic numbers hidden inside execution logic)."""

    risk_per_trade_pct: float = 0.005  # 0.5% of current equity per trade
    max_daily_loss_pct: float = 0.020  # 2.0% daily equity drawdown circuit breaker
    max_spread_points: int = 300       # Reject entries when spread > 300 pts ($0.30/oz)


def _floor_to_step(value: float, step: float) -> float:
    """Round down strictly to the nearest valid lot step using Decimal arithmetic."""
    if step <= 0 or not math.isfinite(value) or value <= 0:
        return 0.0
    d_val = Decimal(str(value))
    d_step = Decimal(str(step))
    steps = (d_val / d_step).to_integral_value(rounding=ROUND_FLOOR)
    return float(steps * d_step)


def loss_per_lot(sl_distance_price: float, spec: SymbolSpec) -> float:
    """Calculate account-currency loss for 1.00 lot over ``sl_distance_price``."""
    if sl_distance_price <= 0 or not math.isfinite(sl_distance_price):
        raise ValueError(f"Stop Loss distance harus > 0 dan finite, diterima: {sl_distance_price}")
    if spec.trade_tick_size <= 0 or spec.trade_tick_value <= 0:
        raise ValueError("trade_tick_size dan trade_tick_value harus > 0.")
    return (sl_distance_price / spec.trade_tick_size) * spec.trade_tick_value


def calculate_lot_size(
    equity: float,
    sl_distance_price: float,
    spec: SymbolSpec,
    risk_per_trade_pct: float = 0.005,
) -> float:
    """Compute floored lot size so SL hit loses at most ``equity * risk_per_trade_pct``.

    Returns ``0.0`` (skip trade) if the computed size falls below ``spec.volume_min``
    to prevent silently exceeding the configured risk limit.
    """
    if not math.isfinite(equity) or equity <= 0:
        return 0.0
    if not math.isfinite(risk_per_trade_pct) or risk_per_trade_pct <= 0:
        raise ValueError(f"risk_per_trade_pct harus > 0, diterima: {risk_per_trade_pct}")

    risk_amount = equity * risk_per_trade_pct
    per_lot_loss = loss_per_lot(sl_distance_price, spec)
    raw_lots = risk_amount / per_lot_loss
    floored = _floor_to_step(raw_lots, spec.volume_step)

    if floored < spec.volume_min:
        return 0.0
    return min(floored, spec.volume_max)


class DailyLossGuard:
    """Latched intraday drawdown circuit breaker keyed by UTC trading date."""

    def __init__(self, max_daily_loss_pct: float = 0.020) -> None:
        if not math.isfinite(max_daily_loss_pct) or not (0.0 < max_daily_loss_pct < 1.0):
            raise ValueError(f"max_daily_loss_pct harus di antara 0 dan 1, diterima: {max_daily_loss_pct}")
        self.max_daily_loss_pct = max_daily_loss_pct
        self.current_day: date | None = None
        self.day_start_equity: float | None = None
        self.breaker_tripped: bool = False
        self.trip_count: int = 0

    def on_new_bar(self, bar_date: date, mark_to_market_equity: float) -> None:
        """Reset daily baseline on UTC day rollover and evaluate current equity."""
        if self.current_day != bar_date:
            self.current_day = bar_date
            self.day_start_equity = mark_to_market_equity
            self.breaker_tripped = False
        self.check_equity(mark_to_market_equity)

    def check_equity(self, current_equity: float) -> bool:
        """Update latch state based on current equity; return True if breaker is tripped."""
        if self.day_start_equity is None or self.day_start_equity <= 0:
            return False
        daily_loss_pct = (self.day_start_equity - current_equity) / self.day_start_equity
        if not self.breaker_tripped and daily_loss_pct >= self.max_daily_loss_pct:
            self.breaker_tripped = True
            self.trip_count += 1
        return self.breaker_tripped

    def can_open_new_trade(self, current_equity: float) -> bool:
        """Return True only when equity is positive and daily loss limit is not breached."""
        if current_equity <= 0 or not math.isfinite(current_equity):
            return False
        return not self.check_equity(current_equity)
