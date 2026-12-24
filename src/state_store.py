"""SQLite WAL-mode state store for Frozen v2.0 shadow and Demo forward testing.

Stores all runtime state locally inside ``data/runs.db`` (Git-ignored by ``data/``).
Contains zero raw credentials (only masked account login).
"""

from __future__ import annotations

import json
import math
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "runs.db"
DEFAULT_JOURNAL_DIR = PROJECT_ROOT / "docs" / "03-demo-journal"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StateStore:
    """Thread-safe SQLite repository supporting concurrent runner writes and dashboard reads."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def _connect(self, readonly: bool = False) -> Iterator[sqlite3.Connection]:
        if readonly:
            uri = f"file:{self.db_path.as_posix()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=10.0, check_same_thread=False)
        else:
            conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=10000;")
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            if not readonly:
                conn.commit()
        except Exception:
            if not readonly:
                conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    started_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    strategy_version TEXT NOT NULL,
                    freeze_commit TEXT NOT NULL,
                    initial_equity REAL NOT NULL,
                    balance REAL NOT NULL,
                    current_equity REAL NOT NULL,
                    peak_equity REAL NOT NULL,
                    max_drawdown_pct REAL NOT NULL DEFAULT 0.0,
                    kill_switch_active INTEGER NOT NULL DEFAULT 0,
                    kill_switch_reason TEXT,
                    server TEXT,
                    login_masked TEXT,
                    account_currency TEXT DEFAULT 'USD',
                    swap_long REAL DEFAULT 0.0,
                    swap_short REAL DEFAULT 0.0,
                    swap_mode INTEGER DEFAULT 0,
                    swap_rollover3days INTEGER DEFAULT 3,
                    spread_points REAL DEFAULT 0.0,
                    last_bid REAL DEFAULT 0.0,
                    last_ask REAL DEFAULT 0.0,
                    last_h4_bar_utc TEXT,
                    last_d1_bar_utc TEXT,
                    last_h4_spread_atr REAL,
                    last_d1_spread_atr REAL
                );

                CREATE TABLE IF NOT EXISTS positions (
                    position_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    sleeve TEXT NOT NULL,
                    ticket INTEGER,
                    magic INTEGER NOT NULL,
                    direction TEXT NOT NULL,
                    signal_bar_time_utc TEXT NOT NULL,
                    entry_time_utc TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    lot REAL NOT NULL,
                    weight REAL NOT NULL,
                    initial_sl REAL NOT NULL,
                    sl_price REAL NOT NULL,
                    trailing_sl REAL NOT NULL,
                    extreme_price REAL NOT NULL,
                    initial_risk_money REAL NOT NULL,
                    entry_spread_points REAL NOT NULL DEFAULT 0.0,
                    slippage_points REAL NOT NULL DEFAULT 0.0,
                    swap_accrued_money REAL NOT NULL DEFAULT 0.0,
                    unrealized_pnl_money REAL NOT NULL DEFAULT 0.0,
                    last_swap_date_utc TEXT,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    UNIQUE(run_id, sleeve, signal_bar_time_utc),
                    FOREIGN KEY (run_id) REFERENCES runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS trades (
                    trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    sleeve TEXT NOT NULL,
                    ticket INTEGER,
                    direction TEXT NOT NULL,
                    signal_bar_time_utc TEXT NOT NULL,
                    entry_time_utc TEXT NOT NULL,
                    exit_time_utc TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    exit_price REAL NOT NULL,
                    lot REAL NOT NULL,
                    weight REAL NOT NULL,
                    sl_price REAL NOT NULL,
                    trailing_sl REAL NOT NULL,
                    initial_risk_money REAL NOT NULL,
                    spread_points REAL NOT NULL DEFAULT 0.0,
                    slippage_points REAL NOT NULL DEFAULT 0.0,
                    swap_money REAL NOT NULL DEFAULT 0.0,
                    pnl_money REAL NOT NULL,
                    r_multiple REAL NOT NULL,
                    exit_reason TEXT NOT NULL,
                    UNIQUE(run_id, sleeve, signal_bar_time_utc),
                    FOREIGN KEY (run_id) REFERENCES runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS equity_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    timestamp_utc TEXT NOT NULL,
                    equity REAL NOT NULL,
                    balance REAL NOT NULL,
                    unrealized_pnl REAL NOT NULL DEFAULT 0.0,
                    swap_accrued REAL NOT NULL DEFAULT 0.0,
                    peak_equity REAL NOT NULL,
                    drawdown_pct REAL NOT NULL DEFAULT 0.0,
                    bid REAL,
                    ask REAL,
                    spread_points REAL,
                    h4_spread_atr REAL,
                    d1_spread_atr REAL,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS events_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    timestamp_utc TEXT NOT NULL,
                    level TEXT NOT NULL DEFAULT 'INFO',
                    sleeve TEXT NOT NULL DEFAULT 'SYSTEM',
                    event_type TEXT NOT NULL,
                    bar_time_utc TEXT,
                    message TEXT NOT NULL,
                    payload_json TEXT,
                    FOREIGN KEY (run_id) REFERENCES runs(run_id)
                );

                CREATE TABLE IF NOT EXISTS processed_bars (
                    run_id TEXT NOT NULL,
                    sleeve TEXT NOT NULL,
                    bar_time_utc TEXT NOT NULL,
                    processed_at_utc TEXT NOT NULL,
                    PRIMARY KEY (run_id, sleeve, bar_time_utc),
                    FOREIGN KEY (run_id) REFERENCES runs(run_id)
                );
                """
            )

    def get_or_create_run(
        self,
        run_id: str,
        mode: str,
        symbol: str,
        initial_equity: float,
        strategy_version: str = "Frozen v2.0",
        freeze_commit: str = "4b57366",
        account_currency: str = "USD",
    ) -> dict[str, Any]:
        now = utc_now_iso()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if row is not None:
                return dict(row)
            conn.execute(
                """
                INSERT INTO runs (
                    run_id, started_at_utc, updated_at_utc, mode, symbol,
                    strategy_version, freeze_commit, initial_equity, balance,
                    current_equity, peak_equity, account_currency
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, now, now, mode, symbol,
                    strategy_version, freeze_commit,
                    float(initial_equity), float(initial_equity),
                    float(initial_equity), float(initial_equity),
                    account_currency,
                ),
            )
            created = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            return dict(created)

    def update_run_fields(self, run_id: str, **fields: Any) -> None:
        if not fields:
            return
        fields["updated_at_utc"] = utc_now_iso()
        allowed = {
            "updated_at_utc", "balance", "current_equity", "peak_equity",
            "max_drawdown_pct", "kill_switch_active", "kill_switch_reason",
            "server", "login_masked", "account_currency", "swap_long",
            "swap_short", "swap_mode", "swap_rollover3days", "spread_points",
            "last_bid", "last_ask", "last_h4_bar_utc", "last_d1_bar_utc",
            "last_h4_spread_atr", "last_d1_spread_atr",
        }
        clean = {k: v for k, v in fields.items() if k in allowed}
        if not clean:
            return
        assignments = ", ".join(f"{k} = ?" for k in clean)
        values = list(clean.values()) + [run_id]
        with self._connect() as conn:
            conn.execute(f"UPDATE runs SET {assignments} WHERE run_id = ?", values)

    def is_bar_processed(self, run_id: str, sleeve: str, bar_time_utc: str) -> bool:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT 1 FROM processed_bars WHERE run_id = ? AND sleeve = ? AND bar_time_utc = ?",
                (run_id, sleeve, bar_time_utc),
            ).fetchone()
            return row is not None

    def mark_bar_processed(self, run_id: str, sleeve: str, bar_time_utc: str) -> bool:
        with self._connect() as conn:
            try:
                conn.execute(
                    """
                    INSERT INTO processed_bars (run_id, sleeve, bar_time_utc, processed_at_utc)
                    VALUES (?, ?, ?, ?)
                    """,
                    (run_id, sleeve, bar_time_utc, utc_now_iso()),
                )
                return True
            except sqlite3.IntegrityError:
                return False

    def get_open_position(self, run_id: str, sleeve: str) -> dict[str, Any] | None:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT * FROM positions WHERE run_id = ? AND sleeve = ? AND status = 'OPEN' ORDER BY position_id DESC LIMIT 1",
                (run_id, sleeve),
            ).fetchone()
            return dict(row) if row is not None else None

    def get_open_positions(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT * FROM positions WHERE run_id = ? AND status = 'OPEN' ORDER BY sleeve ASC",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def insert_position(
        self,
        run_id: str,
        sleeve: str,
        magic: int,
        direction: str,
        signal_bar_time_utc: str,
        entry_time_utc: str,
        entry_price: float,
        lot: float,
        weight: float,
        initial_sl: float,
        sl_price: float,
        trailing_sl: float,
        extreme_price: float,
        initial_risk_money: float,
        entry_spread_points: float,
        slippage_points: float,
        last_swap_date_utc: str,
        ticket: int | None = None,
    ) -> int | None:
        with self._connect() as conn:
            try:
                cur = conn.execute(
                    """
                    INSERT INTO positions (
                        run_id, sleeve, ticket, magic, direction, signal_bar_time_utc,
                        entry_time_utc, entry_price, lot, weight, initial_sl, sl_price,
                        trailing_sl, extreme_price, initial_risk_money, entry_spread_points,
                        slippage_points, swap_accrued_money, unrealized_pnl_money,
                        last_swap_date_utc, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0.0, 0.0, ?, 'OPEN')
                    """,
                    (
                        run_id, sleeve, ticket, int(magic), direction, signal_bar_time_utc,
                        entry_time_utc, float(entry_price), float(lot), float(weight),
                        float(initial_sl), float(sl_price), float(trailing_sl),
                        float(extreme_price), float(initial_risk_money),
                        float(entry_spread_points), float(slippage_points), last_swap_date_utc,
                    ),
                )
                return int(cur.lastrowid)
            except sqlite3.IntegrityError:
                return None

    def update_position_state(
        self,
        position_id: int,
        sl_price: float,
        trailing_sl: float,
        extreme_price: float,
        swap_accrued_money: float,
        unrealized_pnl_money: float,
        last_swap_date_utc: str,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE positions
                SET sl_price = ?, trailing_sl = ?, extreme_price = ?,
                    swap_accrued_money = ?, unrealized_pnl_money = ?, last_swap_date_utc = ?
                WHERE position_id = ?
                """,
                (
                    float(sl_price), float(trailing_sl), float(extreme_price),
                    float(swap_accrued_money), float(unrealized_pnl_money),
                    last_swap_date_utc, int(position_id),
                ),
            )

    def close_position_and_record_trade(
        self,
        position_id: int,
        exit_time_utc: str,
        exit_price: float,
        exit_reason: str,
        pnl_money: float,
        r_multiple: float,
        spread_points: float,
        slippage_points: float,
        swap_money: float,
        trailing_sl: float,
    ) -> int | None:
        with self._connect() as conn:
            pos = conn.execute(
                "SELECT * FROM positions WHERE position_id = ?",
                (int(position_id),),
            ).fetchone()
            if pos is None:
                return None
            conn.execute(
                "UPDATE positions SET status = 'CLOSED', trailing_sl = ?, swap_accrued_money = ?, unrealized_pnl_money = 0.0 WHERE position_id = ?",
                (float(trailing_sl), float(swap_money), int(position_id)),
            )
            try:
                cur = conn.execute(
                    """
                    INSERT INTO trades (
                        run_id, sleeve, ticket, direction, signal_bar_time_utc,
                        entry_time_utc, exit_time_utc, entry_price, exit_price,
                        lot, weight, sl_price, trailing_sl, initial_risk_money,
                        spread_points, slippage_points, swap_money, pnl_money,
                        r_multiple, exit_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pos["run_id"], pos["sleeve"], pos["ticket"], pos["direction"],
                        pos["signal_bar_time_utc"], pos["entry_time_utc"], exit_time_utc,
                        float(pos["entry_price"]), float(exit_price),
                        float(pos["lot"]), float(pos["weight"]),
                        float(pos["initial_sl"]), float(trailing_sl),
                        float(pos["initial_risk_money"]),
                        float(spread_points), float(slippage_points),
                        float(swap_money), float(pnl_money), float(r_multiple), exit_reason,
                    ),
                )
                return int(cur.lastrowid)
            except sqlite3.IntegrityError:
                return None

    def record_equity_snapshot(
        self,
        run_id: str,
        equity: float,
        balance: float,
        unrealized_pnl: float,
        swap_accrued: float,
        peak_equity: float,
        drawdown_pct: float,
        bid: float | None = None,
        ask: float | None = None,
        spread_points: float | None = None,
        h4_spread_atr: float | None = None,
        d1_spread_atr: float | None = None,
        timestamp_utc: str | None = None,
    ) -> None:
        ts = timestamp_utc or utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO equity_snapshots (
                    run_id, timestamp_utc, equity, balance, unrealized_pnl,
                    swap_accrued, peak_equity, drawdown_pct, bid, ask,
                    spread_points, h4_spread_atr, d1_spread_atr
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, ts, float(equity), float(balance), float(unrealized_pnl),
                    float(swap_accrued), float(peak_equity), float(drawdown_pct),
                    bid, ask, spread_points, h4_spread_atr, d1_spread_atr,
                ),
            )

    def log_event(
        self,
        run_id: str,
        event_type: str,
        message: str,
        level: str = "INFO",
        sleeve: str = "SYSTEM",
        bar_time_utc: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO events_log (
                    run_id, timestamp_utc, level, sleeve, event_type,
                    bar_time_utc, message, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id, utc_now_iso(), level, sleeve, event_type, bar_time_utc,
                    message, json.dumps(payload) if payload is not None else None,
                ),
            )

    def get_latest_run(self, run_id: str | None = None) -> dict[str, Any] | None:
        if not self.db_path.is_file():
            return None
        with self._connect(readonly=True) as conn:
            if run_id:
                row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            else:
                row = conn.execute("SELECT * FROM runs ORDER BY updated_at_utc DESC LIMIT 1").fetchone()
            return dict(row) if row is not None else None

    def get_realized_totals(self, run_id: str) -> dict[str, float]:
        with self._connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(pnl_money), 0.0) AS pnl, COALESCE(SUM(swap_money), 0.0) AS swap, COUNT(*) AS n FROM trades WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            return {"pnl_money": float(row["pnl"]), "swap_money": float(row["swap"]), "count": int(row["n"])}

    def list_trades(
        self,
        run_id: str | None = None,
        sleeve: str = "ALL",
        direction: str = "ALL",
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if run_id:
            clauses.append("run_id = ?")
            params.append(run_id)
        if sleeve and sleeve.upper() != "ALL":
            clauses.append("sleeve = ?")
            params.append(sleeve.upper())
        if direction and direction.upper() != "ALL":
            clauses.append("direction = ?")
            params.append(direction.upper())
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(int(limit), 1000)))
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                f"SELECT * FROM trades {where_sql} ORDER BY exit_time_utc DESC, trade_id DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def list_events(self, run_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        params: list[Any] = []
        where_sql = ""
        if run_id:
            where_sql = "WHERE run_id = ?"
            params.append(run_id)
        params.append(max(1, min(int(limit), 500)))
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                f"SELECT * FROM events_log {where_sql} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def list_equity_snapshots(self, run_id: str | None = None, limit: int = 2000) -> list[dict[str, Any]]:
        if not self.db_path.is_file():
            return []
        params: list[Any] = []
        where_sql = ""
        if run_id:
            where_sql = "WHERE run_id = ?"
            params.append(run_id)
        params.append(max(1, min(int(limit), 10_000)))
        with self._connect(readonly=True) as conn:
            rows = conn.execute(
                f"SELECT * FROM (SELECT * FROM equity_snapshots {where_sql} ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
                params,
            ).fetchall()
            return [dict(r) for r in rows]

    def compute_audit_stats(self, run_id: str | None = None) -> dict[str, Any]:
        trades = self.list_trades(run_id=run_id, limit=1000)

        def _summarize(items: list[dict[str, Any]]) -> dict[str, Any]:
            if not items:
                return {
                    "trades": 0,
                    "wins": 0,
                    "losses": 0,
                    "win_rate_pct": 0.0,
                    "profit_factor": None,
                    "expectancy_r": 0.0,
                    "realized_pnl": 0.0,
                    "swap_total": 0.0,
                }
            pnls = [float(x["pnl_money"]) for x in items]
            rs = [float(x["r_multiple"]) for x in items]
            swaps = [float(x["swap_money"]) for x in items]
            wins = [p for p in pnls if p > 0]
            losses = [p for p in pnls if p <= 0]
            gp = sum(wins)
            gl = abs(sum(losses))
            pf: float | None
            if gl > 0:
                pf = round(gp / gl, 3)
            elif gp > 0:
                pf = None  # Infinite PF (no losses yet)
            else:
                pf = 0.0
            return {
                "trades": len(items),
                "wins": len(wins),
                "losses": len(losses),
                "win_rate_pct": round((len(wins) / len(items)) * 100.0, 2),
                "profit_factor": pf,
                "expectancy_r": round(sum(rs) / len(rs), 3),
                "realized_pnl": round(sum(pnls), 2),
                "swap_total": round(sum(swaps), 2),
            }

        return {
            "overall": _summarize(trades),
            "V2A_H4": _summarize([t for t in trades if t["sleeve"] == "V2A_H4"]),
            "V2B_D1": _summarize([t for t in trades if t["sleeve"] == "V2B_D1"]),
        }

    def export_journal_markdown(
        self,
        run_id: str,
        out_dir: Path = DEFAULT_JOURNAL_DIR,
    ) -> Path:
        run = self.get_latest_run(run_id)
        if run is None:
            raise ValueError(f"Run ID tidak ditemukan: {run_id}")
        out_dir.mkdir(parents=True, exist_ok=True)
        audit = self.compute_audit_stats(run_id)
        trades = self.list_trades(run_id=run_id, limit=500)
        init_eq = float(run["initial_equity"])
        cur_eq = float(run["current_equity"])
        roi_pct = ((cur_eq / init_eq) - 1.0) * 100.0 if init_eq > 0 else 0.0
        swap_free = (float(run["swap_long"] or 0.0) == 0.0) and (float(run["swap_short"] or 0.0) == 0.0)

        swap_label = (
            "Swap-Free (0.0)"
            if swap_free
            else f"swap_long={run['swap_long']}, swap_short={run['swap_short']}, mode={run['swap_mode']}"
        )

        lines = [
            "---",
            f'title: "Jurnal Forward Test — {run_id}"',
            f"date: {datetime.now(timezone.utc).strftime('%Y-%m-%d')}",
            f"mode: {run['mode']}",
            f"symbol: {run['symbol']}",
            "---",
            "",
            f"# Jurnal Forward Test `Frozen v2.0` — `{run_id}`",
            "",
            f"- **Mode**: `{run['mode']}` | **Simbol**: `{run['symbol']}` | **Server**: `{run['server']}` (`{run['login_masked']}`)",
            f"- **Swap Status**: `{swap_label}`",
            f"- **Equity**: `{cur_eq:,.2f}` (awal `{init_eq:,.2f}`, ROI `{roi_pct:+.2f}%`) | **Max DD**: `{float(run['max_drawdown_pct']):.2f}%` | **Kill Switch**: `{'HALTED' if run['kill_switch_active'] else 'SAFE'}`",
            f"- **Update terakhir (UTC)**: `{run['updated_at_utc']}`",
            "",
            "## Ringkasan Audit per Sleeve",
            "",
            "| Sleeve | Trades | Win Rate | Profit Factor | Expectancy (R) | Realized PnL | Swap |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for key in ("overall", "V2A_H4", "V2B_D1"):
            s = audit[key]
            pf_str = "∞" if (s["profit_factor"] is None and s["wins"] > 0) else ("—" if s["profit_factor"] is None else f"{s['profit_factor']:.3f}")
            lines.append(
                f"| `{key}` | `{s['trades']}` | `{s['win_rate_pct']:.1f}%` | `{pf_str}` | `{s['expectancy_r']:+.3f}R` | `{s['realized_pnl']:+.2f}` | `{s['swap_total']:+.2f}` |"
            )

        lines.extend(["", "## Riwayat Trade", ""])
        if not trades:
            lines.append("_Belum ada trade tertutup._")
        else:
            lines.append("| Sleeve | Dir | Entry (UTC) | Exit (UTC) | Lot | PnL | R | Swap | Exit |")
            lines.append("| --- | :---: | --- | --- | ---: | ---: | ---: | ---: | --- |")
            for t in trades:
                lines.append(
                    f"| `{t['sleeve']}` | `{t['direction']}` | `{t['entry_time_utc'][:16]}` | `{t['exit_time_utc'][:16]}` | `{t['lot']:.2f}` | `{t['pnl_money']:+.2f}` | `{t['r_multiple']:+.3f}R` | `{t['swap_money']:+.2f}` | `{t['exit_reason']}` |"
                )

        safe_name = run_id.replace(":", "-").replace("/", "_")
        out_path = out_dir / f"{safe_name}.md"
        out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return out_path
