"""Unit tests for fail-safe Telegram notifier and idempotent live_runner integration.

100% mocked — makes zero real network calls and never touches ``.env``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import pytest

from src.live_runner import LiveCycleEngine, MarketSnapshot, SLEEVE_H4
from src.state_store import StateStore
from src.telegram_notifier import TelegramConfig, TelegramNotifier, scrub_secret
from tests.test_live_runner import _make_breakout_h1, _make_snapshot


class _MockResponse:
    def __init__(self, status_code: int = 200, json_data: dict[str, Any] | None = None, text: str = "") -> None:
        self.status_code = status_code
        self._json = json_data if json_data is not None else {"ok": True, "result": {"message_id": 1}}
        self.text = text

    def json(self) -> dict[str, Any]:
        return self._json


class _RecordingClient:
    def __init__(self, response: _MockResponse | None = None, exc: Exception | None = None) -> None:
        self.response = response or _MockResponse()
        self.exc = exc
        self.calls: list[tuple[str, dict[str, Any], float | None]] = []

    def post(self, url: str, json: dict[str, Any] | None = None, timeout: float | None = None) -> _MockResponse:
        self.calls.append((url, json or {}, timeout))
        if self.exc is not None:
            raise self.exc
        return self.response


def test_disabled_and_empty_credentials_are_safe_noop() -> None:
    secret = "123456:ABCDEF_SECRET_TOKEN_XYZ"
    client = _RecordingClient()

    n_disabled = TelegramNotifier(
        config=TelegramConfig(enabled=False, bot_token=secret, chat_id="999"),
        client=client,  # type: ignore[arg-type]
    )
    assert n_disabled.send_message("hello") is False
    assert n_disabled.is_active is False

    n_missing = TelegramNotifier(
        config=TelegramConfig(enabled=True, bot_token="", chat_id="999"),
        client=client,  # type: ignore[arg-type]
    )
    assert n_missing.send_message("hello") is False
    ok, msg = n_missing.send_test_message()
    assert ok is False
    assert "TELEGRAM_BOT_TOKEN" in msg
    assert client.calls == []


def test_payload_formatting_for_all_five_event_types() -> None:
    secret = "987654:REAL_LIKE_SECRET_999"
    client = _RecordingClient()
    notifier = TelegramNotifier(
        config=TelegramConfig(enabled=True, bot_token=secret, chat_id="424242"),
        client=client,  # type: ignore[arg-type]
    )

    assert notifier.notify_entry(
        mode="SHADOW", sleeve="V2A_H4", direction="LONG",
        entry_price=3631.500, initial_sl=3591.500, lot=0.05, spread_atr=0.0075,
    ) is True
    assert notifier.notify_trail_update(
        mode="SHADOW", sleeve="V2A_H4", direction="LONG",
        old_sl=3591.500, new_sl=3615.250,
    ) is True
    assert notifier.notify_exit(
        mode="DEMO_LIVE", sleeve="V2B_D1", direction="SHORT",
        exit_reason="TRAIL_SL", exit_price=3600.000, pnl_money=250.50,
        r_multiple=2.004, swap_money=-12.30, equity=50250.50, roi_pct=0.50,
    ) is True
    assert notifier.notify_critical_alert(
        mode="SHADOW", alert_type="KILL_SWITCH", message="Drawdown 10.2% >= 10.0%",
    ) is True
    assert notifier.notify_daily_heartbeat(
        mode="SHADOW", d1_bar_utc="2026-12-23T00:00:00+00:00",
        equity=50250.50, roi_pct=0.50, max_dd_pct=1.20,
        active_summary="FLAT", total_trades=3,
    ) is True

    assert len(client.calls) == 5
    texts = [c[1]["text"] for c in client.calls]
    assert all(c[1]["chat_id"] == "424242" for c in client.calls)
    assert all(c[2] == 5.0 for c in client.calls)

    assert "ENTRY | SHADOW" in texts[0] and "V2A_H4" in texts[0] and "0.0075" in texts[0]
    assert "TRAIL_UPDATE" in texts[1] and "3591.500 -> 3615.250" in texts[1]
    assert "EXIT | DEMO_LIVE" in texts[2] and "+250.50" in texts[2] and "+2.004R" in texts[2] and "-12.30" in texts[2]
    assert "CRITICAL_ALERT" in texts[3] and "KILL_SWITCH" in texts[3]
    assert "DAILY_HEARTBEAT" in texts[4] and "FLAT" in texts[4] and "Total Trades: 3" in texts[4]


def test_http_errors_and_timeout_never_crash_or_leak_token() -> None:
    secret = "777888:TOP_SECRET_BOT_TOKEN_12345"
    errors: list[str] = []

    # 1. Timeout containing full URL with raw token in exception text.
    timeout_exc = httpx.ReadTimeout(
        f"Timed out calling https://api.telegram.org/bot{secret}/sendMessage"
    )
    n_timeout = TelegramNotifier(
        config=TelegramConfig(enabled=True, bot_token=secret, chat_id="100"),
        on_error=errors.append,
        client=_RecordingClient(exc=timeout_exc),  # type: ignore[arg-type]
    )
    assert n_timeout.send_message("ping") is False
    assert n_timeout.last_error is not None
    assert secret not in n_timeout.last_error
    assert len(errors) == 1 and secret not in errors[0]

    # 2. HTTP 401 echoing token inside response body.
    n_http = TelegramNotifier(
        config=TelegramConfig(enabled=True, bot_token=secret, chat_id="100"),
        on_error=errors.append,
        client=_RecordingClient(
            response=_MockResponse(401, {"ok": False, "description": f"Unauthorized bot{secret}"})
        ),  # type: ignore[arg-type]
    )
    assert n_http.send_message("ping") is False
    assert len(errors) == 2 and secret not in errors[1]
    assert secret not in scrub_secret(f"url=https://api.telegram.org/bot{secret}/sendMessage", secret)


def test_live_runner_sends_entry_and_heartbeat_once_per_closed_bar(tmp_path: Path) -> None:
    secret = "111222:MOCK_LIVE_SECRET_ABC"
    client = _RecordingClient()
    notifier = TelegramNotifier(
        config=TelegramConfig(enabled=True, bot_token=secret, chat_id="555"),
        client=client,  # type: ignore[arg-type]
    )
    store = StateStore(tmp_path / "tg_idem.db")
    df_h1 = _make_breakout_h1(1200)
    snap = _make_snapshot(df_h1, datetime(2026, 12, 24, 12, 30, tzinfo=timezone.utc))
    engine = LiveCycleEngine(
        store=store, run_id="tg-run", mode="SHADOW", initial_equity=50_000.0, notifier=notifier
    )

    engine.step(snap)
    first_count = len(client.calls)
    first_texts = [c[1]["text"] for c in client.calls]
    assert any(t.startswith("ENTRY |") for t in first_texts)
    assert sum(1 for t in first_texts if t.startswith("DAILY_HEARTBEAT |")) == 1

    # Re-running on identical closed bars MUST send zero duplicate messages.
    engine.step(snap)
    assert len(client.calls) == first_count
    assert store.get_open_position("tg-run", SLEEVE_H4) is not None
