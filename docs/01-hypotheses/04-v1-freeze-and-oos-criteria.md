---
title: "Final Freeze v1.0 & Kriteria Kelulusan One-Shot OOS"
date: 2026-12-24
tags:
  - xauusd
  - freeze
  - oos-criteria
  - v1-0
symbol: XAUUSDm
timeframe: H1
mode: DEMO
pre_oos_commit: 694b9da
status: frozen-before-oos
---

# Final Freeze v1.0 & Kriteria One-Shot *Out-of-Sample* (OOS)

Dokumen ini membekukan konfigurasi strategi **v1.0** dan seluruh kriteria **PASS / FAIL** **SEBELUM** data OOS (`>= 2026-07-01 UTC`) dibuka pertama kali. Bukti *timestamp* pra-OOS tersimpan di Git commit **`694b9da`** (`origin/main`).

> [!CAUTION]
> **Aturan Keras One-Shot OOS:** Setelah `src/evaluate_oos.py --confirm-unlock-oos` dijalankan, **DILARANG** mengubah parameter strategi, aturan exit, filter jam/spread, atau kode inti (`strategy_baseline.py`, `strategy_pullback.py`, `risk_manager.py`, `backtest.py`) untuk mengejar hasil OOS yang lebih baik.

## 1. Konfigurasi Beku Kandidat v1.0

| Komponen | Nilai Beku |
| --- | --- |
| Portofolio | **Combined 50/50** — `50%` Baseline A (**Breakout**) + `50%` Baseline B (**Pullback**) via rata-rata *daily return* (`0,5 × r_A + 0,5 × r_B`, setara risiko efektif `0,25%` per sleeve terhadap total ekuitas; metode identik dengan `compare_baselines.py`) |
| Instrumen & Timeframe | `XAUUSDm`, **`H1` closed bars** (`start_pos=1`, UTC). `data/xauusd_m15.csv` tidak dipakai. |
| Baseline A (`src/strategy_baseline.py`) | `EMA(50/200)` + `Donchian(20, shift(1))`, entry `07:00–16:00 UTC`, blokir `19:00–22:00 UTC`, spread `<= 300 pts` |
| Baseline B (`src/strategy_pullback.py`) | `EMA(50/200)` + pullback `EMA(20/50)` (`lookback=3`, `max_breach=0,5 ATR`) + konfirmasi searah tren di atas/bawah `EMA(20)`, entry `07:00–16:00 UTC`, blokir `19:00–22:00 UTC`, spread `<= 300 pts` |
| SL / TP & Eksekusi | `SL = 1,5 × ATR(14)`, `TP = 3,0 × ATR(14)`, sinyal close `t` → entry `open[t+1]`, intra-bar **SL lebih dulu** |
| Manajemen Risiko | `risk_per_trade_pct = 0,5%` per sleeve (*floor rounding* spesifikasi simbol), `max_daily_loss_pct = 2,0%` |
| Proteksi Akhir Pekan | **`friday_flat_enabled = True`** — blokir entry baru Jumat `>= 15:00 UTC`, tutup paksa posisi terbuka pada open bar Jumat `20:00 UTC` |
| Asumsi Biaya | Kolom `spread` aktual per bar + **`extra_cost_points = 100 pts`** (`$0,100/oz` buffer slippage / selisih akun Cent) |
| AI Meta-Labeling (Fase 2C) | **`DROPPED`** untuk v1.0 (berdasarkan prinsip *Occam's Razor*) |

## 2. Batas Evaluasi & Protokol Embargo OOS

- **Batas awal OOS**: `2026-07-01 00:00 UTC` (sesuai [00-eda-xauusd.md](00-eda-xauusd.md)).
- **Warm-up indikator kausal**: `EMA`, `Donchian`, dan `ATR_14` dihitung secara murni kausal (tanpa *fitting*) menggunakan histori sebelumnya agar indikator sudah siap sejak awal OOS.
- **Embargo & *flat start***: `48` bar H1 pertama sejak `2026-07-01 00:00 UTC` dilewati sebagai **embargo**; simulasi trade OOS dimulai dalam kondisi **posisi flat** dengan ekuitas awal `$10.000,00` hingga bar terakhir (`2026-12-24 07:00 UTC`).

## 3. Kriteria Lulus Menuju *Forward Test* Akun Demo (Combined 50/50 Frozen v1.0)

| # | Kriteria | Ambang Lulus | Tujuan |
| :---: | --- | :---: | --- |
| 1 | **Total Return bersih** (setelah spread aktual + `100 pts`) | **`> 0,0%`** | Memastikan *edge* positif bersih di luar sampel |
| 2 | **Profit Factor gabungan** (seluruh trade A + B) | **`>= 1,15`** | Memastikan rasio profit/rugi tahan biaya transaksi |
| 3 | **`Sharpe Daily (√252)`** | **`>= 0,80`** | Konsistensi *risk-adjusted return* memadai |
| 4 | **Max Drawdown Harian** | **`<= 8,0%`** | Drawdown terkendali sesuai toleransi akun kecil/Demo |
| 5 | **Worst Single-Trade R** (A & B) | **`>= -1,50R`** | Memverifikasi efektivitas *Friday flat* terhadap risiko gap |

## 4. Diagnostik Tambahan & Catatan Transparansi

- **Sensitivitas biaya (hanya pelaporan, tanpa tuning)**: jalankan pada `extra_cost_points = [0, 100, 200, 300]`.
- **Pembanding transparan `Friday flat = OFF`**: tampilkan 1 baris ringkasan Combined 50/50 `OFF` pada `extra_cost_points=100` khusus untuk mengecek apakah aturan *Friday flat* tetap efektif meredam ekor risiko di OOS.
- **Keterbatasan ukuran sampel**: Rentang OOS ~`5,8` bulan (`~2.847` bar H1 pasca-embargo) memiliki jumlah trade terbatas; lulus uji OOS adalah syarat **masuk *forward test* MT5 Demo**, bukan bukti profitabilitas jangka panjang atau izin akun live.
- **Catatan transparansi Fase 2C**: Evaluasi pool AI Meta-Labeling pada Fase 2C sebelumnya dijalankan dengan mode `friday_flat_enabled=False` (untuk mengisolasi efek AI terhadap perbandingan Breakout vs Pullback baseline).
