---
title: "Hasil Fase 3C — Granularitas D1, Asimetri L/S & Regime/AI Soft-Sizing v2.0 (IS 2018–2023)"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - backtest-log
  - position-sizing
  - regime-filter
  - meta-labeling
  - fase-3c
symbol: XAUUSDm
timeframes:
  - H4
  - D1
segment: V2_IN_SAMPLE_ONLY
mode: DEMO
status: reviewed-pending-commit
---

# Laporan Fase 3C — Granularitas `D1`, Asimetri `L/S`, & Regime / AI Soft-Sizing v2.0 (IS `2018–2023`)

Seluruh eksperimen dijalankan mengikuti hipotesis pre-registered [07-v2-sizing-and-regime-filter.md](../01-hypotheses/07-v2-sizing-and-regime-filter.md) tanpa *grid search* maupun perubahan pada mesin inti (`src/backtest.py`, `src/risk_manager.py`, `src/strategy_trend_v2.py`, `src/data_utils.py`).

- **Periode IS terkunci**: `2018-01-02` → `2023-12-29 21:00 UTC` (`35.322` bar `H1`, `9.571` bar `H4`, `1.549` bar `D1` NY-aligned `+2h`).
- **Holdout v2.0 (`>= 2024-01-01 UTC`)**: **TETAP TERKUNCI & TIDAK PERNAH DIMUAT.**
- **Asumsi biaya v2.0**: `spread` aktual pembuka bucket (ter-sanitasi) + `slippage_points = 50 pts/sisi` (`100 pts` = `$0,10/oz` pada entry + SL/TRAIL/market exit), `extra_cost_points = 0`, `commission_per_lot = 0,0`, `max_spread_atr_ratio = 0,15`, `H4 Friday flat = OFF`.
- **Unit test**: `pytest -v` → **`25 passed in 16,38s`** (`0` warning, termasuk `sklearn 1.10+` bersih).
- **Grafik & JSON**: [v2_phase3c_is.png](../../results/v2_phase3c_is.png) | [v2_phase3c_is.json](../../results/v2_phase3c_is.json).

---

## Ringkasan Keputusan (`KEEP` / `DROP` — Prinsip *Occam's Razor*)

| Komponen / Ablasi | Keputusan | Ringkasan Bukti Objektif |
| --- | :---: | --- |
| **Asimetri `L/S` (`1,0× Long / 0,5× Short`)** | **`KEEP`** *(dengan catatan rezim)* | Lolos seluruh kriteria global 6y IS (`$50k @ 0,5%` replay): `ShpD 0,493 → 0,556`, `Calmar 0,308 → 0,323`, `Max DD 4,64% → 4,58%`, `PF 1,254 → 1,338`, `Ret +8,85% → +9,21%`. *Catatan jujur*: unggul return hanya pada 2 tahun bull besar (`2020`, `2023`), tetapi menurunkan DD tahunan di **5/6 tahun**. *Short* tetap aktif `0,5×`. |
| **Rule-Based Regime Filter (`ADX<20` atau `ER<0,25 → 0,5×`)** | **`DROP`** | Menandai **`65,5%`** trade OOF (`63,9%` full 6y) sebagai *choppy* dan memotong awal breakout: OOF `Ret +0,22% → -0,94%`, `ShpD 0,039 → -0,184`, `Calmar 0,018 → -0,087`, `PF 1,009 → 0,919`. Full 6y turun `+8,85% → +3,54%`. |
| **AI Soft-Sizing v2.0 (`LogReg alpha=2,0`, Purged WF `120h`)** | **`DROP`** | Gagal semua gerbang kalibrasi & ekuitas OOF: `ROC-AUC = 0,4313` (< Dummy `0,4882`), **`Log-Loss 0,6909` vs Dummy `0,6458`**, **`Brier 0,2447` vs Dummy `0,2267`**. OOF `Ret +0,22% → -0,59%`, `ShpD 0,039 → -0,112`, `Calmar 0,018 → -0,059`, `PF 1,009 → 0,948`. |

---

