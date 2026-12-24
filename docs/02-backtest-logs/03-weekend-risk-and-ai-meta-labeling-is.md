---
title: "Backtest Log #03 — Weekend Gap Ablation & Fase 2C AI Meta-Labeling (IS Only)"
date: 2026-12-24
tags:
  - xauusd
  - backtest
  - weekend-risk
  - meta-labeling
  - purged-wf
  - fase-2c
  - in-sample
symbol: XAUUSDm
timeframe: H1
segment: IN_SAMPLE_ONLY
mode: DEMO
status: review-pending
---

# Backtest Log #03 — Weekend Gap Ablation & AI Meta-Labeling (IS Only)

Laporan ini mencatat hasil eksperimen *pre-registered* [03-ai-meta-labeling-and-weekend-risk.md](../01-hypotheses/03-ai-meta-labeling-and-weekend-risk.md) yang dijalankan lewat [meta_labeling.py](../../src/meta_labeling.py) pada data **In-Sample (`<= 2026-06-30 23:00 UTC`, `7.105` bar H1)**.

- Grafik Weekend Gap Ablation: [friday_flat_ablation_is.png](../../results/friday_flat_ablation_is.png)
- Grafik AI Meta-Labeling (Purged WF CV): [meta_labeling_wf_is.png](../../results/meta_labeling_wf_is.png)
- Ringkasan JSON lengkap: [meta_labeling_and_weekend_is_summary.json](../../results/meta_labeling_and_weekend_is_summary.json)

> [!IMPORTANT]
> **Status Data OOS:** **TERKUNCI.** Periode `>= 2026-07-01 00:00 UTC` dan `data/xauusd_m15.csv` tidak dimuat, tidak dievaluasi, dan tidak dicetak.

## 1. Ringkasan Rekomendasi Jujur

| Komponen | Keputusan | Alasan Inti (Berdasarkan Kriteria *Pre-Registered*) |
| --- | :---: | --- |
| **`Friday flat-before-close`** | **`KEEP`** | Memangkas `SL_GAP` dari `8 → 2` (**-75%**), memotong ekor rugi terburuk dari `-2,894R → -1,061R` (**-63%**), menurunkan Max DD harian Combined dari `3,00% → 2,15%`, dan menaikkan `Sharpe Daily √252` Combined dari **`1,744 → 2,020` (`+0,276`)**. |
| **AI Meta-Labeling (`LogisticRegression`)** | **`DROP`** | `ROC-AUC = 0,5380` (tipis di atas acak & tidak stabil antar fold), namun **`Log-Loss` (`0,7282` vs `0,7032`) dan `Brier` (`0,2632` vs `0,2547`) lebih buruk dari Dummy**, serta **`Sharpe Daily √252` OOF turun tajam** (`2,247 → 1,684` biner / `1,984` soft). |
| **AI Meta-Labeling (`RandomForest` pembanding)** | **`DROP`** | `ROC-AUC = 0,4545` (di bawah acak), `Log-Loss`/`Brier` kalah dari Dummy, dan `Sharpe Daily √252` OOF jatuh ke `0,558` (biner) / `1,697` (soft). |

## 2. Hasil Ablation `Friday flat-before-close` (IS Only)

Aturan: blokir entry baru Jumat `>= 15:00 UTC` dan tutup paksa posisi terbuka pada open bar Jumat `20:00 UTC` (`friday_flat_enabled=True`).

| Portofolio | Mode | Total Return | CAGR | Sharpe Daily `√252` | Max DD Harian | Worst Trade (R) | `SL_GAP` / `TP_GAP` | `FRIDAY_FLAT` Exits |
| --- | :---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: |
| **Baseline A (Breakout)** | OFF | `+14,58%` | `+11,96%` | `1,547` | `4,27%` | `-2,894R` | `4` / `1` | `0` |
| **Baseline A (Breakout)** | **ON** | `+11,32%` | `+9,31%` | `1,439` | **`3,90%`** | **`-1,044R`** | **`1`** / `0` | `13` |
| **Baseline B (Pullback)** | OFF | `+13,80%` | `+11,33%` | `1,385` | `3,57%` | `-2,648R` | `4` / `0` | `0` |
| **Baseline B (Pullback)** | **ON** | **`+18,81%`** | **`+15,39%`** | **`1,890`** | **`3,23%`** | **`-1,061R`** | **`1`** / `0` | `16` |
| **Combined 50/50** | OFF | `+14,29%` | `+11,72%` | `1,744` | `3,00%` | `-2,894R` | `8` / `1` | `0` |
| **Combined 50/50** | **ON** | **`+15,09%`** | **`+12,38%`** | **`2,020`** | **`2,15%`** | **`-1,061R`** | **`2`** / `0` | `29` |

