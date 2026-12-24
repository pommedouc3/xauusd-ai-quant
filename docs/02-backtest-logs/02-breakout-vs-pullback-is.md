---
title: "Backtest Log #02 — Sanity Check & Adu Baseline A (Breakout) vs Baseline B (Pullback) (IS Only)"
date: 2026-12-24
tags:
  - xauusd
  - backtest
  - comparison
  - breakout-vs-pullback
  - in-sample
symbol: XAUUSDm
timeframe: H1
segment: IN_SAMPLE_ONLY
mode: DEMO
status: review-pending
---

# Backtest Log #02 — Sanity Check & Perbandingan Breakout vs Pullback (IS Only)

Laporan ini mencatat hasil sanity check atas [backtest.py](../../src/backtest.py) dan [baseline_v1_is_summary.json](../../results/baseline_v1_is_summary.json), serta adu kinerja **In-Sample (`<= 2026-06-30 23:00 UTC`, `7.105` bar H1)** antara **Baseline A (Breakout)**, **Baseline B (Confirmed Trend-Pullback)**, dan **Combined (50/50)** dari skrip [compare_baselines.py](../../src/compare_baselines.py).

- Grafik perbandingan: [baseline_breakout_vs_pullback_is.png](../../results/baseline_breakout_vs_pullback_is.png)
- Ringkasan angka JSON: [baseline_breakout_vs_pullback_is_summary.json](../../results/baseline_breakout_vs_pullback_is_summary.json)
- Hipotesis pre-registered Baseline B: [02-h1-pullback-comparison.md](../01-hypotheses/02-h1-pullback-comparison.md)

> [!IMPORTANT]
> **Status Data OOS:** **TERKUNCI.** Periode `>= 2026-07-01 00:00 UTC` tidak dimuat, tidak dievaluasi, dan tidak dicetak. `src/backtest.py` dan `src/risk_manager.py` **tidak diubah**.

## 1. Sanity Check Baseline A (R-Multiple, Biaya & Formula Sharpe)

### 1.1 Audit R-Multiple & `TP_GAP` / `SL_GAP`
- **TP reguler (`54` trade)**: `R min = +2,000000`, `R max = +2,000000` (tepat, nol bug biaya/tanda).
- **SL reguler (`65` trade)**: `R min = -1,000000`, `R max = -1,000000` (tepat, nol bug biaya/tanda).
- **Total `sum(pnl_money) - (equity_akhir - equity_awal)`**: **`0,000000`**; semua biaya transaksi non-negatif (`all_costs >= 0: True`).
- **Penyebab `avg_win = +2,023R` terkonfirmasi 100% dari `1` trade `TP_GAP`** (weekend gap Minggu malam):
  - Entry Long: `2026-02-27 14:00 UTC` @ `5.223,464` (`0,01` lot, `TP = 5.282,051`, cost `$0,34`).
  - Exit `TP_GAP`: `2026-03-01 23:00 UTC` @ `5.319,272` → `+$95,81` (**`+3,2706R`**).
  - Cek manual: `(54 × 2,0 + 1 × 3,2706) / 55 = +2,0231R` → tepat **`+2,023R`**.
- **Audit `4` trade `SL_GAP` (risiko *holding* akhir pekan)**:
  - `2025-05-01 10:00 → 2025-05-01 22:00 UTC` (Short, *daily break*): `-1,0440R` (`-$45,22`)
  - `2025-05-09 16:00 → 2025-05-11 22:00 UTC` (Long, **weekend gap**): **`-2,8940R`** (`-$126,24`)
  - `2026-04-17 13:00 → 2026-04-19 22:00 UTC` (Long, **weekend gap**): **`-2,6482R`** (`-$144,11`)
  - `2026-05-22 15:00 → 2026-05-24 22:00 UTC` (Short, **weekend gap**): **`-1,6298R`** (`-$90,05`)
  - *Temuan manajemen risiko baru*: **4 dari 5 kejadian gap terjadi saat pembukaan Minggu malam** (`22:00–23:00 UTC`). Aturan penutupan posisi Jumat sebelum penutupan pasar layak diuji terpisah di dalam IS nanti.

### 1.2 Audit Formula Annualisasi *Sharpe Ratio*
- **Hourly Sharpe di `src/backtest.py`**:
  $$\text{Sharpe}_{\text{hourly}} = \frac{\mu_h}{\sigma_h} \times \sqrt{\frac{N_h}{T_{\text{tahun}}}}$$
  Dengan `N_h = 7.104` return per jam, `T = 440,12` hari (`1,2050` tahun), sehingga `bars_per_year = 5.895,45` (`sqrt = 76,782`). Nilai `μ_h = 0,19457 bps`, `σ_h = 7,71641 bps` → **`1,936`**.
- **Pembanding *Daily Resampled Sharpe*** (`equity.resample("1D").last().dropna()`, `376` hari observasi / `375` return harian ≈ `311,29` hari/tahun karena bar Minggu malam membentuk hari UTC pendek):
  - **`Sharpe Daily (sqrt(252))`**: **`1,547`** (konvensi standar industri — lebih konservatif karena menghilangkan banyak bar datar *idle* dan efek *autocorrelation* intraday).
  - **`Sharpe Daily (sqrt(311,29))`**: **`1,719`**.

