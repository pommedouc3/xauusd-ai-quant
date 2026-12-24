---
title: "Hipotesis Fase 3C — Granularitas D1, Asimetri Long/Short, & Regime/AI Soft-Sizing v2.0"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - hypothesis
  - position-sizing
  - regime-filter
  - meta-labeling
  - fase-3c
symbol: XAUUSDm
timeframes:
  - H4
  - D1
segment: V2_IN_SAMPLE_ONLY
mode: DEMO
status: pre-registered
---

# Hipotesis Fase 3C — Granularitas `D1`, Asimetri `L/S`, & Regime / AI Soft-Sizing v2.0 (IS `2018–2023`)

Dokumen ini **di-registrasi sebelum** menjalankan skrip eksperimen Fase 3C. Tidak ada *grid search* atau penyetelan *threshold* berbasis hasil. Seluruh aturan dan kriteria `KEEP` / `DROP` ditetapkan di muka mengikuti prinsip *Occam's Razor*.

> [!CAUTION]
> **Kunci Holdout v2.0:** Seluruh evaluasi Fase 3C hanya menggunakan **`data/xauusd_h1_multiyear.csv` `<= 2023-12-31 23:00 UTC`** (`35.322` bar H1). Data **`>= 2024-01-01 UTC`** tetap terkunci rapat dan tidak pernah dimuat.

> [!IMPORTANT]
> **Tidak Ada Perubahan Mesin Inti:** `src/backtest.py`, `src/risk_manager.py`, `src/strategy_trend_v2.py`, dan `src/data_utils.py` dibekukan apa adanya. Asumsi biaya default v2.0 tetap: `spread` aktual pembuka bucket (ter-sanitasi), `slippage_points = 50 pts/sisi`, `extra_cost_points = 0`, `commission_per_lot = 0,0`, `max_spread_atr_ratio = 0,15`, dan `H4 Friday flat = OFF`.

---

## Eksperimen 1 — Bottleneck `skipped_min_lot` pada `V2-B (D1)` & Modal Exness Cent

Pada Fase 3B ([06-v2-higher-tf-is.md](../02-backtest-logs/06-v2-higher-tf-is.md)), modal `$10.000` dengan risiko `0,5%` (`$50`/trade) pada `XAUUSDm` (`100 oz/lot`, `volume_min = 0,01`) melewati **`36` sinyal `V2-B (D1)`** ketika `2,0 × ATR_14(D1) > $50/oz`.

**Rancangan perbandingan:**
- Profil A (baseline Fase 3B): `initial_equity = $10.000`, `risk_per_trade_pct = 0,5%` (`$50`/trade)
- Profil B (agresivitas risiko): `initial_equity = $10.000`, `risk_per_trade_pct = 1,0%` (`$100`/trade)
- Profil C (granularitas bersih / setara akun Cent): `initial_equity = $50.000`, `risk_per_trade_pct = 0,5%` (`$250`/trade — setara modal **`$500 USD / 50.000 USC`** di akun Real Standard Cent `XAUUSDc`, `1 oz/lot`)

Untuk masing-masing profil dilaporkan `V2-A (H4)`, `V2-B (D1)`, dan `Combined 50/50` (Total Return, CAGR, `Sharpe Daily √252`, `Max DD Harian`, `Calmar`, PF, Expectancy R, `skipped_min_lot`, korelasi harian).

**Tabel modal minimum:** dihitung langsung dari distribusi persentil `P50 / P90 / P95 / Max` jarak SL `2,0 × ATR_14` di `H4` dan `D1` (IS `2018–2023`) untuk profil `XAUUSDc` (`1 oz/lot`, `volume_min = 0,01`) dan `XAUUSDm` (`100 oz/lot`, `volume_min = 0,01`) pada risiko `0,5%` dan `1,0%`.

---

## Eksperimen 2 — Bobot Struktural Long/Short (Anti-Overfit)

Pada Fase 3B, *pooled* `LONG` mencatat `PF 1,564` (`+0,254R`) sementara `SHORT` mencatat `PF 1,013` (`+0,001R`). Namun menghapus *Short* total berisiko *overfit* jika emas memasuki bear market panjang di masa depan.

**Rancangan perbandingan (pada profil granularitas bersih `$50.000`, `0,5%`):**
- **Symmetric (benchmark)**: `1,0× Long / 1,0× Short`
- **Asymmetric**: `1,0× Long / 0,5× Short` (*Short* tetap aktif pada setengah risiko)

**Metode replay murni:** bobot dikalikan langsung pada realized sleeve return `w_i × (pnl_money_i / eq_at_entry_i)` di tanggal sesi *exit* tiap trade dari urutan single-position `$50k @ 0,5%` (urutan blokir posisi tetap identik dan tidak terdistorsi pembulatan `volume_min`). *Combined 50/50* menggabungkan `0,5 × r_A + 0,5 × r_B` per sesi harian.

