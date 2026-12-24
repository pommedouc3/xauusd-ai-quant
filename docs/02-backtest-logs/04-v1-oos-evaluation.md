---
title: "Backtest Log #04 — Evaluasi One-Shot Out-of-Sample Frozen v1.0"
date: 2026-12-24
tags:
  - xauusd
  - backtest
  - oos-evaluation
  - v1-0
  - fail-honest
symbol: XAUUSDm
timeframe: H1
segment: ONE_SHOT_OUT_OF_SAMPLE
pre_oos_commit: 694b9da
mode: DEMO
status: fail-do-not-deploy
---

# Backtest Log #04 — Evaluasi *One-Shot Out-of-Sample* (Frozen v1.0)

Evaluasi tunggal (*one-shot*) strategi beku **v1.0** (`Combined 50/50`: Breakout A + Pullback B, **`friday_flat_enabled=True`**, `extra_cost_points=100`, tanpa AI Meta-Labeling) mengacu pada dokumen freeze [04-v1-freeze-and-oos-criteria.md](../01-hypotheses/04-v1-freeze-and-oos-criteria.md) (commit pra-OOS **`694b9da`**). Dijalankan via `src/evaluate_oos.py --confirm-unlock-oos` tanpa menyentuh file inti (`strategy_baseline.py`, `strategy_pullback.py`, `risk_manager.py`, `backtest.py`).

- Grafik evaluasi: [v1_oos_evaluation.png](../../results/v1_oos_evaluation.png)
- Ringkasan JSON lengkap: [v1_oos_summary.json](../../results/v1_oos_summary.json)

> [!CAUTION]
> **Status Kelulusan menuju *Forward Test* Demo: `FAIL` (3 dari 5 kriteria gagal).**
> **JANGAN** men-deploy v1.0 apa adanya ke akun Demo/Real, dan **JANGAN** melakukan *re-tuning* parameter pada rentang `2026-07-01` → `2026-12-24 UTC` karena data OOS ini sekarang sudah *terpakai/terlihat*.

## 1. Jendela Evaluasi OOS

- **Batas OOS mentah**: `2026-07-01T00:00:00+00:00` (warm-up indikator kausal memakai histori sebelumnya, tanpa *fitting*).
- **Embargo**: `48` bar H1 dilewati → mulai **posisi flat** dengan ekuitas `$10.000,00`.
- **Rentang uji efektif**: **`2026-07-03T02:00:00+00:00` → `2026-12-24T07:00:00+00:00`** (`2.847` bar H1 ≈ `5,8` bulan, `150` hari observasi / `149` return harian).

## 2. Papan Skor Kriteria Kelulusan (Pre-Registered)

| # | Kriteria | Ambang | Aktual (Combined 50/50 ON) | Status |
| :---: | --- | :---: | ---: | :---: |
| 1 | Total Return bersih (`+100 pts`) | `> 0,0%` | **`-1,46%`** | **`FAIL`** |
| 2 | Profit Factor gabungan (A + B) | `>= 1,15` | **`0,897`** | **`FAIL`** |
| 3 | `Sharpe Daily (√252)` | `>= 0,80` | **`-0,615`** | **`FAIL`** |
| 4 | Max Drawdown Harian | `<= 8,0%` | **`2,41%`** | **`PASS`** |
| 5 | Worst Single-Trade R | `>= -1,50R` | **`-1,000R`** | **`PASS`** |

## 3. Rincian Hasil One-Shot OOS (Friday Flat ON, `extra_cost_points = 100`)

| Metrik | Baseline A (Breakout) | Baseline B (Pullback) | **Combined 50/50 (ON)** | Pembanding: Buy & Hold |
| --- | ---: | ---: | ---: | ---: |
| Total Return | `-0,99%` | `-1,97%` | **`-1,46%`** (`$9.853,54`) | `-12,59%` (`-12,41%` D) |
| CAGR | `-2,06%` | `-4,09%` | `-3,05%` | `-24,58%` (`-24,28%` D) |
| Sharpe Hourly | `-0,420` | `-0,678` | `-0,703` | `-1,092` |
| **Sharpe Daily (`√252`)** | `-0,424` | `-0,596` | **`-0,615`** (`-0,686` obs) | `-0,869` |
| Max DD (Hourly / Daily) | `2,47%` / `2,38%` | `3,83%` / `3,41%` | `2,58%` / **`2,41%`** | `26,44%` / `24,35%` |
| Trades (Long / Short) | `52` (`14` / `38`) | `69` (`25` / `44`) | **`121` (`39` / `82`)** | — |
| Win Rate | `34,62%` | `33,33%` | `33,88%` | — |
| Profit Factor | `0,918` | `0,882` | **`0,897`** | — |
| Expectancy (R) | `+0,045R`\* | `-0,029R` | `+0,003R` | — |
| Worst / Best Trade (R) | `-1,000R` / — | `-1,000R` / — | **`-1,000R` / `+2,000R`** | — |
| Exit Reasons | `SL=32, TP=17, FF=3` | `SL=45, TP=21, FF=3` | `SL=77, TP=38, FF=6` | — |
| `SL_GAP` / `TP_GAP` | `0` / `0` | `0` / `0` | **`0` / `0`** | — |
| Total Biaya (avg spread) | `$24,60` (`234,7 pts`) | `$33,60` (`237,7 pts`) | `$58,20` | — |
| Skipped `min_lot` / Breaker | `0` / `0` | `0` / `0` | `0` / `0` | — |