**Catatan Kritis:**
- Pada **Baseline A**, return turun tipis (`+14,58% → +11,32%`) terutama karena hilangnya `1` *lucky* `TP_GAP` akhir pekan (`+3,271R`), namun risiko ekor turun drastis (`-2,894R → -1,044R`).
- Pada **Baseline B**, kinerja melonjak tajam (`+13,80% → +18,81%`, Sharpe `1,385 → 1,890`).
- Secara struktural di level portofolio **Combined 50/50**, `Friday flat` menghapus **6 dari 8 kejadian `SL_GAP`**, memangkas Max DD hampir `30%`, dan mendorong `Sharpe Daily √252` menembus **`2,020`** (sisa `1` `SL_GAP` per strategi adalah gap *daily break* weekday, bukan weekend!). **Keputusan: `KEEP`.**

## 3. Hasil AI Meta-Labeling — Purged & Embargoed Walk-Forward CV (IS Only)

Pool gabungan A + B (default `friday_flat=False` untuk mengisolasi efek AI): **`301` trade** (`A=124`, `B=177`, base-rate `y=1` sebesar `42,19%`). Setelah `initial_train_trades=100`, tersisa **`201` trade OOF** (`2025-09-02` → `2026-06-30 UTC`, `pos_rate=45,27%`).

### 3.1 Rincian 5 Fold (*Expanding Window* + Purge Lintas Strategi + Embargo `48h`)

| Fold | Train Cand → Purged → Kept | Test Size (Periode Sinyal UTC) | Train / Test `pos_rate` | LR AUC | RF AUC | Log-Loss (Dummy / LR / RF) |
| :---: | :---: | --- | :---: | ---: | ---: | --- |
| 1 | `100 → 0 → 100` | `45` (`2025-09-02` → `2025-10-17`) | `0,360` / `0,578` | `0,512` | `0,464` | `0,7787` / **`0,7529`** / `0,8382` |
| 2 | `145 → 0 → 145` | `45` (`2025-10-20` → `2025-12-26`) | `0,428` / `0,444` | **`0,562`** | `0,496` | **`0,6875`** / `0,7165` / `0,7246` |
| 3 | `190 → 1 → 189` | `45` (`2025-12-26` → `2026-04-09`) | `0,434` / `0,378` | `0,498` | `0,538` | **`0,6694`** / `0,6895` / `0,6878` |
| 4 | `235 → 2 → 233` | `45` (`2026-04-09` → `2026-05-27`) | `0,421` / `0,333` | `0,449` | `0,420` | **`0,6525`** / `0,6767` / `0,6714` |
| 5 | `280 → 0 → 280` | `21` (`2026-06-01` → `2026-06-30`) | `0,407` / `0,619` | `0,500` | `0,529` | **`0,7554`** / `0,8941` / `0,7595` |

### 3.2 Metrik Klasifikasi OOF Keseluruhan (`N = 201`)

| Model | `ROC-AUC` | `Log-Loss` | `Brier Score` | Rentang Probabilitas (Min / Mean / Max) |
| --- | ---: | ---: | ---: | --- |
| **Dummy base-rate** | `0,4194`\* | **`0,7032`** | **`0,2547`** | `0,360` / `0,410` / `0,434` |
| **LogisticRegression (`C=0.5`)** | `0,5380` | `0,7282` | `0,2632` | `0,095` / `0,413` / `0,883` |
| **RandomForest (`depth=3, leaf=15`)** | `0,4545` | `0,7335` | `0,2682` | `0,198` / `0,392` / `0,645` |

*\*Catatan: `ROC-AUC` Dummy `< 0,50` muncul karena pergeseran *base-rate* antar rezim (Fold 1 latih punya `pos_rate=0,36` padahal uji `0,58`, lalu Fold 4 latih `0,42` padahal uji `0,33`).*

