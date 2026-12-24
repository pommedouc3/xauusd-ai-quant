"""Mock-based unit tests for Fase 4A (live_runner, state_store, dashboard_server).

Runs completely offline without requiring MetaTrader 5 terminal connectivity.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.dashboard_server import create_app
from src.live_runner import (
    LiveCycleEngine,
    MarketSnapshot,
    SLEEVE_D1,
    SLEEVE_H4,
    main as runner_main,
)
from src.mt5_client import MT5Config, _ensure_demo_account
from src.risk_manager import EXNESS_XAUUSDM_SPEC
from src.state_store import StateStore


def _make_breakout_h1(n_hours: int = 1200) -> pd.DataFrame:
    """Create H1 series that gently drifts then breaks sharply upward on the last completed H4/D1 bars."""
    end = pd.Timestamp("2026-12-24T12:00:00+00:00")
    times = pd.date_range(end=end - pd.Timedelta(hours=1), periods=n_hours, freq="h", tz="UTC")
    # Flat-ish gentle uptrend then strong breakout across final 20 hours.
    base = 2500.0 + np.linspace(0.0, 20.0, n_hours)
    noise = 0.8 * np.sin(np.arange(n_hours) * 0.25)
    close = base + noise
    close[-12:] = close[-13] + np.linspace(3.0, 45.0, 12)
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + 1.5
    low = np.minimum(open_, close) - 1.5
    return pd.DataFrame(
        {
            "time": times,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "tick_volume": np.full(n_hours, 1000.0),
            "spread": np.full(n_hours, 200.0),
        }
    )


def _make_snapshot(df_h1: pd.DataFrame, now_utc: datetime, equity: float = 50_000.0) -> MarketSnapshot:
    last_close = float(df_h1["close"].iloc[-1])
    return MarketSnapshot(
        now_utc=now_utc,
        symbol="XAUUSDm",
        server="Exness-MT5Trial14",
        login_masked="*****3841",
        account_currency="USD",
        account_balance=equity,
        account_equity=equity,
        spec=EXNESS_XAUUSDM_SPEC,
        swap_long=0.0,
        swap_short=0.0,
        swap_mode=1,
        swap_rollover3days=3,
        trade_stops_level=0,
        bid=last_close,
        ask=last_close + 0.20,
        spread_points=200.0,
        df_h1_closed=df_h1,
        terminal_trade_allowed=False,
    )


def test_demo_guard_rejects_non_demo_account_and_missing_flag() -> None:
    cfg = MT5Config(
        login=123456,
        password="secret-not-printed",
        server="Exness-MT5Real1",
        symbol="XAUUSDm",
        trading_mode="DEMO",
    )
    real_acc = SimpleNamespace(trade_mode=2, login=123456, server="Exness-MT5Real1")
    with pytest.raises(RuntimeError, match="BUKAN akun DEMO"):
        _ensure_demo_account(real_acc, cfg)

    with pytest.raises(SystemExit) as exc:
        runner_main(["--mode", "demo-live"])
    assert exc.value.code == 2


def test_anti_duplicate_bar_and_signal_idempotency(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "runs.db")
    df_h1 = _make_breakout_h1(1200)
    # 12:30 UTC puts last closed H4 bar at 08:00 UTC (allowed entry hour).
    now = datetime(2026, 12, 24, 12, 30, tzinfo=timezone.utc)
    snap = _make_snapshot(df_h1, now)
    engine = LiveCycleEngine(store=store, run_id="test-idem", mode="SHADOW", initial_equity=50_000.0)

    engine.step(snap)
    open_after_first = store.get_open_positions("test-idem")
    events_after_first = len(store.list_events("test-idem", limit=200))
    assert len(open_after_first) >= 1

    # Running a second cycle on the exact same closed bars must NOT duplicate entries or bar checks.
    engine.step(snap)
    open_after_second = store.get_open_positions("test-idem")
    events_after_second = len(store.list_events("test-idem", limit=200))
    assert len(open_after_second) == len(open_after_first)
    assert events_after_second == events_after_first


def test_kill_switch_and_daily_loss_guard_block_new_entries(tmp_path: Path) -> None:
    # 1. Persistent Kill Switch (10% drawdown from peak equity)
    store_ks = StateStore(tmp_path / "ks.db")
    store_ks.get_or_create_run("test-ks", "SHADOW", "XAUUSDm", 50_000.0)
    # Simulate realized loss of -$5,500 (11% DD) -> triggers persistent kill switch.
    store_ks.insert_position(
        run_id="test-ks", sleeve=SLEEVE_H4, magic=202604, direction="LONG",
        signal_bar_time_utc="2026-12-20T00:00:00+00:00", entry_time_utc="2026-12-20T00:00:00+00:00",
        entry_price=2500.0, lot=1.0, weight=1.0, initial_sl=2490.0, sl_price=2490.0,
        trailing_sl=2490.0, extreme_price=2500.0, initial_risk_money=1000.0,
        entry_spread_points=200.0, slippage_points=50.0, last_swap_date_utc="2026-12-20",
    )
    pos = store_ks.get_open_position("test-ks", SLEEVE_H4)
    assert pos is not None
    store_ks.close_position_and_record_trade(
        position_id=int(pos["position_id"]), exit_time_utc="2026-12-21T00:00:00+00:00",
        exit_price=2445.0, exit_reason="SL", pnl_money=-5500.0, r_multiple=-5.5,
        spread_points=200.0, slippage_points=50.0, swap_money=0.0, trailing_sl=2490.0,
    )
    df_h1 = _make_breakout_h1(1200)
    snap = _make_snapshot(df_h1, datetime(2026, 12, 24, 12, 30, tzinfo=timezone.utc))
    eng_ks = LiveCycleEngine(store=store_ks, run_id="test-ks", mode="SHADOW", initial_equity=50_000.0)
    res_ks = eng_ks.step(snap)
    assert res_ks["kill_switch_active"] is True
    assert store_ks.get_open_positions("test-ks") == []
    ev_types_ks = {e["event_type"] for e in store_ks.list_events("test-ks", limit=50)}
    assert "KILL_SWITCH" in ev_types_ks
    assert "SKIP_KILL_SWITCH" in ev_types_ks

    # 2. Daily Loss Guard (2.0% intraday loss blocks new entries even without kill switch)
    store_dg = StateStore(tmp_path / "dg.db")
    eng_dg = LiveCycleEngine(store=store_dg, run_id="test-dg", mode="SHADOW", initial_equity=50_000.0)
    eng_dg.daily_guard.on_new_bar(datetime(2026, 12, 24, 0, 0, tzinfo=timezone.utc).date(), 50_000.0)
    # Seed a realized loss of -$1,200 (-2.4%) on same day without hitting 10% kill switch.
    store_dg.get_or_create_run("test-dg", "SHADOW", "XAUUSDm", 50_000.0)
    pid = store_dg.insert_position(
        run_id="test-dg", sleeve=SLEEVE_D1, magic=202601, direction="SHORT",
        signal_bar_time_utc="2026-12-23T00:00:00+00:00", entry_time_utc="2026-12-23T00:00:00+00:00",
        entry_price=2500.0, lot=0.1, weight=0.5, initial_sl=2510.0, sl_price=2510.0,
        trailing_sl=2510.0, extreme_price=2500.0, initial_risk_money=100.0,
        entry_spread_points=200.0, slippage_points=50.0, last_swap_date_utc="2026-12-23",
    )
    assert pid is not None
    store_dg.close_position_and_record_trade(
        position_id=pid, exit_time_utc="2026-12-24T01:00:00+00:00",
        exit_price=2620.0, exit_reason="SL", pnl_money=-1200.0, r_multiple=-1.2,
        spread_points=200.0, slippage_points=50.0, swap_money=0.0, trailing_sl=2510.0,
    )
    res_dg = eng_dg.step(snap)
    assert res_dg["kill_switch_active"] is False
    assert store_dg.get_open_positions("test-dg") == []
    ev_types_dg = {e["event_type"] for e in store_dg.list_events("test-dg", limit=50)}
    assert "SKIP_DAILY_GUARD" in ev_types_dg


def test_dashboard_api_empty_and_populated_db(tmp_path: Path) -> None:
    # 1. Empty / missing DB
    empty_db = tmp_path / "missing.db"
    client_empty = TestClient(create_app(empty_db))
    assert client_empty.get("/").status_code == 200
    assert client_empty.get("/api/health").json()["status"] == "ok"
    assert client_empty.get("/api/status").json()["has_run"] is False
    assert client_empty.get("/api/equity").json()["points"] == []
    assert client_empty.get("/api/trades").json()["trades"] == []
    assert client_empty.get("/api/events").json()["events"] == []
    assert client_empty.post("/api/orders").status_code in (404, 405)

    # 2. Populated DB with H4 LONG win and D1 SHORT loss + journal export check
    pop_db = tmp_path / "pop.db"
    store = StateStore(pop_db)
    store.get_or_create_run("r1", "SHADOW", "XAUUSDm", 50_000.0)
    store.update_run_fields("r1", current_equity=50_400.0, peak_equity=50_500.0, max_drawdown_pct=0.2, server="Exness-MT5Trial14", login_masked="*****3841")
    p1 = store.insert_position("r1", SLEEVE_H4, 202604, "LONG", "2026-12-01T00:00:00+00:00", "2026-12-01T00:00:00+00:00", 2500.0, 0.10, 1.0, 2480.0, 2480.0, 2520.0, 2550.0, 200.0, 200.0, 50.0, "2026-12-01")
    store.close_position_and_record_trade(int(p1), "2026-12-05T00:00:00+00:00", 2550.0, "TRAIL_SL", 500.0, 2.5, 200.0, 50.0, 0.0, 2520.0)
    p2 = store.insert_position("r1", SLEEVE_D1, 202601, "SHORT", "2026-12-06T00:00:00+00:00", "2026-12-06T00:00:00+00:00", 2540.0, 0.05, 0.5, 2560.0, 2560.0, 2560.0, 2540.0, 100.0, 200.0, 50.0, "2026-12-06")
    store.close_position_and_record_trade(int(p2), "2026-12-08T00:00:00+00:00", 2560.0, "SL", -100.0, -1.0, 200.0, 50.0, 0.0, 2560.0)
    store.record_equity_snapshot("r1", 50_000.0, 50_000.0, 0.0, 0.0, 50_000.0, 0.0)
    store.record_equity_snapshot("r1", 50_400.0, 50_400.0, 0.0, 0.0, 50_500.0, 0.2)
    store.log_event("r1", "ENTRY", "Sample entry", sleeve=SLEEVE_H4)

    journal_path = store.export_journal_markdown("r1", out_dir=tmp_path / "journal")
    assert journal_path.is_file()
    assert "50,400.00" in journal_path.read_text(encoding="utf-8")

    client = TestClient(create_app(pop_db))
    st = client.get("/api/status").json()
    assert st["has_run"] is True
    assert st["kpis"]["equity"] == 50_400.0
    assert st["kpis"]["profit_factor"] == 5.0
    assert st["audit"]["V2A_H4"]["trades"] == 1
    assert st["audit"]["V2B_D1"]["trades"] == 1
    assert len(client.get("/api/equity").json()["points"]) == 2
    assert len(client.get("/api/trades?sleeve=V2A_H4&direction=LONG").json()["trades"]) == 1
    assert len(client.get("/api/trades?sleeve=V2B_D1&direction=LONG").json()["trades"]) == 0
    assert len(client.get("/api/events").json()["events"]) == 1


def test_shadow_swap_free_override_zeroes_swap_while_keeping_metadata(tmp_path: Path) -> None:
    df_h1 = _make_breakout_h1(1200)
    # Build snapshot reporting non-zero raw swap_long from broker symbol_info.
    base_snap = _make_snapshot(df_h1, datetime(2026, 12, 24, 12, 30, tzinfo=timezone.utc))
    snap = MarketSnapshot(
        **{**base_snap.__dict__, "swap_long": -205.7, "swap_short": 0.0, "swap_mode": 1, "swap_rollover3days": 3}
    )

    store = StateStore(tmp_path / "swapfree.db")
    store.get_or_create_run("sf-run", "SHADOW", "XAUUSDm", 50_000.0)
    store.insert_position(
        run_id="sf-run", sleeve=SLEEVE_H4, magic=202604, direction="LONG",
        signal_bar_time_utc="2026-12-22T08:00:00+00:00", entry_time_utc="2026-12-22T12:00:00+00:00",
        entry_price=2500.0, lot=0.10, weight=1.0, initial_sl=2450.0, sl_price=2450.0,
        trailing_sl=2450.0, extreme_price=2510.0, initial_risk_money=500.0,
        entry_spread_points=200.0, slippage_points=50.0, last_swap_date_utc="2026-12-22",
    )
    eng = LiveCycleEngine(
        store=store, run_id="sf-run", mode="SHADOW", initial_equity=50_000.0, swap_free_override=True
    )
    eng.step(snap)

    pos = store.get_open_position("sf-run", SLEEVE_H4)
    assert pos is not None
    assert float(pos["swap_accrued_money"]) == 0.0
    run = store.get_latest_run("sf-run")
    assert run is not None
    assert float(run["swap_long"]) == -205.7
    assert int(run["swap_mode"]) == 1

