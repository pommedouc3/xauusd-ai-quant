---
title: "Backtest Log #01 — Baseline v1.0 H1 Session Trend-Breakout (IS Only)"
date: 2026-12-24
tags:
  - xauusd
  - backtest
  - baseline-v1
  - in-sample
  - fase-2b
symbol: XAUUSDm
timeframe: H1
segment: IN_SAMPLE_ONLY
mode: DEMO
status: review-pending
---

# Backtest Log #01 — Baseline v1.0 (In-Sample Only)

Evaluasi perdana strategi **pre-registered** [01-h1-breakout-meta-labeling.md](../01-hypotheses/01-h1-breakout-meta-labeling.md) tanpa tuning parameter, dijalankan lewat [backtest.py](../../src/backtest.py) dan [strategy_baseline.py](../../src/strategy_baseline.py) dengan [risk_manager.py](../../src/risk_manager.py). Ringkasan angka terstruktur tersimpan di [baseline_v1_is_summary.json](../../results/baseline_v1_is_summary.json) dan grafik di [baseline_v1_is.png](../../results/baseline_v1_is.png).

> [!IMPORTANT]
> **Status Data OOS:** **TERKUNCI.** Periode Out-of-Sample (`>= 2026-07-01 00:00 UTC`) **tidak dimuat, tidak dihitung, dan tidak dicetak**. Dataset `M15` tidak digunakan.

## 1. Konfigurasi Eksperimen

| Komponen | Nilai |
| --- | --- |
| Segmen & Rentang (UTC) | **IS Only**: `2025-04-16 20:00` → `2026-06-30 23:00` (`7.105` bar H1) |
| Eksekusi | Sinyal pada close bar `t` → entry pada **open bar `t+1`** |
| Strategi | `EMA(50)` / `EMA(200)` + Donchian(`20`, `shift(1)`) |
| Filter Sesi (UTC) | Izinkan `07:00–16:00 UTC`, blokir wajib `19:00–22:00 UTC` |
| Filter Spread | Tolak entry bila `spread > 300 pts` (`$0,300/oz`) |
| SL / TP | `1,5 × ATR(14)` / `3,0 × ATR(14)` (`R:R = 1:2,0` nominal) |
| Resolusi Intra-Bar | Konservatif: bila SL & TP tersentuh di bar yang sama → **SL lebih dulu** |
| Biaya Transaksi | Kolom `spread` aktual per bar + `extra_cost_points = 100 pts` (`$0,100/oz`) |
| Risiko & Circuit Breaker | `risk_per_trade = 0,5%` ekuitas, `max_daily_loss = 2,0%` ekuitas awal hari UTC |
| Modal Awal & Profil Simbol | `$10.000,00` (`XAUUSDm`, `point=0.001`, `tick_value=0.1`, `tick_size=0.001`, `volume_min/step=0.01`) |

## 2. Hasil Utama (Baseline v1.0 vs Buy & Hold — In-Sample)

| Metrik | Baseline v1.0 (IS) | Buy & Hold `XAUUSDm` (IS) |
| --- | ---: | ---: |
| Modal Awal → Akhir | `$10.000,00` → **`$11.458,08`** | — |
| Net Profit | **`+$1.458,08`** | — |
| **Total Return** | **`+14,58%`** | `+19,85%` |
| **CAGR** | **`+11,96%`** | `+16,21%` |
| **Sharpe Ratio (ann.)** | **`1,936`** | `0,706` |
| **Max Drawdown** | **`4,60%`** | `28,76%` |
| **Profit Factor** | **`1,460`** | — |
| **Win Rate** | **`44,35%`** (`55` win / `69` loss) | — |
| **Expectancy (R-multiple)** | **`+0,307R`** | — |
| Avg Win / Avg Loss | `+2,023R` / `-1,061R` | — |
| Jumlah Trade | **`124`** (`75` Long, `49` Short) | — |
| Gross Profit / Gross Loss | `$4.625,99` / `$3.167,90` | — |
| Total Biaya (Spread + Buffer) | `$77,74` (rata-rata entry spread `189,9 pts` + `100 pts` buffer) | 1× entry spread + buffer |
| Distribusi Exit | `TP`: `54`, `TP_GAP`: `1`, `SL`: `65`, `SL_GAP`: `4` | — |
| Pemicu *Max Daily Loss* | `0` kali | — |
| Entry Dilewati | `session=10`, `spread=0`\* , `daily_limit=0`, `min_lot=2` | — |