*\*Catatan paradoks kecil pada Baseline A: `Expectancy = +0,045R` sementara `Return = -0,99%` / `PF = 0,918` terjadi karena ukuran lot dinamis berbeda antar rezim volatilitas (trade rugi terjadi saat ATR lebih rendah sehingga lot/`$ risk` lebih besar dibanding trade untung saat ATR tinggi).*

- **Korelasi OOS (A vs B)**: `daily_ret_corr_all_days = +0,4388` (konsisten dengan IS `+0,4063`), `any_active = +0,4385`, `both_active = +0,7356`, `hourly = +0,2773`, `shared_entry_days = 22` (`A=41`, `B=61`).

## 4. Diagnostik Transparan (Hanya Pelaporan — Tanpa Tuning)

### 4.1 Perbandingan `Friday flat = OFF` di OOS (`extra_cost_points = 100`)
| Mode (Combined 50/50) | Return | Sharpe Daily `√252` | Max DD Harian | Trades (`SL/TP/FF`) | PF | Exp (R) | Worst R | `SL_GAP` |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | :---: |
| **ON** (beku v1.0) | `-1,46%` | `-0,615` | `2,41%` | `121` (`77/38/6`) | `0,897` | `+0,003R` | `-1,000R` | `0` |
| OFF (cek transparan) | **`+0,50%`** | `+0,220` | `2,06%` | `124` (`80/44/0`) | `1,032` | `+0,065R` | `-1,000R` | `0` |

- Temuan penting & merendahkan hati: di OOS tidak terjadi `SL_GAP` akhir pekan sama sekali bahkan saat `OFF`, sementara penutupan Jumat memangkas `6` TP (`44 → 38`) dan hanya menghindari `3` SL (`80 → 77`). Namun **bahkan saat `OFF`, strategi tetap `FAIL`** terhadap ambang `PF >= 1,15` dan `Sharpe >= 0,80`.

### 4.2 Sensitivitas Biaya (Combined 50/50, `Friday flat = ON`)
| `extra_cost_points` | Baseline A | Baseline B | Combined Return | Sharpe Daily `√252` | Max DD | PF Gabungan | Total Biaya |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `+0 pts` | `-0,98%` | `-1,97%` | `-1,46%` | `-0,613` | `2,41%` | `0,897` | `$40,80` |
| `+100 pts` | `-0,99%` | `-1,97%` | `-1,46%` | `-0,615` | `2,41%` | `0,897` | `$58,20` |
| `+200 pts` | `-0,99%` | `-1,98%` | `-1,47%` | `-0,618` | `2,41%` | `0,897` | `$75,60` |
| `+300 pts` | `-1,00%` | `-1,98%` | `-1,47%` | `-0,620` | `2,41%` | `0,896` | `$93,00` |

- **Kegagalan BUKAN disebabkan biaya transaksi/slippage**: bahkan pada `extra = +0 pts`, hasil tetap `-1,46%` (`PF 0,897`). Penyebab utamanya adalah **stagnasi *edge* sinyal mentah** pada rezim pasar `Jul–Des 2026`.

## 5. Pembelajaran Ilmiah & Rekomendasi Langkah Berikutnya

1. **Apa yang berhasil dan terbukti solid di OOS**:
   - **Disiplin risk engine** bekerja sempurna: saat `XAUUSDm` anjlok **`-12,59%`** dengan Max DD **`26,44%`**, v1.0 menahan kerugian di **`-1,46%`** dengan Max DD **`2,41%`**, `worstR = -1,000R`, dan `0` *breaker trip*.
   - **Efek diversifikasi A vs B** bertahan di luar sampel (korelasi harian `+0,4388` OOS vs `+0,4063` IS).
2. **Apa yang gagal & mengapa**:
   - **Ketergantungan rezim + jendela IS pendek (`14,5` bulan)**: Periode IS (`2025-04` → `2026-06`) didominasi ekspansi tren besar (`3.129 → 5.563`), sementara OOS (`2026-07` → `2026-12`) didominasi penurunan ber-whipsaw (`4.684 → 3.446`, `82` Short vs `39` Long). Kedua aturan entri H1 (`EMA 50/200` + `Donchian/Pullback`) kembali mendekati titik impas (`WR ~33–35%` untuk `R:R 1:2`).
   - **Pelajaran *Friday flat***: aturan yang tampak sangat kuat pada sampel ~60 akhir pekan di IS berbalik memotong profit di 25 akhir pekan OOS — aturan proteksi ekor harus diuji lintas **banyak tahun & ratusan akhir pekan**, bukan diputuskan dari 3 kejadian gap di 14 bulan.
3. **Langkah berikutnya yang disiplin (tanpa *curve-fitting* pada OOS ini)**:
   - Tandai `2026-07-01` → `2026-12-24` sebagai data *sudah dilihat*.
   - **Tarik histori `XAUUSDm` H1 jauh lebih panjang** (mis. `5–10` tahun, bila tersedia di broker Exness MT5) agar riset v2.0 mencakup berbagai rezim (sideways 2018, COVID 2020, kenaikan suku bunga 2022, reli 2024–2025, koreksi 2026).
   - Pada dataset multi-tahun tersebut, lakukan *anchored/rolling Walk-Forward* yang sesungguhnya (termasuk menguji ulang *Friday flat*, hipotesis alternatif *multi-timeframe* / *range-expansion* / volatilitas, serta *AI Meta-Labeling* dengan `1.000+` sampel trade).
   - *(Opsional terpisah)*: Infrastruktur MT5 Demo tetap boleh diuji sebagai *paper/shadow logger* (tanpa modal real!) hanya untuk validasi konektivitas & slippage, **bukan** karena v1.0 lulus performa.
