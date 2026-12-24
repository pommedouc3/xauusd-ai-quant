---
title: "EDA Awal XAUUSDm (H1 & M15)"
date: 2026-12-24
tags:
  - xauusd
  - eda
  - fase-2a
  - exness-mt5
symbol: XAUUSDm
mode: DEMO
status: draft-review
---

# Fase 2A — Exploratory Data Analysis (EDA) `XAUUSDm`

Laporan ini merangkum temuan eksplorasi data historis `XAUUSDm` (Exness MT5 Demo, **closed bars** `start_pos=1`, timezone UTC) dari skrip [eda.py](../../src/eda.py). Data mentah tersimpan lokal di `data/xauusd_h1.csv` dan `data/xauusd_m15.csv` (di-ignore Git), sedangkan angka terstruktur tersimpan di [eda_summary.json](../../results/eda_summary.json).

> [!IMPORTANT]
> Catatan Anti-Leakage: Seluruh statistik deskriptif di bawah ini digunakan untuk memahami struktur pasar (jam aktif, rollover, spread, fat tails, dan *volatility clustering*). **Optimasi parameter dan pemilihan aturan strategi tetap wajib hanya dilakukan pada periode *In-Sample* (IS)** — periode *Out-of-Sample* (OOS) hanya dipakai sekali untuk evaluasi akhir.

## 1. Ringkasan Dataset

| Timeframe | Jumlah Bar | Rentang Tanggal (UTC) | Rentang Harga Close (USD/oz) | Range Median (H−L) | ATR-14 Median | Spread Median / P95 / Max (pts) |
| --- | ---: | --- | --- | ---: | ---: | --- |
| **H1** (utama) | 10.000 | `2025-04-16 20:00` → `2026-12-24 07:00` | `3.128,902` – `5.562,619` | `$14,176` | `$16,521` | `200,0` / `280,0` / `773` |
| **M15** (pendukung) | 10.000 | `2026-07-24 07:30` → `2026-12-24 08:30` | `3.435,970` – `4.693,536` | `$7,251` | `$8,077` | `240,0` / `260,0` / `340` |

> **Konversi biaya spread (`digits=3`, `point=0.001`, `contract_size=100`, `tick_value=0.1`)**:
> `200 pts` = `$0,200/oz` = `$20,00` per `1,00 lot` (`$0,20` per `0,01 lot`) ≈ `0,50 bps` pada harga `$4.000/oz`.
> `240 pts` = `$0,240/oz` = `$24,00` per `1,00 lot` (`$0,24` per `0,01 lot`) ≈ `0,60 bps` pada harga `$4.000/oz`.

## 2. Profil Volatilitas & Sesi per Jam UTC (H1 Utama)

Grafik utama: [eda_session_profile_h1.png](../../results/eda_session_profile_h1.png) | Pendukung M15: [eda_m15_profile.png](../../results/eda_m15_profile.png).

