"""Fail-safe, zero-dependency (httpx) Telegram notifier for Frozen v2.0.

Safety guarantees:
- Strictly fail-safe & non-blocking: HTTP errors, timeouts, or bad configs return
  ``False`` and NEVER crash ``live_runner.py``.
- Strict token scrubbing: ``TELEGRAM_BOT_TOKEN`` (and any ``bot<id>:<secret>`` URL
  pattern) is masked out of every error string, callback message, and log output.
- No-op cleanly when ``TELEGRAM_ENABLED != "true"`` or credentials are empty.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

import httpx
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"

TELEGRAM_API_BASE = "https://api.telegram.org"
DEFAULT_TIMEOUT_SECONDS = 5.0
_BOT_TOKEN_URL_RE = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class TelegramConfig:
    """Telegram Bot API configuration loaded from environment variables / ``.env``."""

    enabled: bool = False
    bot_token: str = ""
    chat_id: str = ""
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS

    def __repr__(self) -> str:
        return (
            f"TelegramConfig(enabled={self.enabled!r}, bot_token='***', "
            f"chat_id={self.chat_id!r}, timeout_seconds={self.timeout_seconds!r})"
        )


def scrub_secret(text: str, secret: str = "") -> str:
    """Mask raw/URL-encoded token and any Telegram ``bot<id>:<token>`` substring."""
    cleaned = str(text)
    if secret:
        cleaned = cleaned.replace(secret, "***")
        encoded = quote(secret, safe="")
        if encoded and encoded != secret:
            cleaned = cleaned.replace(encoded, "***")
    cleaned = _BOT_TOKEN_URL_RE.sub("bot***", cleaned)
    return cleaned


def load_telegram_config(
    env_path: Path = ENV_PATH,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
) -> TelegramConfig:
    """Load Telegram settings from ``.env`` without printing secrets or requiring MT5 vars."""
    if env_path.is_file():
        load_dotenv(dotenv_path=env_path, override=False)

    enabled = os.getenv("TELEGRAM_ENABLED", "false").strip().lower() == "true"
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    return TelegramConfig(
        enabled=enabled,
        bot_token=bot_token,
        chat_id=chat_id,
        timeout_seconds=float(timeout_seconds),
    )


class TelegramNotifier:
    """Fail-safe Telegram ``sendMessage`` client with strict secret scrubbing."""

    def __init__(
        self,
        config: TelegramConfig | None = None,
        env_path: Path = ENV_PATH,
        on_error: Callable[[str], None] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config if config is not None else load_telegram_config(env_path)
        self._on_error = on_error
        self._client = client
        self.last_error: str | None = None

    @property
    def is_active(self) -> bool:
        return bool(self.config.enabled and self.config.bot_token and self.config.chat_id)

    def _record_error(self, message: str) -> None:
        safe_msg = scrub_secret(message, self.config.bot_token)
        self.last_error = safe_msg
        if self._on_error is not None:
            try:
                self._on_error(safe_msg)
            except Exception:
                # Never allow error-logging callbacks to crash the trading loop.
                pass

    def send_message(self, text: str) -> bool:
        """Send a plain-text message; returns ``False`` cleanly on disabled/failure."""
        self.last_error = None
        if not self.is_active:
            return False

        url = f"{TELEGRAM_API_BASE}/bot{self.config.bot_token}/sendMessage"
        payload: dict[str, Any] = {
            "chat_id": self.config.chat_id,
            "text": str(text),
            "disable_web_page_preview": True,
        }

        try:
            if self._client is not None:
                resp = self._client.post(url, json=payload, timeout=self.config.timeout_seconds)
            else:
                with httpx.Client(timeout=self.config.timeout_seconds) as client:
                    resp = client.post(url, json=payload)

            if not (200 <= resp.status_code < 300):
                desc = ""
                try:
                    desc = str(resp.json().get("description", ""))
                except Exception:
                    desc = resp.text[:160]
                self._record_error(f"Telegram HTTP {resp.status_code}: {desc}")
                return False

            try:
                data = resp.json()
            except Exception as exc:
                self._record_error(f"Telegram respons JSON tidak valid: {exc}")
                return False

            if not bool(data.get("ok")):
                self._record_error(f"Telegram API error: {data.get('description', 'unknown')}")
                return False

            return True
        except Exception as exc:
            self._record_error(f"Telegram gagal kirim ({type(exc).__name__}): {exc}")
            return False

    def send_test_message(self) -> tuple[bool, str]:
        """Send a one-shot diagnostic message without requiring MT5."""
        if not self.config.enabled:
            return False, "Telegram nonaktif (set TELEGRAM_ENABLED=true di .env)."
        if not self.config.bot_token:
            return False, "TELEGRAM_BOT_TOKEN kosong di .env."
        if not self.config.chat_id:
            return False, "TELEGRAM_CHAT_ID kosong di .env."

        text = (
            "[XAUUSD Shadow Desk] Test Notifikasi Telegram\n"
            "Status: OK (Frozen v2.0 siap mengirim alert ENTRY / TRAIL / EXIT / ALERT / HEARTBEAT)."
        )
        ok = self.send_message(text)
        if ok:
            return True, "Pesan uji coba Telegram berhasil dikirim."
        return False, self.last_error or "Gagal mengirim pesan uji coba Telegram."

    def notify_entry(
        self,
        *,
        mode: str,
        sleeve: str,
        direction: str,
        entry_price: float,
        initial_sl: float,
        lot: float,
        spread_atr: float | None = None,
        symbol: str = "XAUUSDm",
    ) -> bool:
        spr_str = f"{spread_atr:.4f}" if spread_atr is not None else "n/a"
        text = (
            f"ENTRY | {mode} | {symbol}\n"
            f"Sleeve: {sleeve}\n"
            f"Direction: {direction}\n"
            f"Entry: {entry_price:.3f}\n"
            f"Initial SL: {initial_sl:.3f}\n"
            f"Lot: {lot:.2f}\n"
            f"Spread/ATR: {spr_str}"
        )
        return self.send_message(text)

    def notify_trail_update(
        self,
        *,
        mode: str,
        sleeve: str,
        direction: str,
        old_sl: float,
        new_sl: float,
        symbol: str = "XAUUSDm",
    ) -> bool:
        text = (
            f"TRAIL_UPDATE | {mode} | {symbol}\n"
            f"Sleeve: {sleeve} ({direction})\n"
            f"SL: {old_sl:.3f} -> {new_sl:.3f}"
        )
        return self.send_message(text)

    def notify_exit(
        self,
        *,
        mode: str,
        sleeve: str,
        direction: str,
        exit_reason: str,
        exit_price: float,
        pnl_money: float,
        r_multiple: float,
        swap_money: float,
        equity: float,
        roi_pct: float,
        symbol: str = "XAUUSDm",
    ) -> bool:
        text = (
            f"EXIT | {mode} | {symbol}\n"
            f"Sleeve: {sleeve} ({direction})\n"
            f"Reason: {exit_reason}\n"
            f"Exit Price: {exit_price:.3f}\n"
            f"PnL: {pnl_money:+.2f} | R: {r_multiple:+.3f}R\n"
            f"Swap: {swap_money:+.2f}\n"
            f"Equity: ${equity:,.2f} (ROI {roi_pct:+.2f}%)"
        )
        return self.send_message(text)

    def notify_critical_alert(
        self,
        *,
        mode: str,
        alert_type: str,
        message: str,
        symbol: str = "XAUUSDm",
    ) -> bool:
        safe_message = scrub_secret(message, self.config.bot_token)
        text = (
            f"CRITICAL_ALERT | {mode} | {symbol}\n"
            f"Type: {alert_type}\n"
            f"Detail: {safe_message}"
        )
        return self.send_message(text)

    def notify_daily_heartbeat(
        self,
        *,
        mode: str,
        d1_bar_utc: str,
        equity: float,
        roi_pct: float,
        max_dd_pct: float,
        active_summary: str,
        total_trades: int,
        symbol: str = "XAUUSDm",
    ) -> bool:
        text = (
            f"DAILY_HEARTBEAT | {mode} | {symbol}\n"
            f"D1 Bar: {d1_bar_utc}\n"
            f"Equity: ${equity:,.2f} (ROI {roi_pct:+.2f}%)\n"
            f"Max DD: {max_dd_pct:.2f}%\n"
            f"Position: {active_summary}\n"
            f"Total Trades: {total_trades}"
        )
        return self.send_message(text)