## Eksperimen 1 — Membuka Bottleneck `min_lot=36` pada `V2-B (D1)`

| Profil (`Equity @ Risk`) | `V2-A (H4)` | `V2-B (D1)` | `Combined 50/50` (MTM Harian) |
| --- | --- | --- | --- |
| **`$10k @ 0,5%`** (`$50`/tr) | `T=237`, `skip=0`, **`+15,71%`**, `Shp 0,605`, `DD 7,96%`, `PF 1,298` | `T=41`, **`skip=36`**, `+3,85%`, `Shp 0,366`, `DD 2,38%`, `PF 1,549` | **`+9,74%`**, `CAGR +1,56%`, `Shp 0,623`, `DD 4,53%`, `Cal 0,344`, `PF 1,327`, `corr +0,364` |
| **`$10k @ 1,0%`** (`$100`/tr) | `T=237`, `skip=0`, **`+32,82%`**, `Shp 0,577`, `DD 15,55%`, `PF 1,265` | `T=54`, **`skip=0`**, `+4,11%`, `Shp 0,199`, `DD 6,79%`, `PF 1,218` | **`+18,16%`**, `CAGR +2,83%`, `Shp 0,537`, `DD 9,78%`, `Cal 0,289`, `PF 1,259`, `corr +0,398` |
| **`$50k @ 0,5%`** (`$250`/tr, setara `$500` Cent) | `T=237`, `skip=0`, **`+16,33%`**, `Shp 0,569`, `DD 8,53%`, `PF 1,274` | `T=54`, **`skip=0`**, **`+1,64%`**, `Shp 0,141`, `DD 4,31%`, `PF 1,147` | **`+8,88%`**, `CAGR +1,43%`, `Shp 0,506`, `DD 5,65%`, `Cal 0,253`, `PF 1,254`, `corr +0,400` |

*Buy & Hold pembanding (6 tahun IS)*: **`+56,64%`**, `CAGR +7,78%`, `ShpD 0,597`, `DD 21,34%`, `Calmar 0,365`.

> [!WARNING]
> **Temuan Kritis Eksperimen 1:** Performa `V2-B (D1)` pada Fase 3B (`PF 1,549`, `ShpD 0,366`) **terdongkrak secara tidak sengaja** oleh `skipped_min_lot = 36`! Saat seluruh `54` sinyal `D1` dieksekusi tanpa hambatan lot minimum (`$50k @ 0,5%`), edge `D1` murni turun menjadi **`+1,64%` (`ShpD 0,141`, `PF 1,147`, `Exp +0,061R`)**. **`V2-A (H4 Chandelier)` (`+16,33%`, `ShpD 0,569`, `PF 1,274`, `237` trade)** adalah kontributor utama portofolio, sementara `V2-B (D1)` berfungsi sebagai *diversifier* berkorelasi rendah (`+0,400`) yang menekan *drawdown* (`8,53% → 5,65%`).

- Pada `$50k @ 0,5%`, `daily_breaker_trips = 0` untuk kedua sleeve; total biaya gabungan 6 tahun hanya `$1.593,12` atas *gross PnL* `$10.581,27` (**`15,1%` dari gross PnL**, jauh sehat dibanding `H1` yang tergerus biaya!).
- Pada `$10k @ 1,0%`, `daily_breaker_trips = 1` pada masing-masing sleeve dan DD `H4` melonjak ke `15,55%` (Combined `9,78%`) tanpa menaikkan `Sharpe` atau `Calmar`. Risiko **`0,5%`** jauh lebih disiplin.

### Tabel Estimasi Modal Minimum Exness Standard Cent (`XAUUSDc`) & Standard USD (`XAUUSDm`)

Berdasarkan distribusi `2,0 × ATR_14` selama IS `2018–2023` (`volume_min = 0,01 lot`; `XAUUSDc = 1 oz/lot` mata uang `USC`, `XAUUSDm = 100 oz/lot` mata uang `USD`):

