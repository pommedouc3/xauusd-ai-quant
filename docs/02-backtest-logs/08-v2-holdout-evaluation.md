---
title: "Hasil One-Shot Holdout v2.0 (2024-01-05 → 2026-12-24 UTC) — PASS (5/5)"
date: 2026-12-24
tags:
  - xauusd
  - v2-0
  - holdout
  - backtest-log
  - pass
symbol: XAUUSDm
timeframes:
  - H4
  - D1
segment: V2_ONE_SHOT_HOLDOUT
mode: DEMO
status: pass-pending-review
---

# Evaluasi One-Shot Holdout — Frozen v2.0 (`PASS` 5/5)

Evaluasi tunggal (*one-shot*) dijalankan mengikuti dokumen pre-registration [08-v2-freeze-and-holdout-criteria.md](../01-hypotheses/08-v2-freeze-and-holdout-criteria.md) **tanpa mengubah satu baris pun** kode inti (`src/data_utils.py`, `src/backtest.py`, `src/risk_manager.py`, `src/strategy_trend_v2.py`) maupun parameter strategi.

- **Commit Pra-Holdout Freeze**: **`4b57366`**
- **Fail-closed safety gate**: tanpa flag `--confirm-unlock-holdout` → **`GATE_EXIT_CODE=2`** (data Holdout tidak dibaca).
- **Regresi unit test**: `pytest -v` → **`25 passed in 5,90s`** (`0` warning).
- **Batas embargo**: bar H1 pertama `>= 2024-01-01` = `2024-01-01T23:00Z` → `+48 bar H1` = `2024-01-04T01:00Z` → mulai posisi flat di sesi **`2024-01-05T00:00Z`** hingga **`2026-12-24T10:00Z`** (`4.756` bar `H4`, `768` bar `D1`, rentang harga **`$1.984,12 – $5.595,35/oz`**).
- **Asumsi biaya**: `spread` aktual pembuka bucket (sanitasi kausal, `spread=first`) + `slippage_points = 50 pts/sisi`, `max_spread_atr_ratio = 0,15`, `friday_flat_enabled = False`.
- **Grafik & JSON**: [v2_holdout_evaluation.png](../../results/v2_holdout_evaluation.png) | [v2_holdout_summary.json](../../results/v2_holdout_summary.json).

---

## 1. Papan Skor Kriteria Wajib (`Frozen v2.0` Asymmetric `50k @ 0,5%`)

| # | Kriteria | Ambang | Aktual | Status |
| :---: | --- | :---: | :---: | :---: |
| 1 | **Total Return bersih** | `> 0,0%` | **`+9,62%`** *(CAGR `+3,14%`)* | **`PASS`** |
| 2 | **Profit Factor gabungan (A+B, berbobot)** | `>= 1,15` | **`1,906`** *(Sym PF `1,597`)* | **`PASS`** |
| 3 | **`Sharpe Daily (√252)`** | `>= 0,50` | **`1,267`** *(Sym MTM `0,930`)* | **`PASS`** |
| 4 | **Max DD Harian** | `<= 10,0%` | **`1,70%`** *(B&H `34,66%`)* | **`PASS`** |
| 5 | **Worst Single-Trade R (mentah unweighted)** | `>= -2,00R` | **`-1,007R`** *(`SL_GAP=0`, `TRAIL_GAP=1`)* | **`PASS`** |

**Vonis Keseluruhan**: **`PASS` (5/5) — Layak Maju ke Fase 4: MT5 Demo Forward Test (Shadow Desk)**.

