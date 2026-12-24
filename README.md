# `xauusd-ai-quant`

Sistem riset dan eksekusi *quantitative trading* berbasis disiplin statistik untuk instrumen **XAUUSD** (`XAUUSDm` pada broker Exness) menggunakan **MetaTrader 5** di Windows dan Python (`.venv/`).

> **Keamanan & Mode `DEMO` Default:** Seluruh skrip riset dan runner eksekusi menegakkan pengaman *fail-closed* `TRADING_MODE=DEMO` (`account_info().trade_mode == ACCOUNT_TRADE_MODE_DEMO`). Kredensial disimpan lokal di `.env` (di-ignore Git) dan dilarang keras di-hardcode atau dicetak. Eksekusi akun real tidak diizinkan tanpa instruksi eksplisit pemilik proyek.

## Disiplin Rekayasa & Anti-Leakage

- **Bebas *look-ahead bias***: sinyal dihitung pada *closed bar* `t` dan dieksekusi pada `open[t+1]`; resampler `H1 → H4 / D1` memakai **`spread = first`** (spread pembuka bucket, bukan `mean`/`max` bar masa depan); sesi `D1` diselaraskan ke NY rollover (`+2h`) agar *stub candle* Minggu malam tidak mendistorsi `ATR_14` / `Donchian`.
- **Model biaya v2.0 realistis**: sanitasi `spread <= 0` kausal, filter relatif `spread / ATR_14 <= 0,15`, **`slippage_points = 50 pts/sisi`** yang memotong PnL terealisasi langsung (SL/TP di-anchor ke harga *pre-slippage*), dan dukungan `commission_per_lot`.
- **Validasi kronologis & *One-Shot Holdout***: seluruh hipotesis di-registrasi di `docs/01-hypotheses/` *sebelum* dijalankan, dibekukan lewat Git commit (`694b9da` untuk v1.0, `4b57366` untuk v2.0), dan dievaluasi lewat evaluator *fail-closed* (`--confirm-unlock-oos` / `--confirm-unlock-holdout`).
- **Pengujian otomatis**: **`25` unit test** `pytest` lolos (`0` warning) mencakup anti *look-ahead*, pembobotan lot USD/Cent, *worst-case SL-first*, *daily loss circuit breaker*, *cross-strategy purge + embargo*, *Friday flat*, resampler kausal, dan *monotonic trailing stop*.

## Evolusi Riset: `v1.0` → `Frozen v2.0` (`PASS 5/5`)

Dataset multi-tahun: **`52.977` closed bar `XAUUSDm` `H1`** (`2018-01-02` → `2026-12-24 UTC`), dibagi **IS v2.0 (`2018–2023`, 6 tahun)** dan **Holdout v2.0 (`2024–2026`, 3 tahun, embargo `48` bar H1)**.

| Siklus & Segmen | Strategi / Konfigurasi | Return | `Sharpe Daily √252` | Max DD | Profit Factor | Biaya | Status |
| --- | --- | ---: | ---: | ---: | ---: | ---: | :---: |
| **v1.0 IS** (`2025-04` → `2026-06`) | H1 Combined 50/50 (FF ON, `694b9da`) | `+15,09%` | `2,020` | `2,15%` | — | — | Arsip |
| **v1.0 OOS** (`2026-07` → `2026-12`) | **H1 Combined 50/50 Frozen v1.0** | **`-1,46%`** | **`-0,615`** | `2,41%` | **`0,897`** | — | **`FAIL`** |
| **Fase 3A IS** (`2018–2023`, 6 thn) | H1 Combined 50/50 (`slip=50`, FF ON) | **`-23,46%`** | — | — | — | `88,7%` rugi | *Diagnosa* |
| **Fase 3B IS** (`2018–2023`, `$10k`) | `V2-A H4` + `V2-B D1` (`skip=36`, Sym) | `+9,74%` | `0,623` | `4,53%` | `1,327` | `$280,52` | Positif |
| **Fase 3C IS** (`2018–2023`, `$50k`) | **`Frozen v2.0` (`Asym 1,0L/0,5S`, `FF=OFF`)** | **`+9,21%`** | **`0,556`** | **`4,58%`** | **`1,338`** | `$1.262,51` | *Frozen (`4b57366`)* |
| **Holdout v2.0** (`2024-01-05` → `2026-12-24`) | **`Frozen v2.0` (`50k @ 0,5%`, `slip=50`)** | **`+9,62%`** | **`1,267`** | **`1,70%`** | **`1,906`** | **`$212,21`** | **`PASS (5/5)`** |
| **Holdout v2.0** (pembanding) | `Buy & Hold XAUUSDm` | `+78,29%` | `0,982` | `34,66%` | — | — | Benchmark |

- **Ketahanan koreksi `2026`**: `Frozen v2.0` positif di **3/3 tahun Holdout** (`2024: +2,04%`, `2025: +6,35%`, **`2026: +1,12%`** vs `B&H -15,81%`, **`H2-2026: +0,28%`** vs `B&H -9,54%` dan v1.0 `-1,46%`), dengan `worstR = -1,007R`, `SL_GAP = 0`, `TRAIL_GAP = 1`, dan `daily_breaker_trips = 0`.
- **Ketahanan *slippage* Holdout (`0 / 50 / 100 / 150 pts/sisi`)**: `+9,69% / +9,62% / +9,55% / +9,48%` (`PF 1,917 → 1,884`; total biaya hanya `2,27%` dari *gross PnL*).

### Grafik Kunci

**Evaluasi One-Shot Holdout v2.0 (`2024–2026`, `PASS 5/5`)**

