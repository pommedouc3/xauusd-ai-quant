---
title: "Backtest Log #05 — Fase 3A Diagnostik Lintas Rezim IS v2.0 (2018–2023)"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - diagnostics
  - multiyear
  - in-sample
symbol: XAUUSDm
timeframe: H1
segment: V2_IN_SAMPLE_ONLY
mode: DEMO
status: review-pending
---

# Backtest Log #05 — Diagnostik Lintas Rezim IS v2.0 (`2018–2023`)

Laporan ini mendokumentasikan hasil diagnostik aturan v1.0 (**tanpa tuning**) di atas **6 tahun data *segar* IS v2.0** (`2018-01-02 06:00` → `2023-12-29 21:00 UTC`, **`35.322` closed bar H1**) memakai engine biaya realistis v2.0 (`spread` aktual ter-sanitasi + `slippage_points = 50 pts/sisi` + `max_spread_atr_ratio = 0,15`). Protokol lengkap: [05-v2-multiyear-protocol.md](../01-hypotheses/05-v2-multiyear-protocol.md).

- Grafik diagnostik multi-panel: [v2_is_regime_diagnostics.png](../../results/v2_is_regime_diagnostics.png)
- Ringkasan JSON lengkap: [v2_is_regime_diagnostics.json](../../results/v2_is_regime_diagnostics.json)

> [!CAUTION]
> **Status Holdout v2.0:** **TERKUNCI.** Data **`>= 2024-01-01 00:00 UTC`** tidak dimuat dan tidak dievaluasi.
> **Temuan Kunci:** Di atas `1.811` trade selama 6 tahun, strategi **H1 `EMA 50/200 + Donchian/Pullback` (`SL 1,5 / TP 3,0 ATR`) tidak memiliki *edge* bersih positif** (`-22,87%` OFF / `-23,46%` ON). Reli parabolik `2025–awal 2026` di v1.0 ternyata menutupi kelemahan struktural strategi H1 frekuensi tinggi!

## 1. Ringkasan 6 Tahun IS v2.0 (`2018–2023`)

| Strategi | FF | Total Return | CAGR | `ShpD √252` | Max DD | Trades | WR | PF | Exp (R) | Worst R | `SLg` / `TPg` / `FF` | Total Cost (`Slip$`) |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: |
| **A (Breakout)** | OFF | `-14,75%` | `-2,63%` | `-0,316` | `20,08%` | `668` | `31,9%` | `0,924` | `-0,049R` | `-1,621R` | `2 / 7 / 0` | `$1.663,67` (`$462,10`) |
| **B (Pullback)** | OFF | `-31,06%` | `-6,02%` | `-0,609` | `39,33%` | `1.143` | `31,8%` | `0,887` | `-0,063R` | `-1,621R` | `2 / 4 / 0` | `$2.401,51` (`$673,40`) |
| **Combined 50/50** | OFF | **`-22,87%`** | `-4,24%` | `-0,583` | `28,05%` | `1.811` | `31,8%` | `0,902` | `-0,058R` | `-1,621R` | `4 / 11 / 0` | `$4.065,18` (`$1.135,50`) |
| **A (Breakout)** | ON | `-22,58%` | `-4,18%` | `-0,569` | `27,99%` | `643` | `32,2%` | `0,871` | `-0,082R` | **`-1,042R`** | **`0`** / `2 / 34` | — |
| **B (Pullback)** | ON | `-25,21%` | `-4,73%` | `-0,476` | `34,27%` | `1.132` | `33,4%` | `0,909` | `-0,051R` | **`-1,045R`** | **`0`** / `2 / 58` | — |
| **Combined 50/50** | ON | **`-23,46%`** | `-4,37%` | `-0,631` | `28,67%` | `1.775` | `33,0%` | `0,894` | `-0,062R` | **`-1,045R`** | **`0`** / `4 / 92` | `$4.140,52` (`$1.165,50`) |
| **Buy & Hold** | — | `+56,25%` D (`+57,48%` H) | `+7,74%` | `+0,531` | `21,36%` | — | — | — | — | — | — | — |

- Filter `max_spread_atr_ratio = 0,15` memblokir `8` entry pada A dan `24` entry pada B (termasuk lonjakan ekstrem COVID-2020) sambil tetap membolehkan perdagangan normal.
- Korelasi harian A vs B tetap moderat-rendah: **`+0,3362`** (`FF OFF`) / **`+0,3281`** (`FF ON`).

## 2. Breakdown per Tahun (`2018–2023`, `FF OFF` / pembanding `ON`)

| Tahun | Rezim Pasar (`B&H`) | A Ret (PF) OFF | B Ret (PF) OFF | Comb 50/50 OFF (ShpD / DD / T / PF / Exp) | Comb 50/50 ON |
| :---: | :---: | ---: | ---: | --- | ---: |
| **2018** | Sideways/Turun (`-2,85%`) | `-7,37%` (`0,793`) | `-12,04%` (`0,777`) | `-9,64%` (`-1,45` / `11,13%` / `275` / `0,783` / `-0,153R`) | `-7,42%` |
| **2019** | Bull (`+18,42%`) | `-6,33%` (`0,796`) | `-9,07%` (`0,849`) | `-7,61%` (`-1,17` / `10,37%` / `278` / `0,829` / `-0,117R`) | `-8,22%` |
| **2020** | COVID Shock/Bull (`+23,92%`) | **`+6,77%` (`1,184`)** | `-8,27%` (`0,853`) | `-0,94%` (`-0,10` / `7,91%` / `296` / `0,983` / `-0,027R`) | `-1,41%` |
| **2021** | Choppy (`-4,47%`) | `-7,36%` (`0,803`) | `-12,51%` (`0,800`) | `-9,87%` (`-1,50` / `11,69%` / `309` / `0,801` / `-0,128R`) | `-9,48%` |
| **2022** | Kenaikan Bunga (`-0,27%`) | `+2,04%` (`1,047`) | `-0,83%` (`0,976`) | **`+0,68%`** (`+0,12` / `7,30%` / `327` / `1,007` / `+0,007R`) | `+0,31%` |
| **2023** | Bull/Konsolidasi (`+12,78%`) | `-2,00%` (`0,972`) | **`+6,99%` (`1,129`)** | **`+2,51%`** (`+0,36` / `5,97%` / `326` / `1,059` / `+0,046R`) | `+0,55%` |

