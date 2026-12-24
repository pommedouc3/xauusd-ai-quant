---
title: "Hipotesis v1.0 — H1 Session Trend-Breakout & Rencana AI Meta-Labeling"
date: 2026-12-24
tags:
  - xauusd
  - hypothesis
  - baseline-v1
  - meta-labeling
  - fase-2b
symbol: XAUUSDm
timeframe: H1
mode: DEMO
status: pre-registered
---

# Hipotesis v1.0 — H1 Session Trend-Breakout & Rencana Meta-Labeling

Dokumen ini **di-registrasi sebelum** melihat hasil backtest agar aturan strategi Baseline v1.0 tetap objektif dan tidak mengalami *overfitting* / *data snooping*. Dasar empiris diambil dari [00-eda-xauusd.md](00-eda-xauusd.md).

> [!IMPORTANT]
> **Kunci Data *Out-of-Sample* (OOS):** Seluruh eksperimen Fase 2B **WAJIB** hanya memakai data `XAUUSDm` timeframe **`H1` In-Sample (`<= 2026-06-30 23:00 UTC`, `7.105` bar)**. Data OOS (`>= 2026-07-01 00:00 UTC`) **dikunci** dan tidak boleh dibaca atau dievaluasi sebelum strategi & Lapis 2 final dibekukan. Dataset `data/xauusd_m15.csv` tidak dipakai sama sekali karena 100% berada di dalam periode OOS H1.

## 1. Rasional Pasar (Berbasis EDA)

1. **Puncak likuiditas & ekspansi range** terjadi pada sesi London hingga overlap London–New York (`07:00–16:00 UTC`, memuncak di `13:00–14:00 UTC` dengan range rata-rata `$27/oz`).
2. **Risiko rollover & pelebaran spread ekstrem** muncul pada `19:00–22:00 UTC` (ekor spread mencapai `768–773 pts` pada `19:00–20:00 UTC`, serta *daily trading break* Exness pada `21:00–22:00 UTC`).
3. **Volatility clustering kuat** (`|ret|` ACF lag 1 = `+0,2525`) dan ekor distribusi tebal (`excess kurtosis = 19,44`, `skew = -1,04`), sehingga strategi *trend-breakout* dengan SL/TP adaptif berbasis ATR lebih selaras dengan struktur pasar dibanding *scalping mean-reversion* lag-1.

## 2. Spesifikasi Strategi Baseline v1.0 (Lapis 1 — Primary Model)

- **Instrumen & Timeframe**: `XAUUSDm`, **`H1` closed bars** (`start_pos=1`, UTC).
- **Eksekusi Kausal**: Sinyal dievaluasi dari penutupan bar **`t`** (`close[t]`) dan dieksekusi pada pembukaan bar **`t+1`** (`open[t+1]`). Tidak ada fitur yang memakai data masa depan.
- **Parameter Baseline v1.0 (Ditetapkan di awal — tanpa tuning):**
  - **Filter Tren EMA**: `EMA_50` dan `EMA_200` pada `close`.
    - Bias *Long*: `close[t] > EMA_50[t] > EMA_200[t]`
    - Bias *Short*: `close[t] < EMA_50[t] < EMA_200[t]`
  - **Trigger Breakout Donchian (`N = 20` bar sebelumnya)**:
    - `donchian_high[t] = max(high[t-20 ... t-1])` (`high.shift(1).rolling(20).max()`)
    - `donchian_low[t] = min(low[t-20 ... t-1])` (`low.shift(1).rolling(20).min()`)
    - *Long*: `close[t] > donchian_high[t]` dan bias *Long*.
    - *Short*: `close[t] < donchian_low[t]` dan bias *Short*.
  - **Filter Sesi & Rollover (UTC)**:
    - Jam entry yang diizinkan (pada `open` bar `t+1`): **`07:00–16:00 UTC`** (sesi aktif London–awal New York / overlap).
    - Jam blokir wajib (selalu ditolak): **`19:00, 20:00, 21:00, 22:00 UTC`**.
  - **Filter Spread Maksimum**: Tolak entry bila `spread > 300 pts` (`$0,300/oz`).
  - **Posisi Maksimum**: `1` posisi terbuka pada satu waktu (tanpa *pyramiding* / *hedging*).

## 3. Manajemen Risiko & Asumsi Biaya Transaksi

