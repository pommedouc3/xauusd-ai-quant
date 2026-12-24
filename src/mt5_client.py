"""Read-only MetaTrader 5 client for verifying Exness Demo access and fetching XAUUSD OHLCV data.

Safety guarantees:
- Strictly read-only: contains NO order execution, modification, or closing functions.
- Defaults to ``TRADING_MODE=DEMO`` and fails closed unless BOTH ``TRADING_MODE == "DEMO"``
  and ``mt5.account_info().trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO``.
- Never prints or logs ``MT5_PASSWORD`` or other credentials.
- Always calls ``mt5.shutdown()`` in a ``finally`` block.
"""

from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5
import pandas as pd
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"

DEFAULT_SYMBOL = "XAUUSDm"
DEFAULT_TRADING_MODE = "DEMO"
TARGET_BARS = 10_000
FALLBACK_BAR_COUNTS = (TARGET_BARS, 5_000, 2_000, 1_000, 500)

CONTRACT_SPEC_FIELDS = (
    "digits",
    "point",
    "spread",
    "trade_contract_size",
    "trade_tick_value",
    "trade_tick_size",
    "volume_min",
    "volume_step",
    "currency_profit",
)

TIMEFRAME_SPECS: tuple[tuple[str, int, str], ...] = (
    ("M15", mt5.TIMEFRAME_M15, "xauusd_m15.csv"),
    ("H1", mt5.TIMEFRAME_H1, "xauusd_h1.csv"),
)

DEFAULT_MULTIYEAR_START_YEAR = 2018
MULTIYEAR_H1_FILENAME = "xauusd_h1_multiyear.csv"
LARGE_GAP_HOURS_THRESHOLD = 120.0  # >5 calendar days flags non-weekend gaps


@dataclass(frozen=True)
class MT5Config:
    """Configuration loaded from environment variables / ``.env``."""

    login: int
    password: str
    server: str
    symbol: str
    trading_mode: str

    def __repr__(self) -> str:
        masked_login = _mask_login(self.login)
        return (
            f"MT5Config(login={masked_login!r}, password='***', "
            f"server={self.server!r}, symbol={self.symbol!r}, "
            f"trading_mode={self.trading_mode!r})"
        )


def _mask_login(login: int) -> str:
    text = str(login)
    if len(text) <= 4:
        return "*" * len(text)
    return f"{'*' * (len(text) - 4)}{text[-4:]}"


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Variabel environment wajib '{name}' belum diisi di {ENV_PATH}.")
    return value


def load_config(env_path: Path = ENV_PATH) -> MT5Config:
    """Load MT5 configuration from ``.env`` without printing secrets."""
    if not env_path.is_file():
        raise FileNotFoundError(
            f"File konfigurasi '{env_path}' tidak ditemukan. "
            "Salin '.env.example' menjadi '.env' dan isi kredensial akun MT5 Demo."
        )

    load_dotenv(dotenv_path=env_path, override=False)

    trading_mode = os.getenv("TRADING_MODE", DEFAULT_TRADING_MODE).strip().upper()
    if not trading_mode:
        trading_mode = DEFAULT_TRADING_MODE

    if trading_mode != "DEMO":
        raise RuntimeError(
            f"DITOLAK (fail-closed): TRADING_MODE='{trading_mode}'. "
            "Skrip Fase 1 hanya diizinkan pada mode 'DEMO'."
        )

    raw_login = _require_env("MT5_LOGIN")
    try:
        login = int(raw_login)
    except ValueError as exc:
        raise ValueError("Variabel 'MT5_LOGIN' harus berupa angka integer.") from exc

    password = _require_env("MT5_PASSWORD")
    server = _require_env("MT5_SERVER")
    symbol = os.getenv("MT5_SYMBOL", DEFAULT_SYMBOL).strip() or DEFAULT_SYMBOL

    return MT5Config(
        login=login,
        password=password,
        server=server,
        symbol=symbol,
        trading_mode=trading_mode,
    )


