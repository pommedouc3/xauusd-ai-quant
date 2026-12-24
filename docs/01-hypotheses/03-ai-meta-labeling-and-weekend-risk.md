---
title: "Hipotesis Fase 2C — Weekend Gap Ablation & AI Meta-Labeling (Purged Walk-Forward, IS Only)"
date: 2026-12-24
tags:
  - xauusd
  - hypothesis
  - weekend-risk
  - meta-labeling
  - purged-cv
  - fase-2c
symbol: XAUUSDm
timeframe: H1
segment: IN_SAMPLE_ONLY
mode: DEMO
status: pre-registered
---

# Hipotesis Fase 2C — Weekend Gap Ablation & AI Meta-Labeling

Dokumen ini **di-registrasi sebelum** menjalankan eksperimen *Friday flat-before-close* maupun pelatihan model AI Lapis 2 (*Meta-Labeling*). Dasar temuan diambil dari [02-breakout-vs-pullback-is.md](../02-backtest-logs/02-breakout-vs-pullback-is.md).

> [!IMPORTANT]
> **Kunci Data *Out-of-Sample* (OOS):** Seluruh eksperimen pada Fase 2C **WAJIB** hanya memakai data `XAUUSDm` **`H1` In-Sample (`<= 2026-06-30 23:00 UTC`, `7.105` bar)**. Data OOS (`>= 2026-07-01 00:00 UTC`) dan `data/xauusd_m15.csv` tetap terkunci.

## 1. Ablation Risiko Akhir Pekan (`Friday flat-before-close`)

Pada audit Baseline A ditemukan `4` dari `5` kejadian *gap* (`3` `SL_GAP` sebesar `-2,894R`, `-2,648R`, `-1,630R` dan `1` `TP_GAP` sebesar `+3,271R`) terjadi pada pembukaan Minggu malam.

- **Aturan tunggal yang diuji (tanpa tuning jam):**
  - Blokir entry baru pada **Jumat `>= 15:00 UTC`**.
  - Tutup paksa posisi terbuka pada **open bar Jumat `20:00 UTC`** (exit pada harga Bid untuk Long / Ask untuk Short, termasuk `spread` aktual + `extra_cost_points = 100`, label `"FRIDAY_FLAT"`).
- **Implementasi aman:** Opsi `friday_flat_enabled=False` sebagai default di `src/backtest.py` agar seluruh hasil dan `11` unit test sebelumnya tidak berubah.
- **Evaluasi:** Bandingkan `OFF` vs `ON` pada Baseline A, Baseline B, dan Combined 50/50 (IS only): Total Return, `Sharpe Daily √252`, Max DD, *worst single-trade R*, serta jumlah `SL_GAP` / `TP_GAP`.
- **Kriteria keputusan *pre-registered*:**
  - **KEEP** bila `Friday flat` memangkas ekor rugi terburuk (*worst R*) dan/atau Max DD tanpa menurunkan `Sharpe Daily √252` lebih dari `0,10` (atau justru meningkatkannya).
  - **DROP** bila aturan tersebut justru memperburuk profil *risk-adjusted* secara jelas.

## 2. Lapis 2 — AI Meta-Labeling (Pool Sinyal Gabungan A + B)

### 2.1 Pool Sinyal & Target Biner
- Pool sinyal menggabungkan trade IS dari **Baseline A (Breakout)** dan **Baseline B (Pullback)** pada konfigurasi default (`friday_flat=False`) agar efek AI terisolasi bersih terhadap [02-breakout-vs-pullback-is.md](../02-backtest-logs/02-breakout-vs-pullback-is.md).
- **Target meta-label**: `y = 1` jika trade menghasilkan `net R > 0`, dan `y = 0` selainnya.

### 2.2 Daftar Fitur Kausal (Tepat 9 Fitur, Murni Close Bar `t`)
Seluruh fitur dihitung hanya dari data yang sudah diketahui saat penutupan bar sinyal `t` (sebelum eksekusi `open[t+1]`):

