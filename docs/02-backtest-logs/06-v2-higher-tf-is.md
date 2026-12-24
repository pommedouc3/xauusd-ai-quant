---
title: "Backtest Log #06 — Fase 3B: V2-A (H4 Chandelier) & V2-B (D1 Turtle S1) di IS v2.0 (2018–2023)"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - backtest
  - h4
  - d1
  - trend-following
  - fase-3b
  - in-sample
symbol: XAUUSDm
timeframes:
  - H4
  - D1
segment: V2_IN_SAMPLE_ONLY
mode: DEMO
status: review-pending
---

# Backtest Log #06 — Fase 3B: `V2-A (H4)` & `V2-B (D1)` (IS v2.0 `2018–2023`)

Evaluasi perdana dua arketipe *low-turnover trend-following* **tanpa *grid search* / tanpa optimasi** sesuai dokumen *pre-registered* [06-v2-higher-tf-trend-following.md](../01-hypotheses/06-v2-higher-tf-trend-following.md), menggunakan data **IS v2.0 (`2018-01-02` → `2023-12-29 UTC`, `35.322` bar H1 → `9.571` bar H4 / `1.549` bar D1 NY-aligned `+2h`)**, `slippage = 50 pts/sisi`, `extra_cost_points = 0`, `max_spread_atr_ratio = 0,15`.

- Grafik multi-panel: [v2_higher_tf_is.png](../../results/v2_higher_tf_is.png)
- Ringkasan JSON lengkap: [v2_higher_tf_is.json](../../results/v2_higher_tf_is.json)

> [!CAUTION]
> **Status Holdout v2.0:** **TERKUNCI.** Data **`>= 2024-01-01 00:00 UTC`** tidak dimuat dan tidak dievaluasi.
> **Temuan Terbesar:** Pivot dari `H1` ke `H4` & `D1` **langsung membalik strategi dari `-22,87%` menjadi `+15,71%` (`H4`) / `+3,85%` (`D1`) / `+9,74%` (`Combined 50/50`)** dengan **total biaya turun `14,5×`** (`$4.065 → $281`) dan **Sharpe Daily `0,623` (mengungguli Buy & Hold `0,597`) pada Max DD `4,53%` (`4,7×` lebih rendah dari B&H `21,34%`)!**

## 1. Ringkasan 6 Tahun IS v2.0 (`2018–2023`)

| Strategi | Gross PnL | Total Cost | Net PnL | Return | CAGR | `ShpD √252` | Max DD | Trades (`L/S`) | WR | PF | Exp (R) | `med / p90 / max / worst R` | Hold (hr) | `SLg` | `spr/ATR` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: | ---: | :---: | ---: | :---: | ---: |
| *Arsip H1 Comb OFF* | `-$516` | `$4.065,18` | `-$4.581` | `-22,87%` | `-4,24%` | `-0,583` | `28,05%` | `1.811` | `31,8%` | `0,902` | `-0,058R` | `— / — / — / -1,621R` | — | `4` | — |
| **V2-A (`H4`, FF OFF)** | **`+$1.834,86`** | `$263,58` | **`+$1.571,28`** | **`+15,71%`** | `+2,47%` | **`+0,605`** | `7,96%` | `237` (`132/105`) | `34,6%` | **`1,298`** | **`+0,138R`** | `-0,47 / +1,82 / +12,22 / -1,02R` | `3,5` | `3` | `0,0335` |
| **V2-B (`D1` Turtle S1)** | **`+$401,92`** | `$16,95` | **`+$384,97`** | **`+3,85%`** | `+0,63%` | **`+0,366`** | **`2,38%`** | `41` (`23/18`)\* | `36,6%` | **`1,549`** | **`+0,168R`** | `-0,38 / +2,03 / +5,01 / -1,01R` | `22,1` | **`0`** | `0,0126` |
| **Combined 50/50** | **`+$2.236,78`** | **`$280,52`** | **`+$1.956,25`** | **`+9,74%`** | `+1,56%` | **`+0,623`** | **`4,53%`** | `278` | `34,9%` | **`1,327`** | **`+0,142R`** | `-0,44 / +1,86 / +12,22 / -1,02R` | `6,2` | `3` | — |
| *Buy & Hold (`D1` NY)* | — | — | — | `+56,64%` | `+7,78%` | `+0,597` | `21,34%` | — | — | — | — | — | — | — | — |

- Identitas akuntansi eksak: `V2-A` `1.834,86 - 263,58 = 1.571,28` dan `V2-B` `401,92 - 16,95 = 384,97`.
- **Korelasi return harian V2-A vs V2-B**: **`+0,3637`** (diversifikasi nyata — Sharpe Combined `0,623` melampaui kedua sleeve sekaligus dengan Max DD `4,53%`).
- **Tanda khas *trend-following* sehat**: Win Rate rendah (`34–37%`), `median R` negatif ringan (`-0,38R s.d. -0,47R`), tetapi ekor kanan panjang (`p90 = +1,82R s.d. +2,03R`, **`max R = +12,219R`** pada `V2-A H4`!), dan kerugian terburuk tetap terkendali (`-1,015R`).
- **Filter `max_spread_atr_ratio = 0,15`**: `skipped_spread = 0` di kedua timeframe karena `mean spread/ATR` turun ke **`3,35%` (`H4`)** dan **`1,26%` (`D1`)**.