def _ensure_demo_account(account_info: Any, expected_config: MT5Config) -> None:
    """Fail-closed check that active MT5 account is a Demo account matching config."""
    if expected_config.trading_mode != "DEMO":
        raise RuntimeError(
            f"DITOLAK (fail-closed): TRADING_MODE='{expected_config.trading_mode}' != 'DEMO'."
        )

    if account_info is None:
        raise RuntimeError(f"Gagal membaca account_info(): {mt5.last_error()}")

    if account_info.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO:
        raise RuntimeError(
            "DITOLAK (fail-closed): akun MT5 yang terhubung BUKAN akun DEMO "
            f"(trade_mode={account_info.trade_mode}). Koneksi segera ditutup."
        )

    if account_info.login != expected_config.login:
        raise RuntimeError(
            "DITOLAK (fail-closed): login akun MT5 aktif "
            f"({_mask_login(account_info.login)}) tidak cocok dengan MT5_LOGIN di .env "
            f"({_mask_login(expected_config.login)})."
        )

    if account_info.server.strip().lower() != expected_config.server.strip().lower():
        raise RuntimeError(
            "DITOLAK (fail-closed): server akun MT5 aktif "
            f"('{account_info.server}') tidak cocok dengan MT5_SERVER di .env "
            f"('{expected_config.server}')."
        )


def _connect_and_verify_demo(config: MT5Config) -> Any:
    """Initialize MT5 terminal, log in if needed, and verify Demo account safety."""
    if not mt5.initialize():
        raise RuntimeError(f"mt5.initialize() gagal: {mt5.last_error()}")

    account_info = mt5.account_info()
    needs_login = (
        account_info is None
        or account_info.login != config.login
        or account_info.server.strip().lower() != config.server.strip().lower()
    )
    if needs_login:
        logged_in = mt5.login(
            login=config.login,
            password=config.password,
            server=config.server,
        )
        if not logged_in:
            raise RuntimeError(
                "mt5.login() gagal untuk server "
                f"'{config.server}' (login {_mask_login(config.login)}): {mt5.last_error()}"
            )
        account_info = mt5.account_info()

    _ensure_demo_account(account_info, config)
    return account_info