### 3.3 Performa Portofolio OOF (Window Tanggal Identik: `2025-09-02` → `2026-06-30 UTC`)

| Aturan | Total Return | Sharpe Daily `√252` | Max DD | Kept Trades (`%`) | Avg Weight | PF (Weighted) | Exp R (Weighted) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **No-Filter Combined 50/50** | **`+13,33%`** | **`2,247`** | `3,17%` | `201/201` (`100%`) | `1,000` | `1,538` | `+0,340R` |
| **LogReg Binary (`p >= 0,40`)** | `+7,24%` | `1,684` | `2,67%` | `100/201` (`49,8%`) | `0,498` | **`1,598`** | **`+0,409R`** |
| **LogReg Soft (`[0,25, 1,00]`)** | `+8,16%` | `1,984` | `2,29%` | `201/201` (`100%`) | `0,574` | `1,587` | `+0,377R` |
| **RF Binary (`p >= 0,40`)** | `+2,00%` | `0,558` | `3,13%` | `85/201` (`42,3%`) | `0,423` | `1,174` | `+0,176R` |
| **RF Soft (`[0,25, 1,00]`)** | `+5,74%` | `1,697` | `2,27%` | `201/201` (`100%`) | `0,539` | `1,418` | `+0,292R` |

**Cross-check Replay Mark-to-Market (`run_backtest()` pada jendela OOF identik):**
- `Unfiltered 50/50`: **`+12,74%`**, **`Sharpe Daily √252 = 2,457`**, `Max DD = 2,45%`
- `LogReg Binary p >= 0,40`: `+7,15%`, `Sharpe Daily √252 = 2,006`, `Max DD = 1,91%`
- `RF Binary p >= 0,40`: `+2,97%`, `Sharpe Daily √252 = 1,013`, `Max DD = 1,94%`

**Mengapa AI Meta-Labeling gagal & harus di-`DROP`?**
1. **Ukuran sampel terlalu kecil & rezim tidak stasioner**: Dengan hanya `100–280` trade latih untuk `9` fitur dan pergeseran *win rate* tajam antar kuartal (`33%–62%`), kedua model menghasilkan estimasi probabilitas yang *overconfident* (`Log-Loss` & `Brier` lebih buruk dari konstanta rata-rata *Dummy*).
2. **Peningkatan `PF`/`ExpR` marginal kalah jauh oleh hilangnya eksposur**: Meski `LogReg` menaikkan `Win Rate` sedikit (`45,3% → 48,0%`) dan `ExpR` (`+0,340R → +0,409R`), membuang separuh trade di sistem yang sudah berekspektasi `+0,34R` justru memangkas return hampir setengah dan menjatuhkan `Sharpe Daily √252` dari **`2,247 → 1,684`**. Pada mode *soft sizing*, penurunan DD (`3,17% → 2,29%`) sebagian besar hanya efek *de-leveraging* (`avgW=0,574×`).
3. **Prinsip kesederhanaan (Occam's Razor)**: Sebelum membuka data OOS, jauh lebih aman membekukan **Combined 50/50 (Breakout + Pullback) + `Friday flat-before-close`** tanpa lapisan AI yang saat ini belum menunjukkan nilai tambah terkalibrasi. *(Meta-labeling baru layak dicoba ulang di masa depan ketika data histori jauh lebih panjang / ≥ `1.000+` trade atau pada horizon fitur lintas-aset seperti DXY/US10Y).*

## 4. Verifikasi Unit Test & Catatan Deprecation

- `.\.venv\Scripts\python.exe -m pytest -v` → **`14 passed, 3 warnings in 11.84s`**:
  - Seluruh `11` test lama di `tests/test_backtest.py` tetap lolos tanpa regresi.
  - `3` test baru di `tests/test_meta_labeling.py` lolos: fitur meta bebas *look-ahead bias*, *purge* lintas strategi A & B + embargo `48h`, serta *Friday flat* menutup posisi sebelum gap Minggu malam & memblokir entry Jumat `>= 15:00 UTC`.
- Catatan minor kompatibilitas: `pandas 3.1` menampilkan warning `Timestamp.dayofweek` (gunakan `day_of_week` saat refactor nanti) dan `scikit-learn 1.10` menampilkan warning `C` deprecated menuju `alpha=1/C` di sklearn `1.14`. Keduanya tidak memengaruhi hasil numerik saat ini.