> [!WARNING]
> **\*Temuan Teknis Penting pada `V2-B (D1)` — `skipped_min_lot = 36`:**
> Pada modal `$10.000` akun Standard USD (`XAUUSDm`, `volume_min = 0,01` lot) dengan risiko `0,5%` (`$50`/trade), ketika `2,0 × ATR_14(D1)` melebihi `$50/oz` (seperti lonjakan volatilitas 2020!), lot minimum `0,01` melampaui batas risiko `0,5%` sehingga **`36` sinyal `D1` dilewati** (termasuk mayoritas tren 2020 sehingga hanya `3` trade terbuka di 2020!). **Pada akun Standard Cent (`XAUUSDc`, kontrak `1` oz = granularitas `100×` lebih halus) atau alokasi risiko `1,0%`, sinyal-sinyal tersebut tidak akan terlewat.** (`V2-A H4` memiliki `skipped_min_lot = 0`.)

### Pembanding Transparan `Friday flat` pada `V2-A (H4)`
| Mode `V2-A (H4)` | V2-A Return | V2-A `ShpD` | V2-A Max DD | Worst R | `SLg` / `FF` | Combined 50/50 Return / `ShpD` / DD |
| :---: | ---: | ---: | ---: | ---: | :---: | --- |
| **OFF** (utama) | **`+15,71%`** | **`+0,605`** | **`7,96%`** | `-1,015R` | `3 / 0` | **`+9,74%` / `+0,623` / `4,53%`** |
| **ON** (cek transparan) | `+3,42%` | `+0,177` | `10,66%` | `-1,015R` | `1 / 87` | `+3,72%` / `+0,287` / `5,97%` |

- **Kesimpulan tegas:** **`Friday flat = ON` menghancurkan *edge* `H4` *swing trend-following*** (`+15,71% → +3,42%`, DD justru memburuk `7,96% → 10,66%`) karena menutup `87` posisi tren multi-hari sebelum berlanjut. Untuk strategi `H4`/`D1`, **`Friday flat` wajib `OFF`.**

## 2. Breakdown per Tahun (`2018–2023`, `V2-A FF OFF`)

| Tahun | Rezim (`B&H`) | V2-A `H4` (T / PF) | V2-B `D1` (T / PF) | Combined 50/50 (Ret / `ShpD` / DD / PF / Exp) |
| :---: | :---: | ---: | ---: | --- |
| **2018** | Sideways (`-2,61%`) | `-0,01%` (`33` / `0,991`) | `+0,76%` (`7` / `0,926`) | **`+0,38%`** (`+0,19` / `2,29%` / `0,981` / `-0,024R`) |
| **2019** | Bull (`+18,55%`) | **`+5,57%`** (`38` / `1,333`) | **`+0,79%`** (`10` / `1,716`) | **`+3,17%`** (`+1,19` / `1,68%` / `1,406` / `+0,185R`) |
| **2020** | COVID Bull (`+23,90%`) | **`+8,85%`** (`38` / `2,563`) | **`+1,61%`** (`3` / `8,421`) | **`+5,20%`** (`+1,57` / `2,33%` / `2,758` / `+0,707R`) |
| **2021** | Choppy (`-5,93%`) | `-2,78%` (`43` / `0,682`) | `-0,19%` (`6` / `0,838`) | `-1,48%` (`-0,70` / `2,47%` / `0,699` / `-0,161R`) |
| **2022** | Kenaikan Bunga (`+1,24%`) | `-1,72%` (`46` / `0,793`) | `+0,46%` (`6` / `0,969`) | `-0,62%` (`-0,27` / `2,28%` / `0,808` / `-0,076R`) |
| **2023** | Bull (`+12,14%`) | **`+5,08%`** (`39` / `1,648`) | **`+0,34%`** (`9` / `1,614`) | **`+2,70%`** (`+1,03` / `1,99%` / `1,644` / `+0,301R`) |

- **4 dari 6 tahun positif**, dan **2 tahun *chop* sulit (`2021–2022`) hanya rugi sangat tipis (`-1,48%` dan `-0,62%`)** dengan drawdown tahunan di bawah `2,5%`!

## 3. Asimetri Arah (`Long` vs `Short`) — *Secular Upward Drift* Emas