> [!WARNING]
> **Catatan Kejujuran & Kehati-hatian (Wajib Dibaca Sebelum Percaya Penuh):**
> 1. **Rezim Bull Emas Historis (`2024–2025`)**: Harga emas melesat `+28,30%` (`2024`) dan `+62,52%` (`2025`) menuju `$5.595/oz`, mendorong performa `LONG` sangat tinggi (`90` trade, WR `53,33%`, PF `2,530`, `+0,504R`, **`+$10.240,41`**) sementara `SHORT` masih negatif (`53` trade, WR `30,19%`, PF `0,681`, `-0,205R` mentah, `-$1.089,35` berbobot). Jangan mengasumsikan `Sharpe 1,27` selalu terulang pada tahun *sideways* seperti `2021–2022` (`IS: -2,17%, -0,80%`).
> 2. **Tumpang Tindih Parsial `2025-04 → 2026-12`**: Periode tersebut pernah diamati pada v1.0 (`H1`), namun **`2024-01 → 2025-04` benar-benar belum pernah dilihat** (terbukti kuat: `2024 +2,04%`, `2025 +6,35%`). Validasi OOS 100% baru tetap melalui **Shadow Desk MT5 Demo**.
> 3. **Kenaikan Kebutuhan Modal `XAUUSDc` akibat Harga Emas `$5.000+`**: Lihat Bagian 6 — modal `$500` Cent kini hanya menutup `~P90` risiko `D1` (`$463`); modal kecil `$100` Cent melewatkan **`232` sinyal**.

---

## 2. Ringkasan Kandidat Utama & Pembanding Transparan

