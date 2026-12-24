"""Exploratory Data Analysis (EDA) for historical XAUUSDm OHLCV datasets.

Reads ``data/xauusd_h1.csv`` (primary) and ``data/xauusd_m15.csv`` (supporting),
computes causal intraday volatility/spread profiles, log-return distribution and
autocorrelation diagnostics, monthly regime checks, and a chronological ~70/30
In-Sample / Out-of-Sample split recommendation for H1.

Outputs:
- ``results/eda_session_profile_h1.png``
- ``results/eda_returns_h1.png``
- ``results/eda_m15_profile.png``
- ``results/eda_summary.json``
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RESULTS_DIR = PROJECT_ROOT / "results"

H1_PATH = DATA_DIR / "xauusd_h1.csv"
M15_PATH = DATA_DIR / "xauusd_m15.csv"

POINT_SIZE = 0.001
CONTRACT_SIZE = 100.0
ATR_PERIOD = 14
MAX_ACF_LAG = 10
IS_RATIO_TARGET = 0.70

# Approximate UTC trading session bands for visual reference.
SESSION_BANDS: tuple[tuple[str, float, float, str], ...] = (
    ("Asia", 0.0, 7.0, "#3b82f6"),
    ("London", 7.0, 12.0, "#10b981"),
    ("LDN-NY Overlap", 12.0, 16.0, "#f59e0b"),
    ("New York", 16.0, 21.0, "#ef4444"),
)


def load_ohlcv(path: Path) -> pd.DataFrame:
    """Load and validate an OHLCV CSV exported by ``src/mt5_client.py``."""
    if not path.is_file():
        raise FileNotFoundError(f"Dataset tidak ditemukan: {path}")

    df = pd.read_csv(path)
    required = {"time", "open", "high", "low", "close", "tick_volume", "spread"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Kolom wajib hilang di {path}: {sorted(missing)}")

    df["time"] = pd.to_datetime(df["time"], utc=True)
    df = df.sort_values("time").drop_duplicates(subset=["time"], keep="last").reset_index(drop=True)
    return df


def add_causal_metrics(df: pd.DataFrame, expected_minutes: int) -> pd.DataFrame:
    """Add strictly causal range, Wilder ATR-14, log return, and gap flags."""
    out = df.copy()
    prev_close = out["close"].shift(1)
    bar_diff_min = out["time"].diff().dt.total_seconds() / 60.0

    out["range"] = out["high"] - out["low"]
    out["range_bps"] = (out["range"] / out["close"]) * 10_000.0

    tr_components = pd.concat(
        [
            out["high"] - out["low"],
            (out["high"] - prev_close).abs(),
            (out["low"] - prev_close).abs(),
        ],
        axis=1,
    )
    out["tr"] = tr_components.max(axis=1)
    out["atr14"] = out["tr"].ewm(alpha=1.0 / ATR_PERIOD, adjust=False, min_periods=ATR_PERIOD).mean()
    out["atr14_bps"] = (out["atr14"] / out["close"]) * 10_000.0

    out["log_ret"] = np.log(out["close"] / prev_close)
    out["abs_log_ret"] = out["log_ret"].abs()
    out["bar_gap_min"] = bar_diff_min
    out["is_gap_bar"] = bar_diff_min > (expected_minutes * 1.01)
    out["spread_price"] = out["spread"] * POINT_SIZE
    out["hour_utc"] = out["time"].dt.hour
    out["month_utc"] = out["time"].dt.strftime("%Y-%m")
    return out


def compute_hourly_profile(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate volatility and spread metrics by UTC hour (00-23)."""
    grouped = df.groupby("hour_utc", sort=True)
    profile = pd.DataFrame(
        {
            "bars": grouped["close"].count(),
            "range_mean": grouped["range"].mean(),
            "range_median": grouped["range"].median(),
            "range_bps_median": grouped["range_bps"].median(),
            "atr14_mean": grouped["atr14"].mean(),
            "atr14_median": grouped["atr14"].median(),
            "atr14_bps_median": grouped["atr14_bps"].median(),
            "spread_mean": grouped["spread"].mean(),
            "spread_median": grouped["spread"].median(),
            "spread_p95": grouped["spread"].quantile(0.95),
            "spread_max": grouped["spread"].max(),
            "tick_vol_median": grouped["tick_volume"].median(),
        }
    )
    profile = profile.reindex(range(24))
    profile.index.name = "hour_utc"
    return profile


