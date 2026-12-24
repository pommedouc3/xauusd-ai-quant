---
title: "Hipotesis Pembanding — Baseline B (H1 Confirmed Trend-Pullback) vs Baseline A (Breakout)"
date: 2026-12-24
tags:
  - xauusd
  - hypothesis
  - pullback
  - baseline-comparison
  - in-sample
symbol: XAUUSDm
timeframe: H1
segment: IN_SAMPLE_ONLY
mode: DEMO
status: pre-registered
---

# Hipotesis Pembanding — Baseline A (Breakout) vs Baseline B (Confirmed Trend-Pullback)

Dokumen ini **di-registrasi sebelum** menjalankan backtest Baseline B untuk menguji apakah pendekatan *trend-pullback* terkonfirmasi memiliki *edge* yang setara atau saling melengkapi (*low correlation*) terhadap Baseline A (`Session Trend-Breakout`, lihat [01-h1-breakout-meta-labeling.md](01-h1-breakout-meta-labeling.md)).

> [!IMPORTANT]
> **Kunci Data *Out-of-Sample* (OOS):** Evaluasi perbandingan ini **WAJIB** hanya memakai data `XAUUSDm` timeframe **`H1` In-Sample (`<= 2026-06-30 23:00 UTC`, `7.105` bar)**. Data OOS (`>= 2026-07-01 00:00 UTC`) dan `data/xauusd_m15.csv` tetap terkunci.

## 1. Perbandingan Hipotesis Ekonomi

- **Baseline A (`strategy_baseline.py` — Breakout):** Menangkap ekspansi momentum saat harga menembus batas Donchian-20. Keunggulannya adalah tidak pernah ketinggalan tren eksplosif; kelemahannya adalah rawan *false breakout* saat pasar *chop*.
- **Baseline B (`strategy_pullback.py` — Confirmed Trend-Pullback):** Menunggu harga mengoreksi dulu ke zona *mean* jangka pendek (`EMA 20` / `EMA 50`) di dalam tren makro (`EMA 50` vs `EMA 200`), lalu masuk hanya setelah muncul candle konfirmasi searah tren (menghindari *catching a falling knife*). Secara teori, titik masuk *pullback* lebih dekat ke nilai rata-rata sehingga bisa memiliki korelasi rendah dengan sinyal breakout saat fase konsolidasi/tren bertahap.

## 2. Spesifikasi Pre-Registered Baseline B (`src/strategy_pullback.py`)

Tanpa mengubah `src/backtest.py` maupun `src/risk_manager.py`, seluruh parameter non-sinyal disamakan persis dengan Baseline A:

- **Filter Tren**: `EMA_50 > EMA_200` (bias *Long*) atau `EMA_50 < EMA_200` (bias *Short*).
- **Zona Pullback** (terjadi dalam `1–3` bar sebelumnya, yaitu `[t-3, t-2, t-1]` menggunakan `shift(1).rolling(3)`):
  - *Long*: minimal 1 bar sempat menyentuh `low <= max(EMA_20, EMA_50)`.
  - *Short*: minimal 1 bar sempat menyentuh `high >= min(EMA_20, EMA_50)`.
- **Pengaman Anti-Reversal (tidak menembus jauh melawan `EMA_200`)**:
  - Dalam `[t-3..t-1]`, `close` tidak menembus lebih dari `0,5 × ATR_14` melawan `EMA_200` (*Long*: `close >= EMA_200 - 0,5 × ATR_14`; *Short*: `close <= EMA_200 + 0,5 × ATR_14`), dan pada bar `t`, `close` tetap di sisi tren `EMA_200`.
- **Konfirmasi Masuk Bar `t` (anti menangkap pisau jatuh)**:
  - *Long*: `close[t] > EMA_20[t]` **dan** candle bullish (`close[t] > open[t]`).
  - *Short*: `close[t] < EMA_20[t]` **dan** candle bearish (`close[t] < open[t]`).
- **Eksekusi, Sesi, Biaya & Risiko (Identik dengan Baseline A)**:
  - Entry pada `open[t+1]`, jam entry `07:00–16:00 UTC`, blokir wajib `19:00–22:00 UTC`, spread `<= 300 pts`.
  - SL / TP: `1,5 × ATR_14` / `3,0 × ATR_14` (resolusi intra-bar konservatif: SL lebih dulu).
  - Biaya: spread aktual per bar + `extra_cost_points = 100 pts` (`$0,100/oz`).
  - Risiko: `0,5%` ekuitas per trade (*floor rounding*), *max daily loss* `2,0%`.

## 3. Rencana Evaluasi Portofolio

1. **Sanity Check Baseline A**: Verifikasi bahwa `avg_win = +2,023R` murni berasal dari `TP_GAP` (bukan bug biaya/tanda), serta bandingkan formula Sharpe *hourly* vs *daily resampled* (`sqrt(252)` & frekuensi observasi).
2. **Adu Strategi (IS Only)**:
   - Baseline A (Breakout, risiko `0,5%`)
   - Baseline B (Pullback, risiko `0,5%`)
   - **Combined (50/50)**: portofolio gabungan dengan rata-rata *daily return* `0,5 × r_A + 0,5 × r_B` (setara alokasi modal 50/50 atau risiko efektif `0,25%` per strategi terhadap total ekuitas tanpa terdistorsi *lot-floor* `0,01` akun `$10k`), plus korelasi Pearson *daily return* antara A dan B.