## 2. Tabel Perbandingan Kinerja (In-Sample Only)

| Metrik | Baseline A (Breakout) | Baseline B (Pullback) | Combined (50/50)\* | Buy & Hold\*\* |
| --- | ---: | ---: | ---: | ---: |
| Total Return | **`+14,58%`** | `+13,80%` | `+14,29%` | `+19,85%` (`+19,57%` D) |
| CAGR | **`+11,96%`** | `+11,33%` | `+11,72%` | `+16,21%` (`+15,99%` D) |
| **Sharpe Hourly** (`√5.895`) | `1,936` | `1,533` | **`2,052`** | `0,706` |
| **Sharpe Daily (`√252`)** | `1,547` | `1,385` | **`1,744`** | `0,615` |
| **Sharpe Daily (`√311`)** | `1,719` | `1,539` | **`1,939`** | `0,684` |
| Max DD (Hourly) | `4,60%` | `4,05%` | **`3,32%`** | `28,76%` |
| Max DD (Daily) | `4,27%` | `3,57%` | **`3,00%`** | `27,34%` |
| Jumlah Trade | `124` (`L=75`, `S=49`) | `177` (`L=109`, `S=68`) | — | — |
| Win Rate | **`44,35%`** | `40,68%` | — | — |
| Profit Factor | **`1,460`** | `1,301` | — | — |
| Expectancy (R) | **`+0,307R`** | `+0,198R` | — | — |
| Avg Win / Avg Loss | `+2,023R` / `-1,061R` | `+2,000R` / `-1,037R` | — | — |
| Exit Reasons | `TP=54, TP_GAP=1, SL=65, SL_GAP=4` | `TP=72, SL=101, SL_GAP=4` | — | — |
| Total Biaya (USD) | `$77,74` (avg spr `189,9 pts`) | `$112,83` (avg spr `192,5 pts`) | — | 1× entry spread + buf |
| Skipped (`sess/spr/day/min_lot`) | `10 / 0 / 0 / 2` | `13 / 0 / 0 / 13` | — | — |
| Daily Breaker Trips | `0` | `0` | — | — |

*\*`Combined (50/50)` dihitung dari rata-rata return harian `0,5 × r_A + 0,5 × r_B` (setara alokasi modal 50/50 atau risiko efektif `0,25%` per strategi terhadap total ekuitas tanpa terdistorsi floor `volume_min=0,01` pada akun `$10.000`).*
*\*\*Selisih tipis Buy & Hold hourly (`+19,85%`) vs daily (`+19,57%`) karena titik awal `resample("1D").last()` mengambil close `2025-04-16 23:00` alih-alih open `20:00`.*

## 3. Korelasi & Efek Diversifikasi (A vs B)

| Ukuran Korelasi / Overlap | Nilai |
| --- | ---: |
| Korelasi return harian (semua `375` hari) | **`+0,4063`** |
| Korelasi return harian (`263` hari ≥1 strategi aktif) | **`+0,4041`** |
| Korelasi return harian (`116` hari kedua strategi aktif) | `+0,5562` |
| Korelasi return per jam (`7.104` bar) | **`+0,3919`** |
| Hari entry unik A / B / bersama | `113` / `145` / **`62`** |

## 4. Kesimpulan & Rekomendasi Langkah Berikutnya

1. **Sanity check lolos 100%**: Tidak ada bug perhitungan biaya, tanda PnL, maupun R-multiple di `src/backtest.py`. `avg_win = +2,023R` murni akibat 1 `TP_GAP` akhir pekan.
2. **Dua strategi sama-sama positif & saling melengkapi**:
   - **Baseline A (Breakout)** unggul di kualitas per trade (`PF 1,460`, `Exp +0,307R`, `Sharpe Daily 1,547`).
   - **Baseline B (Pullback)** menghasilkan lebih banyak sampel (`177` trade), *drawdown* lebih rendah (`3,57%` harian), namun biaya lebih tinggi (`$112,83`) dan `PF` lebih moderat (`1,301`).
   - **Combined (50/50)** adalah **pemenang jelas secara *risk-adjusted***: return hampir tidak berkurang (`+14,29%` vs `+14,58%`), **Sharpe Daily (`√252`) naik dari `1,547` → `1,744` (`+12,7%`)**, dan **Max Drawdown harian turun tajam dari `4,27%` → `3,00%` (`-29,7%`)** berkat korelasi moderat-rendah (`+0,406`).
3. **Rekomendasi untuk Fase 2C (IS Only)**:
   - Pertimbangkan membangun **Lapis 2 (AI Meta-Labeling)** untuk **Baseline A terlebih dulu** (atau **portofolio gabungan A + B** dengan `301` sinyal total agar sampel latih model meta lebih kaya!).
   - Uji terpisah hipotesis manajemen risiko **Friday flat-before-close** (menutup posisi sebelum jeda akhir pekan) karena `4` dari `5` event gap ekstrem di Baseline A terjadi saat pembukaan Minggu malam.
   - Verifikasi unit test (`tests/test_backtest.py`): **`11 passed in 2.48s`** (termasuk anti *look-ahead bias* dan blokir *falling knife* untuk `strategy_pullback.py`).