def _get_symbol_specs(symbol: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Activate symbol via symbol_select and return contract specs + latest tick snapshot."""
    if not mt5.symbol_select(symbol, True):
        raise RuntimeError(
            f"mt5.symbol_select('{symbol}', True) gagal: {mt5.last_error()}. "
            "Pastikan simbol tersedia di Market Watch akun Exness."
        )

    info = mt5.symbol_info(symbol)
    if info is None:
        raise RuntimeError(f"mt5.symbol_info('{symbol}') mengembalikan None: {mt5.last_error()}")

    specs = {field: getattr(info, field) for field in CONTRACT_SPEC_FIELDS}
    tick = mt5.symbol_info_tick(symbol)
    tick_snapshot: dict[str, Any] = {}
    if tick is not None:
        tick_snapshot = {
            "time_utc": pd.to_datetime(tick.time, unit="s", utc=True).isoformat(),
            "bid": tick.bid,
            "ask": tick.ask,
            "spread_price": round(tick.ask - tick.bid, int(info.digits)),
            "spread_points_from_tick": (
                round((tick.ask - tick.bid) / info.point, 2) if info.point > 0 else None
            ),
        }
    return specs, tick_snapshot


def _normalize_rates_df(rates: Any) -> pd.DataFrame:
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    df = df.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)

    ordered_cols = [
        "time",
        "open",
        "high",
        "low",
        "close",
        "tick_volume",
        "spread",
        "real_volume",
    ]
    existing_cols = [col for col in ordered_cols if col in df.columns]
    return df[existing_cols]


def _fetch_closed_bars(symbol: str, timeframe_const: int, target_bars: int = TARGET_BARS) -> pd.DataFrame:
    """Fetch closed OHLCV bars (starting at pos=1 to exclude the live forming candle)."""
    counts_to_try = [target_bars] + [c for c in FALLBACK_BAR_COUNTS if c < target_bars]
    rates = None
    for count in counts_to_try:
        rates = mt5.copy_rates_from_pos(symbol, timeframe_const, 1, count)
        if rates is not None and len(rates) > 0:
            break

    if rates is None or len(rates) == 0:
        raise RuntimeError(
            f"Gagal menarik data historis untuk '{symbol}' (last_error={mt5.last_error()})."
        )

    return _normalize_rates_df(rates)


def _audit_multiyear_df(df: pd.DataFrame) -> dict[str, Any]:
    """Compute per-year bar counts, price range, spread completeness, and large gaps."""
    years: list[dict[str, Any]] = []
    for year, g in df.groupby(df["time"].dt.year, sort=True):
        sp = g["spread"]
        years.append(
            {
                "year": int(year),
                "bars": int(len(g)),
                "start_utc": g["time"].iloc[0].isoformat(),
                "end_utc": g["time"].iloc[-1].isoformat(),
                "close_min": round(float(g["close"].min()), 3),
                "close_max": round(float(g["close"].max()), 3),
                "spread_non_null": int(sp.notna().sum()),
                "spread_zero_count": int((sp == 0).sum()),
                "spread_median": round(float(sp.median()), 1),
                "spread_p95": round(float(sp.quantile(0.95)), 1),
                "spread_max": int(sp.max()),
            }
        )

    diffs_hours = df["time"].diff().dt.total_seconds() / 3600.0
    gap_idx = diffs_hours[diffs_hours > LARGE_GAP_HOURS_THRESHOLD].sort_values(ascending=False)
    large_gaps = [
        {
            "prev_bar_utc": df["time"].iloc[int(i) - 1].isoformat(),
            "next_bar_utc": df["time"].iloc[int(i)].isoformat(),
            "gap_hours": round(float(diffs_hours.iloc[int(i)]), 1),
            "gap_days": round(float(diffs_hours.iloc[int(i)]) / 24.0, 1),
        }
        for i in gap_idx.index[:15]
    ]

    return {
        "total_bars": int(len(df)),
        "start_utc": df["time"].iloc[0].isoformat(),
        "end_utc": df["time"].iloc[-1].isoformat(),
        "years": years,
        "large_gap_count": int(len(gap_idx)),
        "large_gaps_top15": large_gaps,
    }


def run_multiyear_h1_fetch(
    start_year: int = DEFAULT_MULTIYEAR_START_YEAR,
    env_path: Path = ENV_PATH,
    data_dir: Path = DATA_DIR,
    filename: str = MULTIYEAR_H1_FILENAME,
) -> dict[str, Any]:
    """Fetch multi-year closed H1 bars in yearly chunks via ``copy_rates_range`` (read-only)."""
    config = load_config(env_path)
    output_path = data_dir / filename
    result: dict[str, Any] = {
        "trading_mode": config.trading_mode,
        "symbol": config.symbol,
        "output_path": str(output_path.relative_to(PROJECT_ROOT)),
        "chunk_status": [],
    }

    try:
        account_info = _connect_and_verify_demo(config)
        terminal_info = mt5.terminal_info()
        result["account"] = {
            "login_masked": _mask_login(account_info.login),
            "server": account_info.server,
            "trade_mode": "DEMO",
            "company": account_info.company,
        }
        result["terminal"] = {
            "connected": bool(terminal_info.connected) if terminal_info else False,
            "name": terminal_info.name if terminal_info else "unknown",
            "build": terminal_info.build if terminal_info else None,
        }

        specs, _ = _get_symbol_specs(config.symbol)
        result["symbol_specs"] = specs

        # Identify the latest closed H1 bar timestamp so we never store the live forming candle.
        latest_closed_rates = mt5.copy_rates_from_pos(config.symbol, mt5.TIMEFRAME_H1, 1, 1)
        if latest_closed_rates is None or len(latest_closed_rates) == 0:
            raise RuntimeError(f"Gagal membaca bar H1 tertutup terakhir: {mt5.last_error()}")
        last_closed_ts = pd.to_datetime(int(latest_closed_rates[0]["time"]), unit="s", utc=True)
        last_closed_dt = last_closed_ts.to_pydatetime()

        frames: list[pd.DataFrame] = []
        for year in range(start_year, last_closed_dt.year + 1):
            chunk_start = datetime(year, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
            chunk_end = min(datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc), last_closed_dt)
            rates = mt5.copy_rates_range(config.symbol, mt5.TIMEFRAME_H1, chunk_start, chunk_end)
            if rates is None or len(rates) == 0:
                result["chunk_status"].append(
                    {"year": year, "bars": 0, "note": f"kosong / tidak tersedia (last_error={mt5.last_error()})"}
                )
                continue
            chunk_df = _normalize_rates_df(rates)
            frames.append(chunk_df)
            result["chunk_status"].append(
                {
                    "year": year,
                    "bars": int(len(chunk_df)),
                    "start_utc": chunk_df["time"].iloc[0].isoformat(),
                    "end_utc": chunk_df["time"].iloc[-1].isoformat(),
                }
            )

        if not frames:
            raise RuntimeError(f"Tidak ada data H1 multi-tahun yang berhasil ditarik untuk '{config.symbol}'.")

        full_df = pd.concat(frames, ignore_index=True)
        full_df = full_df.loc[full_df["time"] <= last_closed_ts]
        full_df = full_df.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)

        data_dir.mkdir(parents=True, exist_ok=True)
        full_df.to_csv(output_path, index=False)
        result["audit"] = _audit_multiyear_df(full_df)
    finally:
        mt5.shutdown()

    return result


def run_phase1_fetch(
    env_path: Path = ENV_PATH,
    data_dir: Path = DATA_DIR,
    target_bars: int = TARGET_BARS,
) -> dict[str, Any]:
    """Run read-only Demo verification, inspect symbol specs, and save M15/H1 CSV files."""
    config = load_config(env_path)
    result: dict[str, Any] = {
        "trading_mode": config.trading_mode,
        "symbol": config.symbol,
        "datasets": [],
    }

    try:
        account_info = _connect_and_verify_demo(config)
        terminal_info = mt5.terminal_info()

        result["account"] = {
            "login_masked": _mask_login(account_info.login),
            "server": account_info.server,
            "trade_mode": "DEMO",
            "currency": account_info.currency,
            "leverage": account_info.leverage,
            "balance": account_info.balance,
            "company": account_info.company,
        }
        result["terminal"] = {
            "connected": bool(terminal_info.connected) if terminal_info else False,
            "name": terminal_info.name if terminal_info else "unknown",
            "build": terminal_info.build if terminal_info else None,
        }

        specs, tick_snapshot = _get_symbol_specs(config.symbol)
        result["symbol_specs"] = specs
        result["latest_tick"] = tick_snapshot

        data_dir.mkdir(parents=True, exist_ok=True)
        for label, tf_const, filename in TIMEFRAME_SPECS:
            df = _fetch_closed_bars(config.symbol, tf_const, target_bars=target_bars)
            output_path = data_dir / filename
            df.to_csv(output_path, index=False)

            result["datasets"].append(
                {
                    "timeframe": label,
                    "path": str(output_path.relative_to(PROJECT_ROOT)),
                    "bars": int(len(df)),
                    "start_utc": df["time"].iloc[0].isoformat(),
                    "end_utc": df["time"].iloc[-1].isoformat(),
                    "last_bar_spread": int(df["spread"].iloc[-1]) if "spread" in df.columns else None,
                    "median_spread": float(df["spread"].median()) if "spread" in df.columns else None,
                }
            )
    finally:
        mt5.shutdown()

    return result


def _print_summary(summary: dict[str, Any]) -> None:
    account = summary["account"]
    terminal = summary["terminal"]
    specs = summary["symbol_specs"]
    tick = summary["latest_tick"]

    print("=== STATUS AKUN MT5 (READ-ONLY) ===")
    print(f"TRADING_MODE : {summary['trading_mode']}")
    print(f"Account Mode : {account['trade_mode']} (verified)")
    print(f"Login        : {account['login_masked']}")
    print(f"Server       : {account['server']}")
    print(f"Company      : {account['company']}")
    print(f"Currency     : {account['currency']} | Leverage: 1:{account['leverage']}")
    print(f"Terminal     : {terminal['name']} (build {terminal['build']}, connected={terminal['connected']})")

    print(f"\n=== SPESIFIKASI SIMBOL {summary['symbol']} ===")
    for field in CONTRACT_SPEC_FIELDS:
        print(f"{field:<20}: {specs[field]}")

    if tick:
        print("\n=== TICK TERAKHIR ===")
        print(f"time_utc             : {tick['time_utc']}")
        print(f"bid / ask            : {tick['bid']} / {tick['ask']}")
        print(
            f"spread_price / pts   : {tick['spread_price']} "
            f"({tick['spread_points_from_tick']} pts)"
        )

    print("\n=== DATASET HISTORIS (CLOSED BARS, START_POS=1, UTC) ===")
    for ds in summary["datasets"]:
        print(
            f"[{ds['timeframe']}] {ds['bars']} bar | {ds['start_utc']} -> {ds['end_utc']} | "
            f"last_bar_spread={ds['last_bar_spread']} pts | "
            f"median_spread={ds['median_spread']} pts | file={ds['path']}"
        )


def _print_multiyear_summary(summary: dict[str, Any]) -> None:
    account = summary["account"]
    terminal = summary["terminal"]
    audit = summary["audit"]

    print("=== STATUS AKUN MT5 (READ-ONLY, MULTI-YEAR H1) ===")
    print(f"TRADING_MODE : {summary['trading_mode']} | Account Mode: {account['trade_mode']} (verified)")
    print(f"Login        : {account['login_masked']} | Server: {account['server']}")
    print(f"Terminal     : {terminal['name']} (build {terminal['build']}, connected={terminal['connected']})")
    print(f"Output File  : {summary['output_path']}")
    print(f"Total Bar H1 : {audit['total_bars']:,} | {audit['start_utc']} -> {audit['end_utc']}")

    print("\n=== STATUS PER BLOK TAHUNAN ===")
    for ch in summary["chunk_status"]:
        if ch["bars"] == 0:
            print(f"  {ch['year']}: 0 bar | {ch['note']}")
        else:
            print(f"  {ch['year']}: {ch['bars']:,} bar | {ch['start_utc']} -> {ch['end_utc']}")

    print("\n=== RINGKASAN HARGA & SPREAD PER TAHUN ===")
    print(f"{'Tahun':<6} {'Bar':>6} {'Close Min':>11} {'Close Max':>11} {'Spr NonNull':>12} {'Spr==0':>7} {'Med':>7} {'P95':>7} {'Max':>7}")
    for y in audit["years"]:
        print(
            f"{y['year']:<6} {y['bars']:>6,} {y['close_min']:>11.3f} {y['close_max']:>11.3f} "
            f"{y['spread_non_null']:>12,} {y['spread_zero_count']:>7,} "
            f"{y['spread_median']:>7.1f} {y['spread_p95']:>7.1f} {y['spread_max']:>7,}"
        )

    print(f"\n=== DETEKSI GAP BESAR (> {LARGE_GAP_HOURS_THRESHOLD:.0f} jam / 5 hari kalender) ===")
    print(f"Jumlah gap besar: {audit['large_gap_count']}")
    for g in audit["large_gaps_top15"]:
        print(f"  {g['prev_bar_utc']} -> {g['next_bar_utc']} ({g['gap_hours']} jam / {g['gap_days']} hari)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only MT5 Demo client & XAUUSD fetcher.")
    parser.add_argument(
        "--multiyear-h1",
        action="store_true",
        help="Fetch multi-year closed H1 bars into data/xauusd_h1_multiyear.csv.",
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=DEFAULT_MULTIYEAR_START_YEAR,
        help="Earliest UTC calendar year to request for --multiyear-h1 (default: 2018).",
    )
    args = parser.parse_args()

    if args.multiyear_h1:
        summary = run_multiyear_h1_fetch(start_year=args.start_year)
        _print_multiyear_summary(summary)
    else:
        summary = run_phase1_fetch()
        _print_summary(summary)


if __name__ == "__main__":
    main()
