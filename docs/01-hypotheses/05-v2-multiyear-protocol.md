---
title: "Protokol Riset v2.0 — Dataset Multi-Tahun (2018–2026) & Biaya Realistis"
date: 2026-12-24
tags:
  - xauusd
  - protocol
  - v2-0
  - multiyear
  - walk-forward
symbol: XAUUSDm
timeframe: H1
mode: DEMO
status: active
---

# Protokol Riset v2.0 — Multi-Tahun `2018–2026` & Biaya Realistis

Dokumen ini menetapkan protokol baku untuk siklus riset **v2.0** di atas dataset `data/xauusd_h1_multiyear.csv` (**`52.977` closed bar H1**, `2018-01-02` → `2026-12-24 UTC`, `0` gap besar > 5 hari).

> [!CAUTION]
> **Kunci Rapat Holdout v2.0:** Seluruh data **`>= 2024-01-01 00:00 UTC`** dikunci rapat selama fase desain, diagnostik, maupun seleksi fitur/strategi v2.0. **Dilarang** memuat atau mencetak metrik tahun `2024–2026` sampai strategi v2.0 final dibekukan.

## 1. Pembagian Kronologis v2.0

| Segmen | Rentang Tanggal (UTC) | Perkiraan Bar H1 | Status & Peran |
| --- | --- | ---: | --- |
| **IS v2.0** | `2018-01-02 06:00` → `2023-12-31 23:00` | `~35.322` (6 tahun penuh) | **Aktif** — data *segar* yang belum pernah dilihat di v1.0 (mencakup sideways 2018, bull 2019, shock COVID-2020, chop 2021, kenaikan suku bunga 2022, konsolidasi/breakout 2023) |
| **Embargo** | `48` bar H1 pertama sejak `2024-01-01 00:00` | `48` | Pemisah anti-bocor indikator/posisi |
| **Holdout v2.0** | `2024-01-01` → `2026-12-24` (pasca-embargo) | `~17.607` (3 tahun) | **TERKUNCI** — satu kali uji akhir setelah v2.0 dibekukan |

> [!WARNING]
> **Transparansi Integritas Data:** Sebagian jendela Holdout v2.0 (`2025-04-16` → `2026-12-24`) **pernah diobservasi** selama siklus riset v1.0 (sementara `2024-01-01` → `2025-04-15` masih sepenuhnya belum pernah dilihat). Oleh karena itu, **validasi *out-of-sample* murni terakhir tetap wajib dilakukan melalui *forward test* di Akun MT5 Demo**.

## 2. Standar Pembersihan Data & Biaya Realistis v2.0

Berdasarkan audit sensitivitas biaya dan audit kualitas data multi-tahun:

1. **Sanitasi kausal `spread <= 0`**: `21` bar `spread == 0` (`2019: 15`, `2021: 2`, `2023: 4`) diganti secara kausal menggunakan `ffill()` (fallback `200 pts` bila bar awal `<= 0`) lewat `sanitize_spread_causal()`.
2. **Filter spread relatif terhadap volatilitas**: gunakan **`max_spread_atr_ratio = 0,15`** (`spread_price / ATR_14[t] <= 0,15`) sebagai pengganti batas statis `300 pts`, agar adil saat emas `$1.200` (2018), lonjakan COVID-2020 (median `300`, P95 `624 pts`), maupun `$5.500` (2026).
3. **Model biaya langsung memotong PnL terealisasi** (`src/backtest.py`):
   - `spread` aktual (ter-sanitasi) tetap bekerja melalui mekanisme *Bid/Ask barrier*.
   - **`slippage_points = 50 pts/sisi`** (`$0,05/oz` per sisi; total **`100 pts` = `$0,10/oz`** pada entry + SL/market exit, sekaligus buffer konservatif akun Standard Cent). Jarak SL/TP di-anchor ke harga market *sebelum* slippage agar slippage **benar-benar memotong PnL & R-multiple**.
   - `extra_cost_points = 0` (agar tidak *double-counting* dengan `slippage_points`).
   - `commission_per_lot = 0,0` (default akun Exness Standard/Cent spread-based; tersedia untuk stress test akun Raw/Zero).
4. **Uji stres biaya wajib**: `slippage_points = [0, 50, 100, 150]` per sisi untuk memverifikasi ketahanan biaya dan responsivitas engine.
5. **Aturan risiko tetap**: `risk_per_trade_pct = 0,5%` per sleeve (*floor rounding*), `max_daily_loss_pct = 2,0%`, resolusi intra-bar konservatif (**SL lebih dulu**).

## 3. Tujuan Diagnostik Fase 3A (`src/diagnose_v2_is.py`)

Mengukur perilaku Baseline A (Breakout), Baseline B (Pullback), dan Combined 50/50 (baik `Friday flat = ON` maupun `OFF`) pada **6 tahun penuh IS v2.0 (`2018–2023`)** tanpa melakukan tuning parameter:
- Konsistensi performa per tahun (`2018–2023`) di berbagai rezim makro.
- Ada/tidaknya asimetri struktural **Long vs Short** pada emas.
- Efek *Friday flat-before-close* pada ratusan akhir pekan (menguji ulang temuan kontradiktif v1.0!).
- Responsivitas nyata uji stres slippage v2.0.