*\*`spread=0` hanya menghitung entry yang lolos filter bar `t` lalu ditolak di bar `t+1`; spike spread > `300 pts` pada bar `t` sudah diblokir langsung di `strategy_baseline.py`.*

## 3. Interpretasi & Audit Kritis (Skepticism Check)

1. **Kualitas *risk-adjusted return* sangat kuat tanpa tuning**: Tanpa *parameter sweep* sama sekali, Baseline v1.0 menghasilkan ~`73%` return Buy & Hold dengan **Sharpe `2,74×` lebih tinggi** (`1,936` vs `0,706`) dan **Max Drawdown `6,25×` lebih kecil** (`4,60%` vs `28,76%`). Saat emas terkoreksi tajam `-28,76%` dari puncak Jan 2026 ke Jun 2026, kurva ekuitas strategi tetap stabil di kisaran `$11.000–$11.550`.
2. **Efek pembulatan *floor* lot (`volume_step=0.01`) pada akun `$10.000`**: Secara naif `124 × 0,307R × $50 ≈ $1.903`, lebih besar daripada `$1.458,08`. Selisih ini **normal dan diharapkan**, karena `calculate_lot_size()` selalu membulatkan **ke bawah** ke kelipatan `0,01 lot` — ketika `ATR` besar, risiko aktual per trade turun ke sekitar `0,30%–0,45%` ekuitas (dan `2` trade dilewati karena `< 0,01 lot`). Hal ini juga menjelaskan mengapa *max daily loss* `2,0%` belum pernah terpicu.
3. **Risiko *gap* terekam realistis**: Terdapat `4` exit `SL_GAP` yang mendorong `Avg Loss` menjadi `-1,061R` (sedikit lebih dalam daripada `-1,000R` nominal) serta `1` `TP_GAP`.
4. **Keterbatasan yang masih harus diuji**:
   - Seluruh angka ini masih **In-Sample**; ketahanan di rezim koreksi berkepanjangan baru akan terbukti saat **OOS dibuka sekali** setelah Fase 2C selesai.
   - Pada grafik ekuitas terlihat dua fase *chop* datar/turun ringan: **Mei–Agu 2025** dan **Apr–Jun 2026**. Ini merupakan kandidat utama yang akan difilter oleh **Lapis 2 (AI Meta-Labeling)** pada Fase 2C.
   - Untuk deployment akun kecil (mis. `$100` pada Standard Cent `XAUUSDc`), verifikasi ulang `trade_tick_value` / `volume_min` langsung dari terminal MT5 sebelum eksekusi Demo Cent.

## 4. Verifikasi Unit Test (`tests/test_backtest.py`)

`.\.venv\Scripts\python.exe -m pytest -v` → **`9 passed in 2.94s`**:
- Bebas *look-ahead bias* pada `generate_baseline_signals` maupun `run_backtest`.
- Eksekusi tepat pada `open[t+1]` dengan perhitungan biaya `spread + extra_cost_points` akurat.
- Kalkulasi lot `risk_manager.py` valid untuk profil `XAUUSDm` (Standard USD) dan `XAUUSDc` (Standard Cent), termasuk *floor rounding* & skip saat `< volume_min`.
- Resolusi intra-bar konservatif (**SL lebih dulu**) lolos untuk posisi Long & Short.
- Circuit breaker *max daily loss* (unit & integrasi), blokir jam rollover `19:00–22:00 UTC`, filter spread `> 300 pts`, dan kunci keras IS (`<= 2026-06-30 23:00 UTC`) semuanya lolos.
