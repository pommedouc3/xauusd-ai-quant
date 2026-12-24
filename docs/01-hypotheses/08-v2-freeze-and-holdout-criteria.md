---
title: "Final Freeze v2.0 & Kriteria One-Shot Holdout (2024-01-01 → 2026-12-24 UTC)"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - freeze
  - holdout
  - pre-registration
symbol: XAUUSDm
timeframes:
  - H4
  - D1
segment: PRE_HOLDOUT_FREEZE
mode: DEMO
status: frozen
---

# Final Freeze v2.0 & Kriteria Lulus One-Shot Holdout (`2024–2026`)

Dokumen ini **membekukan seluruh konfigurasi strategi v2.0 dan kriteria lulus** *sebelum* data Holdout (`>= 2024-01-01 UTC`) pernah dimuat atau dievaluasi.

- **Pre-Holdout Freeze Commit**: **`4b57366`** (`feat: add Phase 3C sizing, asymmetry, and purged WF regime/AI v2.0 evaluation (IS only)`).
- **Kode inti beku (dilarang diubah pasca-Holdout)**: `src/data_utils.py`, `src/backtest.py`, `src/risk_manager.py`, `src/strategy_trend_v2.py`.

> [!CAUTION]
> **Disiplin One-Shot:** Setelah `src/evaluate_v2_holdout.py --confirm-unlock-holdout` dijalankan, **dilarang** mengubah parameter, aturan exit, bobot arah, maupun kode inti berdasarkan hasil Holdout.

---

## 1. Konfigurasi Beku Kandidat Utama (`Frozen v2.0`)

- **Portofolio**: **Combined 50/50** (`0,5 × r_H4 + 0,5 × r_D1` per sesi harian NY-rollover):
  - **`V2-A` (`H4` Chandelier Trend-Breakout)**: `EMA_200`, `Donchian_20 shift(1)`, blokir bucket `20:00 UTC`, SL awal `2,0 × ATR_14`, tanpa TP tetap (`tp_price = None`), trailing Chandelier `3,0 × ATR_14` (kausal, monotonic *ratchet*), `friday_flat_enabled = False`.
  - **`V2-B` (`D1` Classic Turtle System 1, `d1_session_offset_hours = 2`)**: `Donchian_20 shift(1)` (*Long* & *Short*), SL awal `2,0 × ATR_14`, tanpa TP tetap (`tp_price = None`), trailing channel `Donchian_10` berlawanan (kausal, monotonic *ratchet*), `friday_flat_enabled = False`.
- **Pembobotan Arah**: **`Asymmetric (1,0× Long / 0,5× Short)`** (hasil `KEEP` Fase 3C, dievaluasi via *realized-on-exit replay* tervalidasi sehingga kode inti tetap beku; selisih `replay_1x` vs MTM akan dilaporkan transparan). *Short* tetap aktif pada bobot `0,5×`.
- **Profil Risiko & Modal Dasar**: `base risk = 0,5%`/sleeve pada profil granularitas bersih **`$50.000`** (ekuivalen **`$500 USD / 50.000 USC`** di akun Real Standard Cent `XAUUSDc`, `1 oz/lot`, `volume_min = 0,01`), *max daily loss* `2,0%`.
- **Asumsi Biaya Realistis**: `spread` aktual pembuka bucket (sanitasi kausal, `spread = first`), **`slippage_points = 50 pts/sisi`** (`100 pts` = `$0,10/oz` pada entry + SL/TRAIL/market exit), `extra_cost_points = 0`, `commission_per_lot = 0,0`, **`max_spread_atr_ratio = 0,15`**.
- **Komponen yang Di-`DROP` (TIDAK digunakan pada `Frozen v2.0`)**:
  - `H4 Friday flat-before-close` (`OFF` — merusak *edge* H4 di Fase 3B).
  - Rule-Based Regime Filter (`ADX_14 < 20` atau `Kaufman ER_20 < 0,25`) — `DROP` di Fase 3C.
  - AI Soft-Sizing v2.0 (`LogReg alpha=2,0`) — `DROP` di Fase 3C.