**Kriteria `KEEP` / `DROP` (Asimetri L/S):**
- **`KEEP`** hanya jika `Asymmetric (1,0× L / 0,5× S)` secara simultan meningkatkan **`Sharpe Daily (√252)`**, meningkatkan **`Calmar`** (dan `Max DD` tidak memburuk), serta tetap menjaga performa kompetitif pada tahun sulit/sideways (`2021–2022`).
- Selainnya: **`DROP`** (pertahankan `Symmetric 1,0× / 1,0×`).

---

## Eksperimen 3 — Rule-Based Regime Filter vs AI Soft-Sizing v2.0 (Purged Expanding WF CV)

Dievaluasi di atas pool trade gabungan `V2-A (H4) + V2-B (D1)` dari profil granularitas bersih (`$50.000`, `0,5%`, IS `2018–2023`).

### 3.1 Fitur Kausal (Maks. 8 Fitur, Dihitung Murni pada Close Bar Sinyal `t`)
1. `is_d1`: `1,0` jika trade `V2-B (D1)`, `0,0` jika `V2-A (H4)`.
2. `direction_is_long`: `1,0` jika *Long*, `0,0` jika *Short*.
3. `adx_14`: Wilder ADX periode `14`.
4. `kaufman_er_20`: *Kaufman Efficiency Ratio* periode `20` = `|close - close.shift(20)| / sum(|diff(close)|, 20)`.
5. `vol_ratio`: `ATR_14 / ATR_100`.
6. `dist_ema200_atr`: `direction × (close - EMA_200) / ATR_14` (bertanda searah posisi).
7. `spread_atr_ratio`: `(spread × point) / ATR_14`.
8. `bar_range_atr`: `(high - low) / ATR_14`.

### 3.2 Target & Model
- **Target biner**: `y = 1` jika `r_multiple > 0`, `0` selainnya.
- **Model AI utama**: `Pipeline([SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(alpha=2.0, max_iter=1000, random_state=42)])` (setara L2 `C = 0,5`, kompatibel penuh dengan `scikit-learn 1.10+`; `SimpleImputer` di-fit murni pada fold latih untuk menangani sedikit trade awal `D1` 2018 sebelum warm-up `EMA_200`/`ATR_100` tanpa `bfill()`).
- **Pembanding probabilitas**: Dummy *base-rate* (rata-rata `y` pada fold latih yang sudah di-*purge*).

### 3.3 Protokol Validasi Bebas Leakage
- **Expanding Purged & Embargoed Walk-Forward CV** (pool diurutkan kronologis berdasarkan `signal_time`):
  - `initial_train_trades = 120`
  - `test_block_trades = 50`
  - **Cross-strategy purge**: buang setiap trade latih (lintas `H4` maupun `D1`) yang interval `[entry_time, exit_time]`-nya beririsan dengan `[min(entry_time_test) - embargo, max(exit_time_test) + embargo]`.
  - **`embargo_hours = 120`** (`5` hari kalender penuh untuk mengisolasi korelasi antar trade *trend-following* berdurasi panjang).

### 3.4 Tiga Varian yang Dibandingkan pada Jendela Tanggal OOF yang Identik
1. **Unfiltered Combined 50/50**: `w = 1,00` untuk seluruh trade OOF.
2. **Simple Rule-Based Regime Soft-Sizing**: `w = 0,50` jika kondisi pasar *choppy* (`adx_14 < 20,0` atau `kaufman_er_20 < 0,25`), `w = 1,00` selainnya (parameter tetap literatur, tanpa tuning).
3. **AI Soft-Sizing v2.0**: pemetaan linear tetap tanpa tuning `p ∈ [0,25; 0,50] → w ∈ [0,50; 1,00]` (terklip; tidak pernah membesarkan risiko di atas `1,0×` baseline).

### 3.5 Kriteria `KEEP` / `DROP` (Occam's Razor)
- **Rule-Based Regime Soft-Sizing**: **`KEEP`** hanya jika memperbaiki **`Sharpe Daily (√252)`** DAN **`Calmar`** (dengan `Max DD` tidak memburuk) atas Unfiltered Combined 50/50 pada jendela OOF. Selainnya: **`DROP`**.
- **AI Soft-Sizing v2.0**: **`KEEP`** hanya jika **semua** syarat berikut terpenuhi pada OOF:
  1. `Log-Loss < Dummy Log-Loss` **DAN** `Brier Score < Dummy Brier Score`.
  2. **`Sharpe Daily (√252)`** DAN **`Calmar`** meningkat (dengan `Max DD` tidak memburuk) atas Unfiltered Combined 50/50.
  Selainnya: **`DROP`**.