| Strategi | Arah | Trades | WR | PF | Exp (R) | `max R` | Gross PnL | Net PnL | Avg Hold (hr) |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **V2-A (`H4`)** | **LONG** | `132` | `33,3%` | **`1,449`** | **`+0,219R`** | **`+12,219R`** | `+$1.536,05` | **`+$1.378,19`** | `3,42` |
| **V2-A (`H4`)** | SHORT | `105` | `36,2%` | `1,088` | `+0,036R` | `+5,651R` | `+$298,81` | `+$193,09` | `3,57` |
| **V2-B (`D1`)** | **LONG** | `23` | `47,8%` | **`2,615`** | **`+0,455R`** | `+5,010R` | `+$554,00` | **`+$544,45`** | `23,83` |
| **V2-B (`D1`)** | SHORT | `18` | `22,2%` | `0,562` | `-0,200R` | `+2,956R` | `-$152,08` | `-$159,48` | `20,00` |
| **Pooled A+B** | **LONG** | `155` | `35,5%` | **`1,564`** | **`+0,254R`** | **`+12,219R`** | `+$2.090,05` | **`+$1.922,64`** | `6,45` |
| **Pooled A+B** | SHORT | `123` | `34,2%` | `1,013` | `+0,001R` | `+5,651R` | `+$146,73` | `+$33,61` | `5,98` |

- **`98,3%` profit bersih (`$1.922,64 / $1.956,25`) berasal dari sisi `LONG`!** Namun sisi `SHORT` pada `V2-A (H4)` masih **sedikit positif** (`PF 1,088`, `+$193,09`, `max R +5,651R`) dan berfungsi sebagai bantalan saat koreksi besar. Hindari memotong sisi *Short* secara naif hanya karena reli `2018–2023` — pendekatan asimetris (mis. bobot risiko *Short* lebih kecil atau filter tren sekuler `D1`) lebih hati-hati untuk diuji di Fase 3C.

## 4. Uji Stres Slippage (Combined 50/50, `H4 FF = OFF`)

| `slippage_points` (per sisi) | V2-A `H4` | V2-B `D1` | Combined 50/50 | `ShpD √252` | Max DD | PF | Exp (R) | Total Cost (`A+B`) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `0 pts` | `+16,32%` | `+4,15%` | **`+10,19%`** | `+0,651` | `4,30%` | `1,346` | `+0,151R` | `$194,85` |
| `50 pts` | `+15,71%` | `+3,85%` | **`+9,74%`** | `+0,623` | `4,53%` | `1,327` | `+0,142R` | `$280,52` |
| `100 pts` | `+15,01%` | `+3,80%` | **`+9,38%`** | `+0,600` | `4,71%` | `1,312` | `+0,135R` | `$366,37` |
| `150 pts` | `+14,54%` | `+3,75%` | **`+9,13%`** | `+0,583` | `4,74%` | `1,302` | `+0,129R` | `$451,56` |

- **Sangat tahan biaya**: bahkan pada *stress test* brutal **`150 pts/sisi` (`$0,30/oz` round-trip!)**, Combined 50/50 masih mencetak **`+9,13%` (`PF 1,302`, `ShpD +0,583`, DD `4,74%`)** — turun hanya `1,06%` dibanding `0 pts` (bandingkan H1 yang anjlok `-14,75%` pada rentang slippage yang sama!).

## 5. Verifikasi Unit Test & Rekomendasi Fase 3C

- **`pytest -v`**: **`22 passed in 6.31s`** (`0` warning; seluruh 18 test lama + 4 test baru: `resample_ohlcv_causal` anti look-ahead & `spread=first`, *trailing stop* monoton/kausal, `tp_price=None` + `channel exit` + potongan slippage/komisi, dan metrik `gross/net/hold/R`).
- **Langkah selanjutnya yang direkomendasikan (sebelum membuka Holdout `>= 2024`!)**:
  1. Uji `V2-B (D1)` tanpa halangan `skipped_min_lot=36` (menggunakan profil `XAUUSDc` Standard Cent `10.000` USD-ekuivalen atau `1.000.000 USC`, atau perbandingan `risk=1,0%` pada USD karena Max DD 6 tahun saat ini masih sangat kecil di `4,53%`!).
  2. Uji hipotesis perbaikan terarah & sederhana di IS `2018–2023` (tanpa *grid search* berlebihan):
     - **Filter *regime* tren/volatilitas** (mis. `ADX`/ efisiensi harga atau `EMA` tren makro) untuk mengurangi *whipsaw* di tahun sideways seperti `2021–2022`.
     - **Asimetri bobot risiko *Long* vs *Short*** (mis. `1,0×` *Long* vs `0,5×` *Short* sebagai proteksi *drawdown*, bukan *Long-only* naif).
     - **Multi-horizon `D1`/`H4` tambahan** (mis. `Donchian 55` Turtle S2 atau *pullback H4*) bila ingin memperkaya sampel trade & menekan drawdown lebih jauh.
  3. Bekukan satu kandidat **v2.0 final** sebelum membuka **Holdout v2.0 (`2024–2026`, embargo `48` bar)** sekali pakai!