| TF (Bar valid) | Persentil | `2 × ATR_14` (`$/oz`) | `XAUUSDc` `0,5%` Risk | `XAUUSDc` `1,0%` Risk | `XAUUSDm` `0,5%` Risk |
| --- | :---: | :---: | :---: | :---: | :---: |
| **`H4`** (`9.558`) | `P50` | `$15,35` | `$30,69` (`3.069 USC`) | `$15,35` (`1.535 USC`) | `$3.069` |
| **`H4`** (`9.558`) | `P90` | `$23,56` | `$47,11` (`4.711 USC`) | `$23,56` (`2.356 USC`) | `$4.711` |
| **`H4`** (`9.558`) | `P95` | `$28,56` | **`$57,12` (`5.712 USC`)** | `$28,56` (`2.856 USC`) | `$5.712` |
| **`H4`** (`9.558`) | `Max` | `$71,05` | `$142,11` (`14.211 USC`) | `$71,05` (`7.105 USC`) | `$14.211` |
| **`D1`** (`1.536`) | `P50` | `$44,85` | `$89,70` (`8.970 USC`) | `$44,85` (`4.485 USC`) | `$8.970` |
| **`D1`** (`1.536`) | `P90` | `$62,08` | `$124,17` (`12.417 USC`) | `$62,08` (`6.208 USC`) | `$12.417` |
| **`D1`** (`1.536`) | `P95` | `$69,61` | **`$139,21` (`13.921 USC`)** | `$69,61` (`6.961 USC`) | `$13.921` |
| **`D1`** (`1.536`) | `Max` | `$109,34` | `$218,68` (`21.868 USC`) | `$109,34` (`10.934 USC`) | `$21.868` |

> [!TIP]
> Untuk menjalankan `V2-A (H4)` + `V2-B (D1)` pada risiko **`0,5%`** tanpa *skip* di akun Real `XAUUSDc` (`Standard Cent`), modal aman minimal adalah **`$250–$500 USD` (`25.000–50.000 USC`)**. Catatan penting: angka di atas mencerminkan harga emas `2018–2023` (`$1.160–$2.140/oz`); bila harga emas `2024–2026` lebih tinggi sehingga ATR dolar lebih besar, kebutuhan modal minimum riil juga ikut naik proporsional (wajib diverifikasi ulang saat `DEMO` forward test).

---

## Eksperimen 2 — Bobot Struktural `Long` vs `Short` (`$50k @ 0,5%`, Replay)

Validasi mesin replay terhadap kurva MTM `1,0×` asli: `MTM = +8,88%` vs `Replay 1,0× = +8,85%` (selisih hanya **`-0,03 pp`**).

| Varian (`291` trade pooled) | Avg Weight | Total Ret | CAGR | `ShpD √252` | Max DD | Calmar | PF | Exp (R w) | Cost (w) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Symmetric (`1,0× L / 1,0× S`)** | `1,000` | `+8,85%` | `+1,43%` | `0,493` | `4,64%` | `0,308` | `1,254` | `+0,123R` | `$1.593,12` |
| **Asymmetric (`1,0× L / 0,5× S`)** | `0,773` | **`+9,21%`** | **`+1,48%`** | **`0,556`** | **`4,58%`** | **`0,323`** | **`1,338`** | **`+0,127R`** | **`$1.262,51`** |

### Breakdown Tahunan (`2018–2023`)

| Tahun | Sym Return | Asym Return | Sym `ShpD` | Asym `ShpD` | Sym DD | Asym DD | `Buy & Hold` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2018** | `-0,42%` | `-1,01%` | `-0,210` | `-0,799` | `1,96%` | **`1,44%`** | `-2,61%` |
| **2019** | `+2,12%` | `+1,80%` | `+0,785` | `+0,716` | `1,50%` | `1,72%` | `+18,55%` |
| **2020** | `+5,98%` | **`+6,97%`** | `+1,209` | **`+1,427`** | `2,08%` | **`1,59%`** | `+23,90%` |
| **2021** | `-2,18%` | **`-2,17%`** | `-1,117` | `-1,592` | `2,61%` | **`2,39%`** | `-5,93%` |
| **2022** | `-0,67%` | `-0,80%` | `-0,333` | `-0,467` | `1,57%` | **`1,46%`** | `+1,24%` |
| **2023** | `+4,12%` | **`+4,57%`** | `+1,338` | **`+1,595`** | `1,71%` | **`0,95%`** | `+12,14%` |