- **Stop Loss (SL) Wajib**: `1,5 × ATR_14[t]` dari harga fill entry (Wilder RMA ATR-14 dihitung secara kausal hingga bar `t`).
- **Take Profit (TP)**: `3,0 × ATR_14[t]` dari harga fill entry (`R:R = 1 : 2,0` nominal sebelum biaya).
- **Ukuran Lot Dinamis (`src/risk_manager.py`)**:
  - Risiko per trade default: **`0,5%` ekuitas** (`risk_per_trade_pct = 0.005`).
  - Dihitung dari spesifikasi kontrak simbol (`trade_tick_value`, `trade_tick_size`, `volume_min`, `volume_step`, `volume_max`) dengan pembulatan **ke bawah (`floor`)** agar risiko aktual tidak pernah melebihi batas.
  - Kompatibel untuk akun Standard USD (`XAUUSDm`, saldo `USD`) maupun Standard Cent (`XAUUSDc`, saldo `USC`).
  - Bila lot hasil hitung `< volume_min`, trade **dilewati** (tidak pernah dipaksa naik ke `volume_min`).
- **Circuit Breaker *Max Daily Loss***: **`2,0%`** dari ekuitas awal hari UTC (*mark-to-market*, mencakup realized + unrealized). Bila tersentuh, pembukaan posisi baru dihentikan hingga hari UTC berikutnya.
- **Biaya Transaksi Konservatif**:
  - Gunakan kolom **`spread` aktual per bar** dari MT5 CSV (mengikuti pergeseran rezim `160 → 280 pts`).
  - Ditambah buffer **`extra_cost_points = 100 pts`** (`$0,100/oz`) untuk slippage dan selisih spread potensial akun Standard Cent.
  - Pada chart Bid MT5: *Long* masuk di `Ask = open + (spread + extra)` dan keluar di `Bid`; *Short* masuk di `Bid = open` dan keluar di `Ask = Bid + (spread + extra)`.
- **Resolusi SL/TP Intra-Bar Konservatif**: Bila dalam satu candle `high` dan `low` menyentuh SL maupun TP sekaligus, diasumsikan **SL kena lebih dulu**.

## 4. Kriteria Evaluasi Baseline v1.0 (In-Sample)

Metrik wajib yang dicatat pada `docs/02-backtest-logs/01-baseline-v1-is.md`:
- Total Return (%), CAGR (%), Sharpe Ratio (disetahunkan), Profit Factor, Max Drawdown (%), Win Rate (%), Expectancy (R-multiple), jumlah trade (total, long, short), total biaya transaksi, dan frekuensi pemicu *max daily loss*.
- Perbandingan langsung terhadap *Buy & Hold* `XAUUSDm` pada rentang IS yang sama (dengan biaya entry 1× spread + buffer).

## 5. Rencana Lapis 2 — AI Meta-Labeling (Fase 2C)

Setelah Baseline v1.0 (Lapis 1) terverifikasi dan unit test lolos:
1. **Labeling (Triple-Barrier)**: Untuk setiap sinyal entry Baseline v1.0 di IS, beri label biner `y = 1` jika menyentuh TP (`+3,0 ATR`) sebelum SL (`-1,5 ATR`) dalam batas waktu holding (mis. `48–72` bar H1), dan `y = 0` jika terkena SL / timeout rugi.
2. **Fitur Kausal (hanya data `<= bar t`)**:
   - Rezim volatilitas: persentil `ATR_14` (rolling 120 bar), rasio `ATR_14 / ATR_100`.
   - Kekuatan tren & struktur breakout: slope `EMA_50` & jarak `(EMA_50 - EMA_200) / ATR_14`, margin breakout `(close - donchian) / ATR_14`, rasio body-to-range candle `t`.
   - Konteks waktu & biaya: encoding siklik `sin/cos` jam UTC, rasio `spread / ATR_14`, persentil spread.
3. **Validasi Bebas Leakage**: Gunakan *Purged / Embargoed Walk-Forward CV* di dalam IS (`<= 2026-06-30`), mulai dari model sederhana terregularisasi (Logistic Regression / LightGBM dangkal). Dilarang menyentuh OOS saat memilih fitur, hyperparameter, maupun *threshold* probabilitas.
4. **Integrasi Lapis 2**: Model meta bertindak sebagai filter (dan opsional *bet sizing* proporsional `p_win`) terhadap sinyal Lapis 1 — hanya mengambil sinyal ketika `p_win >= threshold_is`. Evaluasi OOS (`>= 2026-07-01` dengan embargo `48` bar) hanya dilakukan **sekali** setelah Lapis 1 + Lapis 2 final dibekukan.