def compute_monthly_profile(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Track price level, spread, and ATR regime by calendar month (UTC)."""
    grouped = df.groupby("month_utc", sort=True)
    rows: list[dict[str, Any]] = []
    for month, g in grouped:
        rows.append(
            {
                "month": str(month),
                "bars": int(len(g)),
                "close_min": round(float(g["close"].min()), 3),
                "close_max": round(float(g["close"].max()), 3),
                "spread_median": round(float(g["spread"].median()), 1),
                "spread_p95": round(float(g["spread"].quantile(0.95)), 1),
                "atr14_median": round(float(g["atr14"].median()), 3),
                "range_bps_median": round(float(g["range_bps"].median()), 2),
            }
        )
    return rows


def compute_return_stats(df: pd.DataFrame, max_lag: int = MAX_ACF_LAG) -> dict[str, Any]:
    """Compute distribution stats and lag 1..max_lag ACF for returns and |returns|."""
    rets = df["log_ret"].dropna()
    rets_nogap = df.loc[~df["is_gap_bar"], "log_ret"].dropna()
    n = int(len(rets))
    n_nogap = int(len(rets_nogap))
    ci95 = 1.96 / math.sqrt(n)
    ci95_nogap = 1.96 / math.sqrt(n_nogap)

    mean_v = float(rets.mean())
    std_v = float(rets.std(ddof=1))
    z_scores = (rets - mean_v) / std_v
    skew = float((z_scores**3).mean())
    excess_kurt = float((z_scores**4).mean() - 3.0)

    acf_ret = {lag: round(float(rets.autocorr(lag=lag)), 5) for lag in range(1, max_lag + 1)}
    acf_ret_nogap = {
        lag: round(float(rets_nogap.autocorr(lag=lag)), 5) for lag in range(1, max_lag + 1)
    }
    acf_abs = {
        lag: round(float(rets.abs().autocorr(lag=lag)), 5) for lag in range(1, max_lag + 1)
    }

    # Ljung-Box Q statistic for return ACF (df = max_lag; chi2 critical: 5% = 18.307, 1% = 23.209).
    lb_q = float(n * (n + 2) * sum((acf_ret[k] ** 2) / (n - k) for k in range(1, max_lag + 1)))
    lb_q_nogap = float(
        n_nogap
        * (n_nogap + 2)
        * sum((acf_ret_nogap[k] ** 2) / (n_nogap - k) for k in range(1, max_lag + 1))
    )

    quantiles = rets.quantile([0.0, 0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99, 1.0])
    # Estimate observed bars per trading year using dataset span.
    span_days = (df["time"].iloc[-1] - df["time"].iloc[0]).total_seconds() / 86_400.0
    bars_per_year = float(len(df) / span_days * 365.25) if span_days > 0 else 0.0

    return {
        "n_returns": n,
        "n_gap_bars": int(df["is_gap_bar"].sum()),
        "n_returns_nogap": n_nogap,
        "bars_per_year_est": round(bars_per_year, 1),
        "mean_bps": round(mean_v * 10_000.0, 4),
        "std_bps": round(std_v * 10_000.0, 4),
        "ann_vol_pct": round(std_v * math.sqrt(bars_per_year) * 100.0, 2),
        "skew": round(skew, 4),
        "excess_kurtosis": round(excess_kurt, 2),
        "quantiles_bps": {f"p{int(q * 100):02d}": round(float(v * 10_000.0), 2) for q, v in quantiles.items()},
        "ci95": round(ci95, 5),
        "ci95_nogap": round(ci95_nogap, 5),
        "acf_returns": acf_ret,
        "acf_returns_nogap": acf_ret_nogap,
        "acf_abs_returns": acf_abs,
        "ljung_box_q_10": round(lb_q, 2),
        "ljung_box_q_10_nogap": round(lb_q_nogap, 2),
    }


def recommend_h1_split(df_h1: pd.DataFrame, df_m15: pd.DataFrame) -> dict[str, Any]:
    """Find a clean UTC month-start boundary near ~70/30 chronological split for H1."""
    exact_idx = int(round(len(df_h1) * IS_RATIO_TARGET))
    exact_time = df_h1["time"].iloc[exact_idx]

    # Candidate UTC month starts present in data between 60% and 80% of sample.
    month_starts = pd.date_range(
        start=df_h1["time"].iloc[0].normalize().replace(day=1),
        end=df_h1["time"].iloc[-1].normalize().replace(day=1),
        freq="MS",
        tz="UTC",
    )
    candidates: list[dict[str, Any]] = []
    for dt in month_starts:
        is_bars = int((df_h1["time"] < dt).sum())
        ratio = is_bars / len(df_h1)
        if 0.60 <= ratio <= 0.80:
            candidates.append(
                {
                    "boundary_utc": dt.isoformat(),
                    "is_bars": is_bars,
                    "oos_bars": int(len(df_h1) - is_bars),
                    "is_pct": round(ratio * 100.0, 2),
                    "oos_pct": round((1.0 - ratio) * 100.0, 2),
                    "distance_from_70": abs(ratio - IS_RATIO_TARGET),
                }
            )

    chosen = min(candidates, key=lambda c: c["distance_from_70"])
    boundary_ts = pd.Timestamp(chosen["boundary_utc"])

    is_df = df_h1[df_h1["time"] < boundary_ts]
    oos_df = df_h1[df_h1["time"] >= boundary_ts]
    m15_in_is = int((df_m15["time"] < boundary_ts).sum())
    m15_in_oos = int((df_m15["time"] >= boundary_ts).sum())

    return {
        "exact_70pct_index": exact_idx,
        "exact_70pct_time_utc": exact_time.isoformat(),
        "recommended_boundary_utc": chosen["boundary_utc"],
        "embargo_note": "Disarankan buffer/purge minimal 24-48 bar H1 di sekitar batas IS->OOS.",
        "is_start_utc": is_df["time"].iloc[0].isoformat(),
        "is_end_utc": is_df["time"].iloc[-1].isoformat(),
        "is_bars": chosen["is_bars"],
        "is_pct": chosen["is_pct"],
        "oos_start_utc": oos_df["time"].iloc[0].isoformat(),
        "oos_end_utc": oos_df["time"].iloc[-1].isoformat(),
        "oos_bars": chosen["oos_bars"],
        "oos_pct": chosen["oos_pct"],
        "m15_overlap": {
            "m15_in_h1_is_bars": m15_in_is,
            "m15_in_h1_is_pct": round(m15_in_is / len(df_m15) * 100.0, 2),
            "m15_in_h1_oos_bars": m15_in_oos,
            "m15_in_h1_oos_pct": round(m15_in_oos / len(df_m15) * 100.0, 2),
        },
        "candidates_considered": candidates,
    }


def _add_session_shading(ax: plt.Axes, show_labels: bool = False) -> None:
    y_top = ax.get_ylim()[1]
    for name, start, end, color in SESSION_BANDS:
        ax.axvspan(start - 0.5, end - 0.5, color=color, alpha=0.08, zorder=0)
        if show_labels:
            ax.text(
                (start + end - 1.0) / 2.0,
                y_top * 0.97,
                name,
                ha="center",
                va="top",
                fontsize=8.5,
                fontweight="bold",
                color="#374151",
            )


def _setup_style() -> None:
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


def plot_h1_session_profile(profile_h1: pd.DataFrame, out_path: Path, subtitle: str) -> None:
    """Save 3-panel H1 volatility, spread, and bar-count profile by UTC hour."""
    hours = np.arange(24)
    fig, axes = plt.subplots(3, 1, figsize=(11.5, 9.2), sharex=True, gridspec_kw={"height_ratios": [1.3, 1.15, 0.85]})

    # Panel 1: Volatility (Range & ATR-14)
    ax1 = axes[0]
    ax1.bar(hours - 0.18, profile_h1["range_mean"].fillna(0), width=0.36, color="#2563eb", alpha=0.85, label="Range Mean (H-L)")
    ax1.bar(hours + 0.18, profile_h1["range_median"].fillna(0), width=0.36, color="#60a5fa", alpha=0.85, label="Range Median (H-L)")
    ax1.plot(hours, profile_h1["atr14_mean"], color="#111827", marker="o", linewidth=1.8, markersize=4.5, label="ATR-14 Mean")
    ax1.plot(hours, profile_h1["atr14_median"], color="#6b7280", linestyle="--", marker="s", linewidth=1.4, markersize=4, label="ATR-14 Median")
    ax1.set_ylim(0, max(float(profile_h1["range_mean"].max()), float(profile_h1["atr14_mean"].max())) * 1.38)
    _add_session_shading(ax1, show_labels=True)
    ax1.set_ylabel("USD / oz")
    ax1.set_title("Profil Volatilitas & Spread XAUUSDm — H1 per Jam UTC", fontsize=12.5, fontweight="bold", pad=16)
    ax1.text(0.5, 1.02, subtitle, transform=ax1.transAxes, ha="center", fontsize=8.8, color="#4b5563")
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, 0.90), ncol=4, frameon=True, facecolor="white", framealpha=0.90, fontsize=8.1)

    # Panel 2: Spread (Median & P95)
    ax2 = axes[1]
    spread_med = profile_h1["spread_median"].fillna(0)
    spread_p95 = profile_h1["spread_p95"].fillna(0)
    ax2.bar(hours, spread_p95, width=0.62, color="#f97316", alpha=0.38, label="Spread P95 (pts)")
    ax2.plot(hours, spread_med, color="#c2410c", marker="o", linewidth=2.0, markersize=4.5, label="Spread Median (pts)")
    ax2.axhline(float(profile_h1["spread_median"].median()), color="#7c2d12", linestyle=":", linewidth=1.1, label="Median Jam Tipikal")
    ax2.set_ylim(0, max(float(spread_p95.max()), 1.0) * 1.22)
    _add_session_shading(ax2, show_labels=False)
    ax2.set_ylabel("Points (1 pt = $0.001)")
    ax2.set_title("Distribusi Spread per Jam UTC (Median & Persentil ke-95)", fontsize=10.5, fontweight="bold", pad=6)
    ax2.legend(loc="upper left", ncol=3, frameon=True, facecolor="white", framealpha=0.85, fontsize=8.3)

    # Panel 3: Bar Count (reveals rollover/maintenance break)
    ax3 = axes[2]
    bars = profile_h1["bars"].fillna(0)
    colors = ["#dc2626" if b < bars.max() * 0.5 else "#334155" for b in bars]
    ax3.bar(hours, bars, width=0.65, color=colors, alpha=0.82)
    ax3.set_ylim(0, float(bars.max()) * 1.22)
    _add_session_shading(ax3, show_labels=False)
    ax3.set_ylabel("Jumlah Bar")
    ax3.set_xlabel("Jam UTC (00-23)")
    ax3.set_xticks(hours)
    ax3.set_xticklabels([f"{h:02d}" for h in hours])
    ax3.set_title("Kepadatan Bar per Jam UTC (Merah = <50% Jam Normal / Break Rollover)", fontsize=10.0, fontweight="bold", pad=6)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_returns_and_split(
    df_h1: pd.DataFrame,
    ret_h1: dict[str, Any],
    ret_m15: dict[str, Any],
    split_info: dict[str, Any],
    out_path: Path,
) -> None:
    """Save 2x2 summary figure: H1 return distribution, ACF, |ret| ACF, and IS/OOS split."""
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.2))
    lags = np.arange(1, MAX_ACF_LAG + 1)

    # Panel A: Log-return distribution (H1, log y-axis + Normal reference)
    ax = axes[0, 0]
    r_bps = df_h1["log_ret"].dropna() * 10_000.0
    clip_lim = float(np.percentile(np.abs(r_bps), 99.7))
    clipped = r_bps[(r_bps >= -clip_lim) & (r_bps <= clip_lim)]
    bins = np.linspace(-clip_lim, clip_lim, 65)
    ax.hist(clipped, bins=bins, density=True, color="#2563eb", alpha=0.65, edgecolor="white", linewidth=0.3, label="H1 Log Return")
    mu, sigma = float(r_bps.mean()), float(r_bps.std(ddof=1))
    xs = np.linspace(-clip_lim, clip_lim, 300)
    pdf = (1.0 / (sigma * math.sqrt(2.0 * math.pi))) * np.exp(-0.5 * ((xs - mu) / sigma) ** 2)
    ax.plot(xs, pdf, color="#dc2626", linewidth=1.7, label=f"Normal (std={sigma:.1f} bps)")
    ax.set_yscale("log")
    ax.set_ylim(bottom=1e-5)
    ax.set_title("A. Distribusi Log Return H1 (Skala Log, Klip P99.7)", fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Log Return (bps)")
    ax.set_ylabel("Density (log)")
    ax.text(
        0.03,
        0.95,
        f"Skew: {ret_h1['skew']:.2f}\nExcess Kurtosis: {ret_h1['excess_kurtosis']:.1f}\nN = {ret_h1['n_returns']:,}",
        transform=ax.transAxes,
        va="top",
        fontsize=8.3,
        bbox={"boxstyle": "round,pad=0.3", "facecolor": "white", "alpha": 0.88, "edgecolor": "#d1d5db"},
    )
    ax.legend(loc="upper right", fontsize=8.0, frameon=True)

    # Panel B: ACF of returns (lag 1-10)
    ax = axes[0, 1]
    h1_vals = [ret_h1["acf_returns"][k] for k in lags]
    m15_vals = [ret_m15["acf_returns"][k] for k in lags]
    ax.bar(lags - 0.19, h1_vals, width=0.38, color="#1d4ed8", alpha=0.85, label="H1")
    ax.bar(lags + 0.19, m15_vals, width=0.38, color="#10b981", alpha=0.85, label="M15")
    ax.axhline(0, color="#111827", linewidth=0.9)
    ax.axhline(ret_h1["ci95"], color="#dc2626", linestyle="--", linewidth=1.0, label=f"95% CI (~±{ret_h1['ci95']:.3f})")
    ax.axhline(-ret_h1["ci95"], color="#dc2626", linestyle="--", linewidth=1.0)
    ax.set_xticks(lags)
    ax.set_ylim(
        min(min(h1_vals), min(m15_vals), -ret_h1["ci95"]) - 0.008,
        max(max(h1_vals), max(m15_vals), ret_h1["ci95"]) + 0.016,
    )
    ax.set_title("B. Autokorelasi Log Return (Lag 1-10)", fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Lag (bar)")
    ax.set_ylabel("ACF")
    ax.legend(loc="upper right", ncol=3, fontsize=7.8, frameon=True)

    # Panel C: ACF of |log return| (volatility clustering)
    ax = axes[1, 0]
    h1_abs = [ret_h1["acf_abs_returns"][k] for k in lags]
    m15_abs = [ret_m15["acf_abs_returns"][k] for k in lags]
    ax.bar(lags - 0.19, h1_abs, width=0.38, color="#7c3aed", alpha=0.82, label="H1 |ret|")
    ax.bar(lags + 0.19, m15_abs, width=0.38, color="#f59e0b", alpha=0.82, label="M15 |ret|")
    ax.axhline(0, color="#111827", linewidth=0.9)
    ax.axhline(ret_h1["ci95"], color="#dc2626", linestyle="--", linewidth=1.0, label=f"95% CI (~±{ret_h1['ci95']:.3f})")
    ax.set_xticks(lags)
    ax.set_title("C. Autokorelasi |Log Return| (Volatility Clustering)", fontsize=10.5, fontweight="bold")
    ax.set_xlabel("Lag (bar)")
    ax.set_ylabel("ACF")
    ax.legend(loc="upper right", fontsize=8.0, frameon=True)

    # Panel D: H1 close price & chronological IS/OOS split
    ax = axes[1, 1]
    boundary = pd.Timestamp(split_info["recommended_boundary_utc"])
    is_part = df_h1[df_h1["time"] < boundary]
    oos_part = df_h1[df_h1["time"] >= boundary]
    ax.plot(is_part["time"], is_part["close"], color="#1d4ed8", linewidth=1.1, label=f"IS ({split_info['is_pct']:.1f}%, {split_info['is_bars']:,} bar)")
    ax.plot(oos_part["time"], oos_part["close"], color="#ea580c", linewidth=1.1, label=f"OOS ({split_info['oos_pct']:.1f}%, {split_info['oos_bars']:,} bar)")
    ax.axvline(boundary, color="#111827", linestyle="--", linewidth=1.3, label=f"Batas: {boundary.strftime('%Y-%m-%d')}")
    ax.axvspan(oos_part["time"].iloc[0], oos_part["time"].iloc[-1], color="#f97316", alpha=0.08)
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.tick_params(axis="x", rotation=25)
    ax.set_ylim(float(df_h1["close"].min()) * 0.97, float(df_h1["close"].max()) * 1.06)
    ax.set_title("D. Rekomendasi Split Kronologis H1 (IS ~70% / OOS ~30%)", fontsize=10.5, fontweight="bold")
    ax.set_ylabel("Close (USD / oz)")
    ax.legend(loc="upper left", fontsize=7.9, frameon=True)

    fig.suptitle("Diagnostik Return & Split Data XAUUSDm (H1 Utama, M15 Pendukung)", fontsize=13.0, fontweight="bold", y=0.99)
    fig.tight_layout(rect=[0, 0, 1, 0.965])
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_m15_profile(profile_m15: pd.DataFrame, out_path: Path, subtitle: str) -> None:
    """Save 2-panel M15 intraday volatility and spread profile by UTC hour."""
    hours = np.arange(24)
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 6.8), sharex=True)

    ax1 = axes[0]
    ax1.bar(hours - 0.18, profile_m15["range_mean"].fillna(0), width=0.36, color="#0d9488", alpha=0.85, label="Range Mean (H-L)")
    ax1.bar(hours + 0.18, profile_m15["range_median"].fillna(0), width=0.36, color="#5eead4", alpha=0.85, label="Range Median (H-L)")
    ax1.plot(hours, profile_m15["atr14_mean"], color="#111827", marker="o", linewidth=1.8, markersize=4.2, label="ATR-14 Mean")
    ax1.set_ylim(0, max(float(profile_m15["range_mean"].max()), float(profile_m15["atr14_mean"].max())) * 1.24)
    _add_session_shading(ax1, show_labels=True)
    ax1.set_ylabel("USD / oz")
    ax1.set_title("Profil Volatilitas & Spread XAUUSDm — M15 per Jam UTC (Pendukung)", fontsize=12.0, fontweight="bold", pad=16)
    ax1.text(0.5, 1.02, subtitle, transform=ax1.transAxes, ha="center", fontsize=8.6, color="#4b5563")
    ax1.legend(loc="upper left", bbox_to_anchor=(0.0, 0.85), ncol=3, frameon=True, facecolor="white", framealpha=0.85, fontsize=8.3)

    ax2 = axes[1]
    spread_med = profile_m15["spread_median"].fillna(0)
    spread_p95 = profile_m15["spread_p95"].fillna(0)
    ax2.bar(hours, spread_p95, width=0.62, color="#f97316", alpha=0.38, label="Spread P95 (pts)")
    ax2.plot(hours, spread_med, color="#c2410c", marker="o", linewidth=2.0, markersize=4.2, label="Spread Median (pts)")
    ax2.set_ylim(0, max(float(spread_p95.max()), 1.0) * 1.22)
    _add_session_shading(ax2, show_labels=False)
    ax2.set_ylabel("Points (1 pt = $0.001)")
    ax2.set_xlabel("Jam UTC (00-23)")
    ax2.set_xticks(hours)
    ax2.set_xticklabels([f"{h:02d}" for h in hours])
    ax2.set_title("Distribusi Spread M15 per Jam UTC (Median & Persentil ke-95)", fontsize=10.5, fontweight="bold", pad=6)
    ax2.legend(loc="upper left", ncol=2, frameon=True, facecolor="white", framealpha=0.85, fontsize=8.3)

    fig.tight_layout()
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def _profile_to_records(profile: pd.DataFrame) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for hour, row in profile.iterrows():
        rec: dict[str, Any] = {"hour_utc": int(hour)}
        for col, val in row.items():
            if pd.isna(val):
                rec[col] = None
            elif col in {"bars", "spread_max"}:
                rec[col] = int(val)
            elif col in {"range_mean", "range_median", "atr14_mean", "atr14_median"}:
                rec[col] = round(float(val), 3)
            elif col in {"range_bps_median", "atr14_bps_median", "spread_mean", "spread_median", "spread_p95", "tick_vol_median"}:
                rec[col] = round(float(val), 2)
            else:
                rec[col] = float(val)
        records.append(rec)
    return records


def run_eda() -> dict[str, Any]:
    """Execute complete Fase 2A EDA pipeline and write charts + JSON summary."""
    _setup_style()
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    df_h1 = add_causal_metrics(load_ohlcv(H1_PATH), expected_minutes=60)
    df_m15 = add_causal_metrics(load_ohlcv(M15_PATH), expected_minutes=15)

    profile_h1 = compute_hourly_profile(df_h1)
    profile_m15 = compute_hourly_profile(df_m15)

    ret_h1 = compute_return_stats(df_h1)
    ret_m15 = compute_return_stats(df_m15)
    split_h1 = recommend_h1_split(df_h1, df_m15)

    h1_sub = (
        f"{len(df_h1):,} bar | {df_h1['time'].iloc[0].strftime('%Y-%m-%d')} s.d. "
        f"{df_h1['time'].iloc[-1].strftime('%Y-%m-%d')} UTC"
    )
    m15_sub = (
        f"{len(df_m15):,} bar | {df_m15['time'].iloc[0].strftime('%Y-%m-%d')} s.d. "
        f"{df_m15['time'].iloc[-1].strftime('%Y-%m-%d')} UTC"
    )

    p_h1_session = RESULTS_DIR / "eda_session_profile_h1.png"
    p_h1_returns = RESULTS_DIR / "eda_returns_h1.png"
    p_m15_profile = RESULTS_DIR / "eda_m15_profile.png"

    plot_h1_session_profile(profile_h1, p_h1_session, h1_sub)
    plot_returns_and_split(df_h1, ret_h1, ret_m15, split_h1, p_h1_returns)
    plot_m15_profile(profile_m15, p_m15_profile, m15_sub)

    summary: dict[str, Any] = {
        "h1": {
            "bars": int(len(df_h1)),
            "start_utc": df_h1["time"].iloc[0].isoformat(),
            "end_utc": df_h1["time"].iloc[-1].isoformat(),
            "close_min": round(float(df_h1["close"].min()), 3),
            "close_max": round(float(df_h1["close"].max()), 3),
            "overall_range_mean": round(float(df_h1["range"].mean()), 3),
            "overall_range_median": round(float(df_h1["range"].median()), 3),
            "overall_atr14_mean": round(float(df_h1["atr14"].mean()), 3),
            "overall_atr14_median": round(float(df_h1["atr14"].median()), 3),
            "overall_spread_mean": round(float(df_h1["spread"].mean()), 2),
            "overall_spread_median": round(float(df_h1["spread"].median()), 1),
            "overall_spread_p95": round(float(df_h1["spread"].quantile(0.95)), 1),
            "overall_spread_max": int(df_h1["spread"].max()),
            "hourly_profile": _profile_to_records(profile_h1),
            "monthly_profile": compute_monthly_profile(df_h1),
            "return_stats": ret_h1,
        },
        "m15": {
            "bars": int(len(df_m15)),
            "start_utc": df_m15["time"].iloc[0].isoformat(),
            "end_utc": df_m15["time"].iloc[-1].isoformat(),
            "close_min": round(float(df_m15["close"].min()), 3),
            "close_max": round(float(df_m15["close"].max()), 3),
            "overall_range_mean": round(float(df_m15["range"].mean()), 3),
            "overall_range_median": round(float(df_m15["range"].median()), 3),
            "overall_atr14_mean": round(float(df_m15["atr14"].mean()), 3),
            "overall_atr14_median": round(float(df_m15["atr14"].median()), 3),
            "overall_spread_mean": round(float(df_m15["spread"].mean()), 2),
            "overall_spread_median": round(float(df_m15["spread"].median()), 1),
            "overall_spread_p95": round(float(df_m15["spread"].quantile(0.95)), 1),
            "overall_spread_max": int(df_m15["spread"].max()),
            "hourly_profile": _profile_to_records(profile_m15),
            "monthly_profile": compute_monthly_profile(df_m15),
            "return_stats": ret_m15,
        },
        "h1_split_recommendation": split_h1,
        "charts": [
            str(p_h1_session.relative_to(PROJECT_ROOT)),
            str(p_h1_returns.relative_to(PROJECT_ROOT)),
            str(p_m15_profile.relative_to(PROJECT_ROOT)),
        ],
    }

    summary_path = RESULTS_DIR / "eda_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    summary = run_eda()
    h1 = summary["h1"]
    m15 = summary["m15"]
    sp = summary["h1_split_recommendation"]

    print("=== EDA XAUUSDm SELESAI ===")
    print(f"H1 : {h1['bars']:,} bar | {h1['start_utc']} -> {h1['end_utc']} | Close [{h1['close_min']}, {h1['close_max']}]")
    print(f"M15: {m15['bars']:,} bar | {m15['start_utc']} -> {m15['end_utc']} | Close [{m15['close_min']}, {m15['close_max']}]")
    print(
        f"Spread H1 : median={h1['overall_spread_median']} | p95={h1['overall_spread_p95']} | max={h1['overall_spread_max']} pts"
    )
    print(
        f"Spread M15: median={m15['overall_spread_median']} | p95={m15['overall_spread_p95']} | max={m15['overall_spread_max']} pts"
    )
    print(
        f"Return H1 : std={h1['return_stats']['std_bps']} bps | skew={h1['return_stats']['skew']} | "
        f"ex_kurt={h1['return_stats']['excess_kurtosis']} | LB-Q(10)={h1['return_stats']['ljung_box_q_10']}"
    )
    print(
        f"Return M15: std={m15['return_stats']['std_bps']} bps | skew={m15['return_stats']['skew']} | "
        f"ex_kurt={m15['return_stats']['excess_kurtosis']} | LB-Q(10)={m15['return_stats']['ljung_box_q_10']}"
    )
    print(
        f"Split H1  : IS {sp['is_bars']:,} ({sp['is_pct']}%) [{sp['is_start_utc']} -> {sp['is_end_utc']}] | "
        f"OOS {sp['oos_bars']:,} ({sp['oos_pct']}%) [{sp['oos_start_utc']} -> {sp['oos_end_utc']}]"
    )
    print(f"Charts    : {summary['charts']}")


if __name__ == "__main__":
    main()