## 3. Asimetri Arah (`Long` vs `Short`, Pooled A + B)

| Mode | Arah | Trades | Win Rate | Profit Factor | Expectancy (R) | Net PnL (Sum A+B) | Worst R |
| :---: | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **FF OFF** | **LONG** | `1.023` | `31,57%` | `0,895` | `-0,061R` | `-$2.796,62` | `-1,621R` |
| **FF OFF** | **SHORT** | `788` | `32,11%` | `0,912` | `-0,054R` | `-$1.784,66` | `-1,578R` |
| **FF ON** | **LONG** | `1.001` | `32,27%` | `0,869` | `-0,076R` | `-$3.384,16` | `-1,045R` |
| **FF ON** | **SHORT** | `774` | `33,85%` | `0,929` | `-0,045R` | `-$1.394,41` | `-1,042R` |

- **Tidak ada asimetri *long-only* ajaib**: baik *Long* maupun *Short* sama-sama merugi tipis `-0,05R s.d. -0,08R` per trade di timeframe `H1`.

## 4. Verifikasi Engine Biaya Baru (Uji Stres Slippage — `FF ON`)

| `slippage_points` (per sisi) | Baseline A | Baseline B | Combined 50/50 | `ShpD √252` | Max DD | PF | Exp (R) | Total Slippage (`A+B`) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `0 pts` | `-19,27%` | `-16,89%` | **`-17,61%`** | `-0,450` | `23,70%` | `0,922` | `-0,046R` | `$0,00` |
| `50 pts` | `-22,58%` | `-25,21%` | **`-23,46%`** | `-0,631` | `28,67%` | `0,894` | `-0,062R` | **`$1.165,50`** |
| `100 pts` | `-25,44%` | `-31,83%` | **`-28,29%`** | `-0,793` | `32,97%` | `0,871` | `-0,079R` | **`$2.252,50`** |
| `150 pts` | `-28,93%` | `-36,37%` | **`-32,36%`** | `-0,936` | `35,97%` | `0,850` | `-0,096R` | **`$3.260,55`** |

- Engine biaya v2.0 kini **100% responsif & monoton**: setiap kenaikan `+50 pts/sisi` memangkas return Combined sekitar `4,1%–5,9%` dan menambah drag slippage terealisasi `~$1.050–$1.165`.

## 5. Akar Masalah Struktural & Kesimpulan untuk Desain v2.0

1. **Dekomposisi Loss vs Biaya (`FF OFF`, `A + B`)**:
   - Net PnL gabungan: **`-$4.581,28`**.
   - Total biaya (spread `$2.929,68` + slippage `$1.135,50`): **`$4.065,18`** (**`88,7%` dari total rugi**!).
   - *Gross PnL* sebelum biaya hanyalah **`-$516,10`** (A saja `+$188,68`, B `-$704,78`) → **edge kotor strategi H1 `1,5/3,0 ATR` selama 6 tahun ≈ `0,00R`**, lalu habis tergerus biaya karena frekuensi terlalu tinggi (`~302 trade/tahun`) saat harga emas `$1.200–$2.000` (di mana `200 pts` spread memakan `4%–8%` ATR H1!).
2. **Evaluasi *Friday flat* di 312 akhir pekan**:
   - `Friday flat = ON` sukses menghilangkan **100% `SL_GAP` (`4 → 0`)** dan memangkas `worstR` dari `-1,621R → -1,045R`, **tetapi** juga membuang `7` `TP_GAP` pemenang (`11 → 4`) sehingga return turun tipis (`-22,87% → -23,46%`). Artinya, *Friday flat* adalah **asuransi ekor risiko murni** (bukan *free alpha*).
3. **Arah Desain v2.0 Berikutnya (Hanya di IS v2.0 `2018–2023`, Holdout `>= 2024` tetap terkunci)**:
   - **Naikkan timeframe (`H4` atau `D1`)**: meresample `data/xauusd_h1_multiyear.csv` secara kausal untuk menurunkan frekuensi trade `4×–10×` (memangkas drag biaya drastis!) sekaligus memperbesar `ATR` sehingga rasio `spread/ATR` mengecil.
   - **Uji keluarga strategi makro yang lebih bersih**: *Donchian / Time-Series Momentum (TSMOM)* dengan *trailing stop* / *volatility targeting* (bukan TP ketat `3 ATR` yang memotong tren besar emas seperti `2019–2020`!) dan bandingkan terhadap *regime filter* volatilitas/tren.
   - **AI Meta-Labeling**: baru diuji ulang apabila baseline v2.0 sudah memiliki **edge kotor & bersih positif lintas tahun** pada IS `2018–2023`.

## 6. Verifikasi Unit Test
- `.\.venv\Scripts\python.exe -m pytest -v` → **`18 passed in 6.27s`** (`0` warning; seluruh 14 test v1.0 lolos tanpa diubah + 4 test baru v2.0: sanitasi spread kausal, slippage/komisi memotong PnL langsung pada SL/TP, filter `max_spread_atr_ratio`, dan hard cutoff IS v2.0).