---

## 2. Batas Holdout & Embargo

- **Sumber data**: `data/xauusd_h1_multiyear.csv` (UTC).
- **Warm-up indikator**: resampling kausal penuh (`H4` & `D1`) dan sinyal dihitung di atas histori sebelumnya (tanpa *fitting* apa pun).
- **Embargo**: mulai posisi **flat** dengan ekuitas segar setelah **`48` bar H1** sejak `2024-01-01 00:00 UTC` (`holdout_start_session = (ts_embargo + 2h).ceil("1D")`, sehingga **nol** bar H1 pra-embargo masuk ke candle pertama `H4` maupun `D1`).
- **Ujung Holdout**: bar tertutup terakhir `2026-12-24 UTC`.

> [!WARNING]
> **Catatan Transparansi Kebocoran Parsial:** Sebagian rentang **`2025-04` → `2026-12`** di dalam Holdout v2.0 pernah diobservasi saat siklus riset **v1.0** (pada timeframe `H1` strategi berbeda). Oleh karena itu, meskipun strategi v2.0 (`H4`/`D1`) belum pernah dijalankan di periode `2024–2026`, **ujian OOS 100% baru dan murni tetap di Fase 4: MT5 Demo Forward Test (Shadow Desk)**.

---

## 3. Kriteria Lulus (`PASS`) Menuju Fase 4 (MT5 Demo Forward Test / Shadow Desk)

Seluruh **5 kriteria wajib** di bawah ini berlaku untuk kandidat utama **`Frozen v2.0`** (`Combined 50/50 Asymmetric`, `$50k @ 0,5%`, `slippage = 50 pts/sisi`):

| # | Metrik | Ambang Lulus | Catatan |
| :---: | --- | :---: | --- |
| 1 | **Total Return bersih** | **`> 0,0%`** | Setelah `spread` aktual + `50 pts/sisi` |
| 2 | **Profit Factor gabungan (A+B)** | **`>= 1,15`** | Dihitung dari PnL trade berbobot (`1,0L/0,5S`); PF unweighted dilaporkan berdampingan |
| 3 | **`Sharpe Daily (√252)`** | **`>= 0,50`** | Konsisten dengan profil IS `ShpD 0,556` |
| 4 | **Max DD Harian** | **`<= 10,0%`** | Jauh di bawah drawdown Buy & Hold |
| 5 | **Worst Single-Trade R** | **`>= -2,00R`** | Dihitung dari **R mentah unweighted** (ketahanan *weekend gap* dengan `FF=OFF` tidak disembunyikan oleh bobot `0,5×`) |

## 4. Pembanding Transparan (Hanya Pelaporan, Tanpa Ganti Pemenang)

- `V2-A (H4)` solo (`Asymmetric` & `Symmetric`)
- `V2-B (D1)` solo (`Asymmetric` & `Symmetric`)
- `Combined 50/50 Symmetric (1,0× L / 1,0× S)` (`$50k @ 0,5%`, *replay* & MTM asli)
- `Combined 50/50 Asymmetric` pada modal kecil **`$10k @ 0,5%`** (ekuivalen `$100` Cent) + laporan `skipped_min_lot` per tahun saat harga emas tinggi
- `Buy & Hold XAUUSDm` pada jendela sesi identik
- Breakdown per tahun (**`2024`**, **`2025`**, **`2026`**) + sub-jendela **`2026-07-01` → `2026-12-24`** (periode *whipsaw* yang menjatuhkan v1.0)
- Uji stres slippage **`[0, 50, 100, 150] pts/sisi`** pada kandidat utama
- Estimasi kebutuhan modal `XAUUSDc` aktual pada `2 × ATR_14` Holdout (`2024–2026`)