| Portofolio / Strategi (`2024-01-05` → `2026-12-24`) | Return | CAGR | `ShpD √252` | Max DD | Calmar | Trades | PF | Exp R | Cost |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Frozen v2.0` (`Combined 50/50 Asym`, `$50k @ 0,5%`)** | **`+9,62%`** | **`+3,14%`** | **`1,267`** | **`1,70%`** | **`1,847`** | `143` (`skip=6`) | **`1,906`** | `+0,279R` *(w)* | `$212,21` |
| `Combined 50/50 Symmetric` (Replay `$50k`) | `+8,46%` | `+2,77%` | `1,035` | `2,08%` | `1,332` | `143` (`skip=6`) | `1,597` | `+0,241R` | `$256,55` |
| `Combined 50/50 Symmetric` (Native MTM `$50k`) | `+8,09%` | `+2,65%` | `0,930` | `2,65%` | `1,000` | `143` (`skip=6`) | — | — | — |
| `V2-A (H4)` solo — Asymmetric (Replay) | **`+12,73%`** | `+4,12%` | `0,995` | `2,75%` | `1,498` | `120` (`skip=1`) | `1,684` | `+0,211R` *(w)* | `$196,06` |
| `V2-A (H4)` solo — Symmetric (Native MTM) | `+11,10%` | `+3,61%` | `0,818` | `3,87%` | `0,933` | `120` (`skip=1`) | `1,487` | `+0,191R` | `$235,15` |
| `V2-B (D1)` solo — Asymmetric (Replay) | `+6,41%` | `+2,11%` | `0,795` | **`0,96%`** | `2,198` | `23` (`skip=5`) | `3,334` | `+0,637R` *(w)* | `$16,15` |
| `V2-B (D1)` solo — Symmetric (Native MTM) | `+5,02%` | `+1,66%` | `0,748` | `2,05%` | `0,810` | `23` (`skip=5`) | `2,191` | `+0,503R` | `$21,40` |
| Small `$10k @ 0,5%` Asymmetric (Cent `$100` eq.) | `+3,61%` | `+1,20%` | `0,759` | `1,20%` | `1,000` | `80` (**`skip=232`**) | `1,699` | `+0,266R` *(w)* | `$28,00` |
| **`Buy & Hold XAUUSDm`** | `+78,29%` | `+21,51%` | `0,982` | **`34,66%`** | `0,621` | — | — | — | — |

- **Sanity check Replay vs MTM (`Symmetric`)**: `MTM = +8,09%` vs `Replay = +8,46%` (selisih **`+0,37 pp`** akibat perbedaan waktu pencatatan posisi terbuka vs realisasi saat exit di sekitar lonjakan/koreksi besar 2025–2026).
- **Metrik ekor & eksekusi (`Frozen v2.0`)**: Gross PnL **`+$9.363,26`**, Cost **`$212,21`** (**`2,27%`** dari gross PnL!), Net PnL **`+$9.151,06`**; `WR = 44,76%`, `medR = -0,186R`, `p90R = +1,971R`, **`maxR = +9,072R`**, `worstR = -1,007R`, `avg_hold_days = 6,73` hari, exits `{'TRAIL_SL': 111, 'SL': 31, 'TRAIL_GAP': 1}`, **`SL_GAP = 0`**, **`daily_breaker_trips = 0`**, korelasi harian `H4` vs `D1` = **`+0,3934`**.

---

## 3. Breakdown Tahunan (`2024–2026`) & Sub-Jendela `H2-2026`

| Periode | `Frozen v2.0` (Asym) | `ShpD` | DD | Trades / PF | `Symmetric` | `V2-A H4` | `V2-B D1` | `$10k` (skip `H4`/`D1`) | `Buy & Hold` |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2024** | **`+2,04%`** | `0,73` | `1,70%` | `51` / `1,451` | `+0,79%` | `+2,28%` | `+1,73%` | `+1,68%` (`0`/`24`) | `+28,30%` |
| **2025** | **`+6,35%`** | `2,24` | `0,59%` | `48` / `3,370` | `+5,89%` | `+8,87%` | `+3,81%` | `+1,83%` (`31`/`48`) | `+62,52%` |
| **2026** | **`+1,12%`** | `0,77` | `0,69%` | `44` / `1,328` | **`+1,84%`** | `+1,23%` | `+0,99%` | `+0,07%` (`98`/`31`) | **`-15,81%`** |
| **`H2-2026`** *(07-01→12-24)* | **`+0,28%`** | `0,33` | `0,69%` | `25` / `1,136` | `+0,26%` | `+0,27%` | `+0,27%` | `+0,07%` | **`-9,54%`** |

- **Kontras terhadap v1.0 di `H2-2026`**: Saat **v1.0 (`H1`)** gagal (`-1,46%`, PF `0,897`, `ShpD -0,615`) dan `Buy & Hold` jatuh **`-9,54%`** (DD `24,01%`), **`Frozen v2.0`** tetap positif **`+0,28%`** (`DD 0,69%`, `worstR -1,002R`, `0` gap, `maxR +5,542R`).
- **Mengapa `Short 0,5×` tetap dipertahankan**: Pada tahun koreksi **`2026` (`B&H -15,81%`)**, `Symmetric (1,0L/1,0S)` mengungguli `Frozen v2.0` (`+1,84%` vs `+1,12%`) karena sisi *Short* memanen tren turun. Sisi *Short* tetap menjadi lindung nilai struktural yang berharga.

---

## 4. Uji Stres Slippage (`Frozen v2.0` Asymmetric)

| Slippage (`pts/sisi`) | Return | CAGR | `ShpD √252` | Max DD | Calmar | PF (w) | Cost (w) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `0` | `+9,69%` | `+3,16%` | `1,276` | `1,68%` | `1,881` | `1,917` | `$138,11` |
| **`50` (default)** | **`+9,62%`** | **`+3,14%`** | **`1,267`** | **`1,70%`** | **`1,847`** | **`1,906`** | **`$212,21`** |
| `100` | `+9,55%` | `+3,12%` | `1,258` | `1,72%` | `1,814` | `1,895` | `$285,94` |
| `150` | `+9,48%` | `+3,10%` | `1,249` | `1,74%` | `1,782` | `1,884` | `$359,94` |

Performa sangat kebal terhadap gesekan eksekusi: menaikkan *slippage* dari `0` ke `150 pts/sisi` hanya menggeser return `-0,21 pp` (`+9,69% → +9,48%`).

---

## 5. Dampak Modal Kecil `$10k` & Tabel Modal Minimum `XAUUSDc` Aktual (`2024–2026`)

Pada **`$10k @ 0,5%`** (setara **`$100` USD** di akun Cent `XAUUSDc`), lonjakan harga emas membuat **`H4` melewatkan `129` sinyal** (`2025: 31`, `2026: 98`) dan **`D1` melewatkan `103` sinyal** (`2024: 24`, `2025: 48`, `2026: 31`) — hanya menyisakan `2` trade `D1` selama 3 tahun!

| TF (Bar valid) | Persentil | `2 × ATR_14` (`$/oz`) | `XAUUSDc` `0,5%` Risk | `XAUUSDm` `0,5%` Risk |
| --- | :---: | :---: | :---: | :---: |
| **`H4`** (`4.743`) | `P50` | `$40,22` | `$80,44` (`8.044 USC`) | `$8.044` |
| **`H4`** (`4.743`) | `P90` | `$88,52` | `$177,05` (`17.705 USC`) | `$17.705` |
| **`H4`** (`4.743`) | `P95` | `$109,08` | **`$218,16` (`21.816 USC`)** | `$21.816` |
| **`H4`** (`4.743`) | `Max` | `$360,67` | `$721,35` (`72.135 USC`) | `$72.135` |
| **`D1`** (`755`) | `P50` | `$106,15` | `$212,31` (`21.231 USC`) | `$21.231` |
| **`D1`** (`755`) | `P90` | `$231,66` | **`$463,32` (`46.332 USC`)** | `$46.332` |
| **`D1`** (`755`) | `P95` | `$322,63` | `$645,26` (`64.526 USC`) | `$64.526` |
| **`D1`** (`755`) | `Max` | `$455,35` | `$910,71` (`91.071 USC`) | `$91.071` |

> [!IMPORTANT]
> **Implikasi Operasional untuk Fase 4 & Real Cent Nanti:** Karena `2 × ATR_14` naik ~`4×` lipat dibanding `2018–2023`, di harga emas `$3.000–$5.500/oz`:
> - **`$500 USD` (`50.000 USC`) di `XAUUSDc`** menutup `>P95` `H4` (`$218`) dan `~P90` `D1` (`$463`) pada risiko `0,5%`.
> - **`$700–$1.000 USD` (`70.000–100.000 USC`)** dibutuhkan untuk `skip ≈ 0` penuh di `D1` pada risiko `0,5%` (atau risiko `1,0%` pada `$350–$500 USD` jika DD ~`3,5–10%` dapat diterima).
> - Alternatif bila modal awal kecil (`$100–$250` Cent): jalankan **`V2-A (H4)` saja** pada risiko `0,5%–1,0%` (karena `P95` `H4` hanya `$218` di `0,5%` / `$109` di `1,0%`).

---

## 6. Perbandingan Ringkas Lintas 9 Tahun (`2018–2026`, IS vs Holdout)

| Metrik (`Frozen v2.0` Asym, `$50k @ 0,5%`) | IS v2.0 (`2018–2023`, 6 thn) | Holdout v2.0 (`2024–2026`, 3 thn) |
| --- | :---: | :---: |
| Total Return / CAGR | `+9,21%` / `+1,48%` | **`+9,62%` / `+3,14%`** |
| `Sharpe Daily (√252)` | `0,556` | **`1,267`** |
| Max DD Harian | `4,58%` *(B&H `21,34%`)* | **`1,70%`** *(B&H `34,66%`)* |
| Profit Factor (w) | `1,338` | **`1,906`** |
| Worst Trade R (raw) | `-1,015R` | **`-1,007R`** |
| Rasio Biaya / Gross PnL | `11,9%` | **`2,27%`** |
| Korelasi Harian `H4` vs `D1` | `+0,4001` | `+0,3934` |

---

## 7. Keputusan & Langkah Berikutnya (Fase 4 — Shadow Desk MT5 Demo)

**`Frozen v2.0` (`4b57366`) lulus seluruh 5 kriteria (`PASS`).** Tidak ada optimasi atau perubahan kode inti yang diizinkan pasca-Holdout. Langkah yang direkomendasikan:
1. Review & commit hasil evaluasi Holdout ini ke Git + perbarui `README.md`.
2. Masuk ke **Fase 4 — MT5 Demo Forward Test (Shadow Desk)** pada mode **`TRADING_MODE=DEMO`** (default fail-closed): bangun runner eksekusi aman ber-SL wajib + *daily loss guard* + *paper/demo journal* di `docs/03-demo-journal/`, cek spread/komisi riil & swap *overnight* `XAUUSDm` (penting karena rata-rata hold `6,7` hari!), serta jalankan minimal `1–3` bulan sebelum mempertimbangkan modal kecil Real Standard Cent (`XAUUSDc`).