![Evaluasi One-Shot Holdout v2.0](results/v2_holdout_evaluation.png)

**Pivot Timeframe Tinggi `H4`/`D1` — IS v2.0 (`2018–2023`, 6 Tahun)**

![Hasil Higher-TF Trend-Following IS v2.0](results/v2_higher_tf_is.png)

## Transparansi Keputusan *Occam's Razor* (`DROP`)

Komponen yang diuji ketat dengan *Purged & Embargoed Walk-Forward CV* dan **sengaja dibuang** karena tidak mengalahkan benchmark sederhana:

- **AI Meta-Labeling v1.0 (`H1`) — `DROP`**: `LogReg` (`AUC 0,5380`, `LL 0,7282`) dan `RF` (`AUC 0,4545`, `LL 0,7335`) kalah kalibrasi dari *Dummy base-rate* (`LL 0,7032`) dan menurunkan Sharpe OOF.
- **Rule-Based Regime Filter (`ADX_14 < 20` atau `ER_20 < 0,25 → 0,5×`) — `DROP`**: menandai `65,5%` trade OOF sebagai *choppy* dan memotong awal breakout (`OOF ShpD 0,039 → -0,184`, `PF 1,009 → 0,919`).
- **AI Soft-Sizing v2.0 (`LogReg alpha=2,0`, embargo `120h`) — `DROP`**: `AUC 0,4313`, `LL 0,6909` vs Dummy `0,6458`, `Brier 0,2447` vs Dummy `0,2267` (`OOF ShpD 0,039 → -0,112`). Klasifikasi biner `y = (R > 0)` tidak cocok untuk *trend-following* ber-WR `~35–45%` yang *edge*-nya berasal dari ekor kanan (`maxR +9R–12R`).
- **`H4 Friday flat-before-close` — `DROP` (OFF untuk `H4`/`D1`)**: merusak *edge* `H4` di IS (`+15,71% → +3,42%`).

## Catatan Kejujuran & Peringatan Operasional (Sebelum Fase 4)

1. **Modal `XAUUSDc` (`Standard Cent`, `1 oz/lot`, `vol_min = 0,01`) pada harga emas `$3.000–$5.500/oz`**: Pada Holdout, profil modal kecil `$10k @ 0,5%` (setara `$100` Cent) melewatkan **`232` sinyal** (`H4=129`, `D1=103`). Berdasarkan `2 × ATR_14` aktual `2024–2026` pada risiko `0,5%`:
   - `H4`: `P95` = **`$218`** (`21.816 USC`), `Max` = `$721`.
   - `D1`: `P90` = **`$463`**, `P95` = **`$645`**, `Max` = `$911`.
   Modal `$500` Cent menutup `>P95` `H4` dan `~P90` `D1`; `$700–$1.000` Cent dibutuhkan untuk `skip ≈ 0` penuh di `D1` pada risiko `0,5%`.
2. **Rezim Bull Historis & Tumpang Tindih Parsial**: `2024–2025` mencatat *bull run* emas ekstrem (`+28,3%`, `+62,5%`) dan rentang `2025-04 → 2026-12` pernah diamati di v1.0 (`H1`). Oleh karena itu, ujian OOS 100% baru tetap di **Fase 4: MT5 Demo Forward Test (Shadow Desk)**.
3. **Biaya *Overnight Swap***: belum dimodelkan di backtest (rata-rata hold `6,7` hari) — wajib diukur langsung dari `symbol_info()` dan jurnal transaksi selama *forward test* MT5 Demo.

## Struktur Modul Utama

| Path | Peran |
| --- | --- |
| `src/mt5_client.py` | Konektor MT5 *read-only* (fail-closed Demo guard) & penarik data `M15`/`H1` + multi-tahun `2018–2026` |
| `src/data_utils.py` | Resampler kausal `H1 → H4 / D1` (`spread = first`, `D1` NY-aligned `+2h`) |
| `src/risk_manager.py` | Sizing lot dinamis (`XAUUSDm` USD & `XAUUSDc` Cent, *floor rounding*) & `DailyLossGuard` (`2,0%`) |
| `src/backtest.py` | Engine *event-driven* v2.0 (sanitasi spread kausal, `slippage_points`, `commission_per_lot`, *uncapped TP*, trailing/channel ratchet) |
| `src/strategy_trend_v2.py` | Kandidat beku `V2-A (H4 Chandelier)` & `V2-B (D1 Classic Turtle S1)` |
| `src/regime_v2.py` | Fitur rezim kausal & Purged Walk-Forward CV v2.0 (embargo `120h`) |
| `src/evaluate_v2_is.py` / `evaluate_v2_phase3c.py` / `evaluate_v2_holdout.py` | Runner IS Fase 3B, ablasi Fase 3C, & *One-Shot Holdout* fail-closed |
| `tests/` | `25` pengujian otomatis `pytest` (anti *look-ahead*, biaya, trailing, *purge*, gate) |
| `docs/` | Vault Obsidian: `00-context/STATUS.md`, `01-hypotheses/`, `02-backtest-logs/`, `03-demo-journal/` |

## Memulai Secara Lokal

1. Salin `.env.example` menjadi `.env`, isi kredensial **Akun Demo** Exness (`MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER`), dan pastikan `TRADING_MODE=DEMO`.
2. Instal dependensi di `.venv/`: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Jalankan tes: `.\.venv\Scripts\python.exe -m pytest -v`.
4. Baca [AGENTS.md](AGENTS.md) dan pantau progres terbaru di [docs/00-context/STATUS.md](docs/00-context/STATUS.md).