| Jam UTC | Bar (H1) | Range Mean ($) | Range Median ($) | Range Med (bps) | ATR-14 Mean ($) | Tick Vol Med | Spread Med (pts) | Spread P95 (pts) | Spread Max (pts) | Catatan Sesi |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 00 | 437 | 19,831 | 15,973 | 38,31 | 18,065 | 11.883 | 200,0 | 280,0 | 364 | Asia (awal) |
| 01 | 437 | 25,571 | 21,073 | 51,03 | 18,599 | 19.489 | 200,0 | 280,0 | 364 | **Asia (puncak sekunder)** |
| 02 | 437 | 19,047 | 15,999 | 38,91 | 18,631 | 12.886 | 200,0 | 280,0 | 364 | Asia |
| 03 | 437 | 14,421 | 12,731 | 30,92 | 18,332 | 9.748 | 200,0 | 280,0 | 364 | Asia |
| 04 | 437 | 11,694 | 10,164 | 24,76 | 17,859 | 7.526 | 200,0 | 280,0 | 364 | Asia (sepi) |
| 05 | 437 | 18,751 | 15,580 | 37,25 | 17,923 | 11.371 | 200,0 | 280,0 | 364 | Asia (sore) |
| 06 | 437 | 17,472 | 14,059 | 34,55 | 17,892 | 12.532 | 200,0 | 280,0 | 364 | Pre-London |
| 07 | 437 | 16,392 | 13,874 | 33,89 | 17,785 | 11.319 | 200,0 | 280,0 | 364 | London |
| 08 | 436 | 16,794 | 13,894 | 33,40 | 17,726 | 10.973 | 199,5 | 280,0 | 364 | London |
| 09 | 436 | 15,154 | 12,040 | 29,74 | 17,543 | 9.948 | 200,0 | 280,0 | 364 | London |
| 10 | 436 | 14,448 | 11,810 | 29,35 | 17,308 | 9.119 | 200,0 | 280,0 | 364 | London |
| 11 | 436 | 16,296 | 12,709 | 31,51 | 17,236 | 9.882 | 199,5 | 280,0 | 364 | Pre-NY |
| 12 | 436 | 22,186 | 17,296 | 42,89 | 17,590 | 14.091 | 195,5 | 280,0 | 364 | LDN–NY Overlap |
| 13 | 436 | **27,372** | **23,545** | **56,36** | 18,289 | 23.624 | 199,0 | 280,0 | 372 | **LDN–NY Overlap (puncak #1)** |
| 14 | 436 | **27,018** | **22,470** | **54,41** | 18,912 | **24.542** | 200,0 | 280,0 | 364 | **LDN–NY Overlap (puncak #2)** |
| 15 | 436 | 23,670 | 19,004 | 46,36 | **19,252** | 18.499 | 200,0 | 280,0 | 364 | LDN–NY Overlap |
| 16 | 436 | 18,930 | 14,864 | 35,86 | 19,229 | 12.931 | 199,0 | 280,0 | 364 | New York |
| 17 | 433 | 15,960 | 12,778 | 30,97 | 19,032 | 10.865 | 199,0 | 280,0 | 364 | New York |
| 18 | 432 | 16,281 | 12,178 | 29,62 | 18,857 | 9.198 | 199,5 | 280,0 | 364 | New York |
| 19 | 427 | 15,337 | 12,006 | 28,56 | 18,681 | 8.780 | 200,0 | 280,0 | **768** | Late NY (ekor spread ekstrem) |
| 20 | 422 | 13,116 | 9,187 | 22,08 | 18,329 | 6.129 | 200,0 | 280,0 | **773** | Pre-rollover (sepi + ekor spread) |
| 21 | **119** | 14,597 | 10,733 | 24,68 | 22,683 | 6.788 | 160,0\* | 240,0 | 360 | **Daily break (musim panas DST)** |
| 22 | **310** | 14,014 | 10,458 | 24,95 | 16,241 | 5.134 | 240,0\* | 280,0 | 364 | **Daily break (musim dingin)** |
| 23 | 437 | 16,498 | 11,889 | 29,08 | 17,927 | 6.428 | 200,0 | 280,0 | 364 | Pembukaan pasca-rollover |

**Temuan Sesi & Rollover:**
- **Puncak likuiditas & volatilitas utama**: **`12:00–15:00 UTC`** (London–New York Overlap), memuncak di `13:00 UTC` (range rata-rata `$27,37/oz`, `56,36 bps`) dan `14:00 UTC` (range `$27,02/oz`, tick volume median tertinggi `24.542`). Pola M15 mengonfirmasi hal yang sama (puncak range rata-rata `$13,59/oz` di `13:00 UTC` dan `$13,00/oz` di `14:00 UTC`).
- **Puncak sekunder sesi Asia**: **`01:00 UTC`** (range rata-rata H1 `$25,57/oz`, `51,03 bps`, tick volume `19.489`) — hampir menyamai puncak LDN–NY, konsisten dengan aktivitas pembukaan pasar emas Asia.
- **Jam tersepi**: `04:00 UTC` (range median `$10,16/oz`) dan `20:00 UTC` (range median `$9,19/oz`, `22,08 bps`).
- **Deteksi Rollover / Spread Ekstrem**:
  - Jam `21:00 UTC` hanya memiliki `119` bar dan jam `22:00 UTC` hanya `310` bar (dibanding normal `422–437` bar) — menunjukkan *daily trading break* Exness yang bergeser 1 jam mengikuti *US DST*.
  - \* **Hati-hati bias komposisi DST**: Spread median jam `21:00 UTC` (`160 pts` H1 / `210,5 pts` M15) tampak lebih rendah **bukan** karena lebih murah, melainkan karena jam `21:00` hanya terbuka saat musim dingin (termasuk Nov 2025–Jan 2026 ketika rezim spread masih `160 pts`). Sebaliknya jam `22:00` didominasi musim panas 2026 saat rezim spread `240–280 pts` (di M15 `spread_max` mencapai `340 pts` di jam `22:00`).
  - Lonjakan ekor spread ekstrem pada H1 terjadi tepat sebelum penutupan harian: **`19:00 UTC` (max `768 pts`)** dan **`20:00 UTC` (max `773 pts`)**.
  - **Aturan praktis filter jam**: Hindari membuka posisi baru pada **`20:00–23:00 UTC`** (area rollover & likuiditas tipis) dan pasang batas spread real-time (misal blokir entry bila spread > `300 pts`).

## 3. Pergeseran Rezim Spread & Harga (Temuan Bulanan)

Kenapa spread median `M15` (`240 pts`) lebih tinggi daripada `H1` (`200 pts`)? Tabel bulanan H1 menjawabnya secara langsung:

| Periode (UTC) | Harga Close (USD/oz) | Spread Median / P95 (pts) | ATR-14 Median ($) | Karakter Rezim |
| --- | --- | --- | ---: | --- |
| `2025-04` – `2026-01` | `3.128,9` – `5.562,6` | `159–160` / `159–160` | `7,12` – `20,35` | Rezim spread rendah stabil & reli besar |
| `2026-02` – `2026-05` | `4.204,1` – `5.407,9` | **`240–280`** / **`240–364`** | **`19,07` – `31,91`** | Lonjakan volatilitas ekstrem & pelebaran spread |
| `2026-06` – `2026-11` | `3.445,8` – `4.684,3` | `240–260` / `240–280` | `14,31` – `19,95` | Rezim spread menengah-lebar (seluruh data M15 masuk di sini) |
| `2026-12` (s.d. 24 Des) | `3.572,0` – `3.850,2` | `200` / `200` | `17,45` | Spread mulai kembali turun ke `200 pts` |

> [!TIP]
> Implikasi backtest: **Jangan memakai spread konstan `160 pts`!** Gunakan kolom `spread` aktual per bar dari MT5 (ditambah slippage/komisi konservatif sesuai jenis akun Exness yang disimulasikan) agar hasil backtest tidak terlalu optimistis di rezim volatilitas tinggi 2026.

## 4. Distribusi *Log Return* & Autokorelasi (Momentum vs *Mean-Reversion*)

Grafik diagnostik: [eda_returns_h1.png](../../results/eda_returns_h1.png).

### 4.1 Statistik Distribusi

| Metrik | H1 (`N=9.999`) | M15 (`N=9.999`) |
| --- | ---: | ---: |
| Gap bar (`> interval normal`) | 437 | 109 |
| Estimasi bar / tahun | `5.925,0` | `23.866,0` |
| Mean (bps / bar) | `+0,0900` | `-0,1026` |
| Std Dev (bps / bar) | `33,0675` | `15,2789` |
| Volatilitas disetahunkan (~) | `25,45%` | `23,60%` |
| Skewness | **`-1,0354`** | `+0,1769` |
| Excess Kurtosis | **`19,44`** | **`13,09`** |
| Min / P01 / P50 / P99 / Max (bps) | `-589,55` / `-99,98` / `+0,22` / `+91,96` / `+254,49` | `-178,32` / `-38,55` / `-0,28` / `+42,76` / `+193,56` |

- Baik H1 maupun M15 sangat ***fat-tailed*** (`excess kurtosis` `19,4` dan `13,1`). Di H1 terlihat ekor kiri tajam (penurunan terburuk 1 jam `-5,90%` vs kenaikan terbaik `+2,54%`).
- Implikasi risiko: *Position sizing* dan Stop Loss **wajib adaptif terhadap volatilitas (berbasis ATR)**, disertai *max daily loss circuit breaker*.

### 4.2 Autokorelasi Lag 1–10 (95% CI ≈ `±0,0196`)

| Lag | H1 Raw | H1 No-Gap (`N=9.562`) | H1 `\|ret\|` | M15 Raw | M15 No-Gap (`N=9.890`) | M15 `\|ret\|` |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | -0,0160 | -0,0141 | **+0,2525** | **-0,0210** | **-0,0216** | **+0,2125** |
| 2 | -0,0045 | -0,0182 | **+0,2073** | -0,0063 | -0,0066 | **+0,2014** |
| 3 | +0,0130 | +0,0164 | **+0,1520** | -0,0049 | -0,0040 | **+0,1475** |
| 4 | +0,0117 | +0,0126 | **+0,1728** | **+0,0363** | **+0,0388** | **+0,1535** |
| 5 | +0,0030 | -0,0144 | **+0,1547** | -0,0152 | -0,0179 | **+0,1176** |
| 6 | -0,0063 | **-0,0257** | **+0,1771** | -0,0112 | -0,0055 | **+0,1269** |
| 7 | -0,0174 | +0,0163 | **+0,1635** | +0,0089 | +0,0052 | **+0,0984** |
| 8 | **+0,0243** | **+0,0308** | **+0,1509** | **+0,0405** | **+0,0361** | **+0,0905** |
| 9 | +0,0078 | +0,0077 | **+0,1628** | +0,0123 | +0,0141 | **+0,0623** |
| 10 | +0,0180 | **+0,0211** | **+0,1570** | -0,0032 | +0,0029 | **+0,0722** |
| **Ljung-Box Q(10)** | **19,03** | **33,90** | — | **40,61** | **38,77** | — |

*(Nilai kritis $\chi^2_{10}$: `18,31` pada α=5%, `23,21` pada α=1%.)*

**Interpretasi Kuantitatif:**
1. **Bukti *mean-reversion* 1-bar sangat lemah & kalah oleh biaya transaksi**: Lag 1 bernilai negatif kecil (`-0,0160` di H1 tidak signifikan; `-0,0210` di M15 tipis melewati CI). Secara linear pada M15, besar efek lag-1 hanyalah `|-0,0210| × 15,28 bps ≈ 0,32 bps`, masih lebih kecil daripada spread tipikal `240 pts` (`≈ 0,60 bps` pada `$4.000/oz`).
2. **Sinyal momentum / persistensi multi-jam layak diuji**: Pada H1 terdapat ACF positif signifikan di **lag 8 (`+0,0243` raw / `+0,0308` no-gap)**, sedangkan pada M15 muncul puncak positif jelas di **lag 4 (`+0,0363`, setara 1 jam)** dan **lag 8 (`+0,0405`, setara 2 jam)** — konsisten setelah gap bar dibuang. *Namun*, karena seluruh data M15 berada di periode OOS H1, fenomena M15 ini harus diuji ulang di histori M15 yang lebih panjang sebelum dijadikan aturan trading.
3. **Sinyal terkuat di dataset adalah *Volatility Clustering***: ACF `|log return|` sangat tinggi dan persisten di H1 (`+0,2525` lag 1, bertahan `+0,15`–`+0,21` hingga lag 10) maupun M15 (`+0,2125` lag 1 → `+0,0722` lag 10). Ini mendukung penggunaan **filter rezim volatilitas (ATR percentile)** dan *volatility-adjusted breakout / trend-following* dibandingkan strategi *scalping* mean-reversion murni.

## 5. Rekomendasi Pembagian Kronologis *In-Sample* & *Out-of-Sample* (H1)

Titik 70% tepat berada di indeks bar `7000` (`2026-06-24T10:00:00+00:00`). Batas awal bulan UTC terdekat yang paling rapi adalah **`2026-07-01T00:00:00+00:00`** (awal Q3 2026):

| Segmen | Rentang Tanggal (UTC) | Jumlah Bar H1 | Porsi | Karakter Rezim Pasar |
| --- | --- | ---: | ---: | --- |
| **In-Sample (IS)** | `2025-04-16 20:00` → `2026-06-30 23:00` | `7.105` | **71,05%** | Konsolidasi 2025 → reli besar ke `5.563` → koreksi & lonjakan spread `160→280 pts` |
| **Out-of-Sample (OOS)** | `2026-07-01 00:00` → `2026-12-24 07:00` | `2.895` | **28,95%** | Swing & tren turun/koreksi `4.684 → 3.446`, spread `200–260 pts` |

- **Purge / Embargo**: Kosongkan `24–48` bar H1 di sekitar batas `2026-07-01` agar indikator/label *rolling* tidak bocor dari IS ke OOS.
- **Catatan Rezim**: Perbedaan rezim (IS lebih bullish/volatile, OOS lebih korektif) adalah uji ketahanan yang sangat baik — hindari strategi yang hanya *overfit* ke *long-only* selama reli 2025–awal 2026.

> [!WARNING]
> **Peringatan Overlap M15**: **100% (`10.000 / 10.000` bar) dari `data/xauusd_m15.csv` (`2026-07-24` → `2026-12-24`) berada sepenuhnya di dalam periode OOS H1.** Dilarang melakukan tuning parameter berbasis `data/xauusd_m15.csv` jika tetap memakai split H1 di atas. Apabila ingin meriset strategi M15/multi-timeframe secara sah, tarik histori M15 lebih panjang (mencakup periode IS sebelum `2026-07-01`) terlebih dahulu.

## 6. Rekomendasi Hipotesis Strategi Berikutnya (Fase 2B)

1. **Hipotesis #1 — Breakout / Trend-Following Sesi Aktif (`H1`)**: Fokus pada jam likuiditas tinggi (`12:00–16:00 UTC`, opsional uji terpisah `00:00–02:00 UTC`), hindari `20:00–23:00 UTC`, sinyal kausal `shift(1)`, filter rezim volatilitas (ATR), SL berbasis ATR, dan *max daily loss* eksplisit.
2. **Standar Uji**: Bangun backtest engine *vectorized/event-driven* dengan spread aktual per bar (kolom `spread`) + asumsi slippage konservatif, serta uji unit anti *look-ahead bias* dan *risk guard* sebelum menjalankan eksperimen pertama di IS.