**Interpretasi jujur**: `Asymmetric (1,0× L / 0,5× S)` memenuhi seluruh kriteria `KEEP` pre-registered dan memangkas *drawdown* tahunan pada **5/6 tahun** sekaligus menghemat biaya transaksi `-$330,61` (`-20,8%`). Namun keunggulan *return* terpusat pada 2 tahun rally besar (`2020`, `2023`), sedangkan `2018` (`-0,59 pp`), `2019` (`-0,32 pp`), dan `2022` (`-0,13 pp`) sedikit di bawah *Symmetric*. Keputusan tetap mempertahankan *Short* di bobot `0,5×` (tidak dihapus total) adalah kompromi yang terukur terhadap risiko bear market emas di masa depan.

---

## Eksperimen 3 — Rule-Based Regime Filter vs AI Soft-Sizing v2.0 (Purged Expanding WF CV)

- **Pool trade**: `291` trade (`H4 = 237`, `D1 = 54`), `286` trade dengan 8 fitur *finite* (`5` trade awal `D1` 2018 di-imputasi median murni *per fold latih* via `SimpleImputer`, `0` imputasi di seluruh test fold OOF). Win rate pool: `35,05%`.
- **Jendela OOF identik**: **`2020-09-03` → `2023-12-28 UTC`** (`857` sesi harian, `171` trade OOF: `140` `H4`, `31` `D1`, WR OOF `34,50%`).

### Per-Fold Log (`initial_train=120`, `test_block=50`, `embargo=120h`)

| Fold | Cand Train | Purged (`H4`/`D1`) | Used (`imp`) | Test (`imp`) | Periode Sinyal Test | `ROC-AUC` | `Log-Loss` (LR / Dummy) | `Brier` (LR / Dummy) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| 1 | `120` | `1` (`1`/`0`) | `119` (`5`) | `50` (`0`) | `2020-09` → `2021-08` | `0,4115` | `0,7380` / `0,6534` | `0,2633` / `0,2304` |
| 2 | `170` | `1` (`1`/`0`) | `169` (`5`) | `50` (`0`) | `2021-09` → `2022-07` | `0,4841` | `0,6184` / `0,6077` | `0,2132` / `0,2082` |
| 3 | `220` | `1` (`0`/`1`) | `219` (`5`) | `50` (`0`) | `2022-07` → `2023-08` | `0,3889` | `0,7092` / `0,6545` | `0,2531` / `0,2309` |
| 4 | `270` | `1` (`1`/`0`) | `269` (`5`) | `21` (`0`) | `2023-08` → `2023-12` | `0,4907` | `0,7075` / `0,6976` | `0,2553` / `0,2518` |
| **OOF** | — | — | — | **`171`** (`0`) | `2020-09` → `2023-12` | **`0,4313`** *(Dummy `0,4882`)* | **`0,6909` / `0,6458`** | **`0,2447` / `0,2267`** |

*Koefisien fold terakhir (`intercept = -0,6485`)*: `dist_ema200_atr +0,2115`, `spread_atr_ratio +0,1616`, `is_d1 +0,1609`, `vol_ratio +0,1424`, `direction_is_long -0,0868`, `kaufman_er_20 -0,0500`, `adx_14 +0,0352`, `bar_range_atr +0,0257`. Rentang prediksi `p_OOF`: `0,1371` – `0,6962` (median `0,3046`).

### Perbandingan Ekuitas OOF (`2020-09-03` → `2023-12-28 UTC`)

