---
title: "Hipotesis Fase 3B — Trend-Following Timeframe Tinggi (H4 Chandelier & D1 Turtle S1)"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - hypothesis
  - trend-following
  - h4
  - d1
  - fase-3b
symbol: XAUUSDm
timeframes:
  - H4
  - D1
segment: V2_IN_SAMPLE_ONLY
mode: DEMO
status: pre-registered
---

# Hipotesis Fase 3B — Trend-Following `H4` & `D1` (IS v2.0 `2018–2023`)

Dokumen ini **di-registrasi sebelum** menjalankan backtest `V2-A` maupun `V2-B`, tanpa *grid search* atau optimasi parameter. Dasar pivot dari `H1` ke `H4`/`D1` berasal dari temuan Fase 3A ([05-v2-is-baseline-diagnostics.md](../02-backtest-logs/05-v2-is-baseline-diagnostics.md)): pada `H1`, `88,7%` dari total rugi 6 tahun berasal dari biaya transaksi atas `1.811` trade dan TP ketat `3,0 ATR` memotong tren makro emas.

> [!CAUTION]
> **Kunci Holdout v2.0:** Evaluasi Fase 3B hanya menggunakan **`data/xauusd_h1_multiyear.csv` `<= 2023-12-31 23:00 UTC`** (`35.322` bar H1). Data **`>= 2024-01-01 UTC`** tetap terkunci rapat.

## 1. Standar Resampling Kausal (`src/data_utils.py`)

- `open = first`, `high = max`, `low = min`, `close = last`, `tick_volume = sum`.
- **`spread = first`**: hanya mengambil spread bar H1 pembuka di tiap bucket (bebas *look-ahead*, bukan `mean`/`max`).
- **`H4` (UTC)**: bucket kiri `00, 04, 08, 12, 16, 20 UTC` (`9.571` bar di IS); bucket `20:00 UTC` (rata-rata hanya `2,45` bar H1, mencakup break harian & buka Minggu `22:00–23:00 UTC`) diblokir untuk entry baru.
- **`D1` (NY-rollover aligned, `d1_session_offset_hours = 2`)**: menggabungkan bar Minggu `22:00–23:00 UTC` ke sesi Senin sehingga menghasilkan `1.549` candle harian penuh (menghilangkan `310` stub candle pendek Minggu malam yang mendistorsi `ATR_14(D1)` dan `Donchian 20/10`).

## 2. Spesifikasi 2 Kandidat Klasik (Parameter Standar Literatur, Tanpa Optimasi)

### Kandidat V2-A — `H4` Chandelier Trend-Breakout
- **Tren**: `Close > EMA_200(H4)` (*Long*) / `Close < EMA_200(H4)` (*Short*).
- **Entry**: `Close` menembus `Donchian_20 shift(1)` searah tren; entry pada `open[t+1]`; blokir bucket `20:00 UTC`; `max_spread_atr_ratio = 0,15`.
- **Risiko & Exit**: Initial SL = `2,0 × ATR_14(H4)`, **tanpa TP tetap (`tp_price = None`)**, **Chandelier Trailing Stop** = `highest_high_since_entry - 3,0 × ATR_14` (*Long*) / `lowest_low_since_entry + 3,0 × ATR_14` (*Short*), di-update kausal dari data close bar `<= i - 1` dan hanya bergerak searah profit (*ratchet*). Risk `0,5%` per trade.
- **Friday flat**: tabel utama menggunakan `OFF`; `ON` (blokir Jumat `>= 15:00`, tutup `20:00 UTC`) dilaporkan berdampingan secara transparan.

### Kandidat V2-B — `D1` Classic Turtle System 1
- **Entry**: `Close` menembus `Donchian_20 shift(1)` pada bar harian `D1` (*Long* & *Short*, tanpa filter EMA); entry pada `open[t+1]`; `max_spread_atr_ratio = 0,15`.
- **Risiko & Exit**: Initial catastrophe SL = `2,0 × ATR_14(D1)`, **tanpa TP tetap (`tp_price = None`)**, trailing channel exit **`Donchian_10`** berlawanan (di close bar `t`, simpan `low.rolling(10).min()` / `high.rolling(10).max()` untuk dipakai kausal sejak open bar `t+1`, di-*ratchet* `max(initial_sl, donchian10_low)` untuk *Long* dan `min(initial_sl, donchian10_high)` untuk *Short*). Risk `0,5%` per trade.

## 3. Asumsi Biaya & Ekspektasi Statistik

- Biaya default v2.0: `spread` aktual pembuka bucket (ter-sanitasi) + **`slippage_points = 50 pts/sisi`** (`100 pts` = `$0,10/oz` pada entry + SL/TRAIL/market exit), `extra_cost_points = 0`, `commission_per_lot = 0,0`.
- *Catatan ukuran sampel*: Strategi harian `V2-B (D1)` pada satu instrumen selama 6 tahun secara alami menghasilkan trade rendah (~`50–90` trade); oleh karena itu kombinasi portofolio **V2-A + V2-B (50/50)**, breakdown per tahun (`2018–2023`), dan asimetri `Long` vs `Short` dievaluasi bersama.

## 4. Pertanyaan Riset yang Dijawab

1. Apakah *gross edge* dan *net edge* (setelah `spread + 50 pts/sisi`) berbalik **positif** saat turun frekuensi ke `H4`/`D1` dan TP ketat dilepas?
2. Berapa besar rasio biaya (`spread/ATR` & `cost / gross PnL`) berkurang dibanding `H1`?
3. Apakah emas menunjukkan **secular upward drift** (*Long* jauh mengungguli *Short*) selama `2018–2023`?
4. Seberapa tahan keduanya pada uji stres `slippage_points = [0, 50, 100, 150]` pts/sisi?