| # | Nama Fitur | Definisi Kausal | Rasional |
| :---: | --- | --- | --- |
| 1 | `strategy_is_breakout` | `1` jika Baseline A, `0` jika Baseline B | Membedakan rezim sinyal breakout vs pullback |
| 2 | `direction_is_long` | `1` jika Long, `0` jika Short | Menangkap asimetri tren/koreksi |
| 3 | `atr_pct` | `ATR_14[t] / close[t]` | Rezim volatilitas relatif bebas skala harga |
| 4 | `ema_spread_atr` | `direction × (EMA_50[t] - EMA_200[t]) / ATR_14[t]` | Kekuatan tren makro searah posisi |
| 5 | `dist_ema20_atr` | `direction × (close[t] - EMA_20[t]) / ATR_14[t]` | Jarak ekstensi / kedalaman pullback terhadap `EMA_20` |
| 6 | `spread_to_atr` | `(spread[t] × point) / ATR_14[t]` | Beban biaya relatif terhadap ruang gerak bar |
| 7 | `bar_range_atr` | `(high[t] - low[t]) / ATR_14[t]` | Indikasi ekspansi / kelelahan (*climax*) candle sinyal |
| 8 | `hour_sin` | `sin(2π × hour_utc[t] / 24)` | Encoding siklik waktu sesi |
| 9 | `hour_cos` | `cos(2π × hour_utc[t] / 24)` | Encoding siklik waktu sesi |

### 2.3 Model & Validasi (*Expanding Purged & Embargoed Walk-Forward CV*)
- **Model Utama**: `Pipeline(StandardScaler → LogisticRegression(C=0.5, penalty='l2'))` (regularisasi L2 kuat untuk mencegah *overfitting* pada sampel ~300 trade).
- **Model Pembanding Dangkal**: `RandomForestClassifier(n_estimators=200, max_depth=3, min_samples_leaf=15, random_state=42)`.
- **Benchmark Klasifikasi**: *Dummy base-rate* (memprediksi rata-rata `y` pada fold latih).
- **Skema CV Wajib**:
  - Urutkan pool sinyal A + B secara kronologis berdasarkan `signal_time`.
  - Mulai dari `initial_train_size = 100` trade pertama, lalu evaluasi blok uji non-tumpang-tindih sebesar `45` trade per fold (*expanding window*) hingga akhir IS.
  - **Purging lintas strategi**: buang setiap trade latih `j` (baik dari A maupun B) yang interval `[entry_time_j, exit_time_j]`-nya beririsan dengan jendela uji yang diperluas embargo **`48` bar H1** (`[test_start - 48h, test_end + 48h]`).
  - Seluruh `StandardScaler` & model di-*fit* **hanya** pada subset latih yang sudah di-*purge*.

### 2.4 Aturan Keputusan Tetap (Tanpa Tuning Threshold)
Untuk `R:R = 1:2` nominal, titik impas probabilitas adalah `0,333` (dan sekitar `~0,35–0,37` setelah biaya dan risiko gap). Evaluasi dilakukan pada **jendela tanggal OOF (di dalam IS) yang sama persis** melawan **Combined 50/50 tanpa filter AI**:
- **(a) Filter Biner**: Ambil trade hanya bila **`p_oof >= 0,40`** (bobot `1,0` bila lolos, `0,0` bila ditolak).
- **(b) Soft Sizing**: Skala linear probabilitas dari `p ∈ [0,30, 0,55]` ke bobot `[0,25×, 1,00×]` (di-*clip* keras di `[0,25, 1,00]`, sehingga `p = 0,40 → 0,55×`).

### 2.5 Kriteria Keputusan *Pre-Registered* (`KEEP` vs `DROP`)
- **KEEP** hanya jika model utama memenuhi **keduanya**:
  1. Probabilitas OOF mengalahkan *Dummy base-rate* secara jujur (`ROC-AUC > 0,52`, serta `Log-Loss` dan `Brier Score` lebih rendah daripada *Dummy*).
  2. Portofolio OOF (biner `p >= 0,40` atau *soft sizing*) meningkatkan *risk-adjusted return* (`Sharpe Daily √252` dan/atau *Expectancy R* serta *Max DD*) dibanding Combined 50/50 tanpa filter pada jendela OOF yang sama persis.
- **DROP** bila salah satu gagal (terutama jika `ROC-AUC <= 0,52`, `Log-Loss`/`Brier` lebih buruk dari *Dummy*, atau kinerja portofolio tidak membaik) — lebih baik mempertahankan Baseline A+B sederhana yang kokoh daripada menambah kompleksitas AI yang *noise*.