| Varian (`171` trade OOF) | Avg W | OOF Ret | CAGR | `ShpD √252` | Max DD | Calmar | PF | Exp (R w) | Verdict |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Unfiltered Combined 50/50** | `1,000` | **`+0,22%`** | **`+0,07%`** | **`0,039`** | `3,82%` | **`0,018`** | **`1,009`** | **`+0,005R`** | Benchmark |
| **Rule-Based (`ADX<20` / `ER<0,25`)** | `0,673` | `-0,94%` | `-0,29%` | `-0,184` | `3,32%` | `-0,087` | `0,919` | `-0,023R` | **`DROP`** |
| **AI Soft-Sizing v2.0 (`LogReg`)** | `0,642` | `-0,59%` | `-0,18%` | `-0,112` | **`3,03%`** | `-0,059` | `0,948` | `-0,016R` | **`DROP`** |

*Catatan diagnostik Rule-Based full 6 tahun (deskriptif saja)*: `63,92%` trade ditandai *choppy*, return anjlok dari `+8,85%` menjadi **`+3,54%`** (`ShpD 0,296`, `DD 4,03%`, `Calmar 0,144`, `PF 1,145`).

**Mengapa kedua filter gagal?**
1. **Paradoks Breakout (`Rule-Based`)**: Breakout tren besar justru sering lahir setelah fase konsolidasi (`ADX` & `ER` masih rendah). Mengecilkan ukuran posisi saat `ADX < 20` atau `ER < 0,25` memotong **`64–66%`** trade termasuk awal rally besar.
2. **Ketidakcocokan Target Biner AI (`y = R > 0`)**: Seperti terlihat di Panel `D2` grafik, *loss* dan *win* bertumpuk parah dan probabilitas tinggi justru didominasi *loss*. Dalam *trend-following* ber-WR `~35%`, sumber profit ada pada **besaran ekor kanan** (`maxR = +12,22R`), bukan menebak biner menang/kalah dari `119–269` sampel trade.
3. **Realitas Jendela OOF `2020-09` → `2023-12`**: Bahkan *Unfiltered 50/50* hanya `+0,22%` selama 3,3 tahun pasca-puncak Agustus `2020` hingga akhir `2023` (didominasi choppy `2021–2022`). Ini adalah *reality check* sangat penting sebelum melangkah ke pembekuan v2.0.

---

## Rekomendasi Kandidat Beku v2.0 (Sebelum Membuka Holdout `>= 2024-01-01 UTC`)

Berdasarkan prinsip *Occam's Razor* dan bukti murni IS `2018–2023`:
1. **Buang AI Meta-Labeling / Soft-Sizing & Rule-Based `ADX/ER` dari v2.0** (keduanya terbukti merusak ekspektasi OOF).
2. **Arsitektur kandidat beku v2.0 yang paling bersih & jujur**:
   - **Opsi Utama (sesuai kriteria pre-reg Fase 3C)**: **Combined 50/50 (`V2-A H4 Chandelier` + `V2-B D1 Turtle S1`)**, **`H4 Friday flat = OFF`**, risiko dasar **`0,5%`/trade**, bobot **`Asymmetric 1,0× Long / 0,5× Short`** (`ShpD +0,556`, `DD 4,58%`, `PF 1,338` di `$50k`).
   - **Pembanding wajib saat One-Shot Holdout** (transparan, tanpa *cherry-picking*): laporkan berdampingan **`V2-A (H4)` solo**, **`V2-B (D1)` solo**, dan **`Symmetric 1,0× L / 1,0× S`** — khususnya karena `V2-A (H4)` jauh lebih kuat dari `V2-B (D1)` setelah bottleneck `min_lot` dibuka (`+16,33%` vs `+1,64%`) dan keunggulan `Asymmetric` terpusat pada 2 tahun bull (`2020`, `2023`).
3. **Target riset AI lanjutan (bila ingin dieksplorasi pada siklus v3.0 nanti)**: alih-alih klasifikasi biner `win/loss` per trade (`n=291`), AI lebih menjanjikan jika memodelkan **target *regime volatility/trend-magnitude* pada skala bar harian/H4** atau **multi-asset cross-market** (`DXY`, yield riil US10Y, perak `XAGUSD`) di mana ukuran sampel jauh lebih besar dan ekor kanan dapat dimodelkan langsung.
