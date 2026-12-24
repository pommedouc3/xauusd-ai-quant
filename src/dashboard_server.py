"""Read-only FastAPI dashboard server for ``XAUUSD Shadow Desk`` (GET endpoints only).

Never connects to MT5 directly for order execution and exposes zero POST/PUT/DELETE routes.
Reads ``data/runs.db`` in read-only SQLite mode.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

try:
    from .state_store import DEFAULT_DB_PATH, StateStore
except ImportError:
    from state_store import DEFAULT_DB_PATH, StateStore

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = PROJECT_ROOT / "web"


def create_app(db_path: Path | str = DEFAULT_DB_PATH) -> FastAPI:
    store_path = Path(db_path)
    app = FastAPI(title="XAUUSD Shadow Desk", docs_url=None, redoc_url=None)
    app.state.db_path = store_path

    if WEB_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    def _get_store() -> StateStore:
        # Avoid creating empty directories/files when serving GET on an absent DB.
        store = object.__new__(StateStore)
        store.db_path = app.state.db_path
        return store

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {"status": "ok", "db_exists": app.state.db_path.is_file(), "readonly": True}

    @app.get("/api/status")
    def api_status(run_id: str | None = Query(default=None)) -> dict[str, Any]:
        store = _get_store()
        run = store.get_latest_run(run_id)
        if run is None:
            return {
                "has_run": False,
                "message": "Belum ada data run di data/runs.db. Jalankan src/live_runner.py --mode shadow --once.",
                "run": None,
                "kpis": {
                    "equity": 0.0,
                    "initial_equity": 0.0,
                    "roi_pct": 0.0,
                    "realized_pnl": 0.0,
                    "unrealized_pnl": 0.0,
                    "swap_total": 0.0,
                    "win_rate_pct": 0.0,
                    "profit_factor": None,
                    "max_drawdown_pct": 0.0,
                    "kill_switch_active": False,
                    "kill_switch_status": "SAFE",
                },
                "swap_status": {"label": "Unknown", "is_swap_free": None, "swap_long": 0.0, "swap_short": 0.0, "swap_mode": 0},
                "active_positions": {"V2A_H4": None, "V2B_D1": None},
                "audit": store.compute_audit_stats(None),
            }

        rid = str(run["run_id"])
        open_list = store.get_open_positions(rid)
        active_map: dict[str, dict[str, Any] | None] = {"V2A_H4": None, "V2B_D1": None}
        unreal_total = 0.0
        swap_open = 0.0
        for p in open_list:
            active_map[str(p["sleeve"])] = p
            unreal_total += float(p["unrealized_pnl_money"])
            swap_open += float(p["swap_accrued_money"])

        audit = store.compute_audit_stats(rid)
        overall = audit["overall"]
        init_eq = float(run["initial_equity"])
        cur_eq = float(run["current_equity"])
        roi_pct = ((cur_eq / init_eq) - 1.0) * 100.0 if init_eq > 0 else 0.0
        ks_active = bool(run["kill_switch_active"])
        sl = float(run["swap_long"] or 0.0)
        ss = float(run["swap_short"] or 0.0)
        is_swap_free = (sl == 0.0 and ss == 0.0)

        return {
            "has_run": True,
            "run": run,
            "kpis": {
                "equity": round(cur_eq, 2),
                "initial_equity": round(init_eq, 2),
                "roi_pct": round(roi_pct, 2),
                "realized_pnl": round(float(overall["realized_pnl"]), 2),
                "unrealized_pnl": round(unreal_total, 2),
                "swap_total": round(float(overall["swap_total"]) + swap_open, 2),
                "win_rate_pct": overall["win_rate_pct"],
                "profit_factor": overall["profit_factor"],
                "max_drawdown_pct": round(float(run["max_drawdown_pct"]), 2),
                "kill_switch_active": ks_active,
                "kill_switch_status": "HALTED" if ks_active else "SAFE",
                "kill_switch_reason": run["kill_switch_reason"],
            },
            "swap_status": {
                "label": "Swap-Free (0.0)" if is_swap_free else f"L {sl} / S {ss}",
                "is_swap_free": is_swap_free,
                "swap_long": sl,
                "swap_short": ss,
                "swap_mode": int(run["swap_mode"] or 0),
                "swap_rollover3days": int(run["swap_rollover3days"] or 3),
            },
            "active_positions": active_map,
            "audit": audit,
        }

    @app.get("/api/equity")
    def api_equity(
        run_id: str | None = Query(default=None),
        limit: int = Query(default=2000, ge=1, le=10000),
    ) -> dict[str, Any]:
        store = _get_store()
        run = store.get_latest_run(run_id)
        if run is None:
            return {"run_id": None, "points": []}
        pts = store.list_equity_snapshots(run_id=str(run["run_id"]), limit=limit)
        return {"run_id": str(run["run_id"]), "points": pts}

    @app.get("/api/trades")
    def api_trades(
        run_id: str | None = Query(default=None),
        sleeve: str = Query(default="ALL"),
        direction: str = Query(default="ALL"),
        limit: int = Query(default=200, ge=1, le=1000),
    ) -> dict[str, Any]:
        store = _get_store()
        run = store.get_latest_run(run_id)
        if run is None:
            return {"run_id": None, "trades": []}
        trades = store.list_trades(
            run_id=str(run["run_id"]),
            sleeve=sleeve,
            direction=direction,
            limit=limit,
        )
        return {"run_id": str(run["run_id"]), "trades": trades}

    @app.get("/api/events")
    def api_events(
        run_id: str | None = Query(default=None),
        limit: int = Query(default=80, ge=1, le=500),
    ) -> dict[str, Any]:
        store = _get_store()
        run = store.get_latest_run(run_id)
        if run is None:
            return {"run_id": None, "events": []}
        return {"run_id": str(run["run_id"]), "events": store.list_events(run_id=str(run["run_id"]), limit=limit)}

    return app


app = create_app()


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Read-only XAUUSD Shadow Desk web server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    args = parser.parse_args()
    server_app = create_app(args.db_path)
    uvicorn.run(server_app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
