# `xauusd-ai-quant`

Sistem riset dan eksekusi *quantitative trading* berbasis disiplin statistik untuk instrumen **XAUUSD** (`XAUUSDm` pada broker Exness) menggunakan **MetaTrader 5** di Windows dan Python (`.venv/`).

> **Keamanan & Mode `DEMO` Default:** Seluruh koneksi MT5 pada tahap ini bersifat *read-only* dengan pengaman *fail-closed* `TRADING_MODE=DEMO` (`account_info().trade_mode == DEMO`). Kredensial disimpan lokal di `.env` (di-ignore Git) dan dilarang keras di-hardcode atau di-commit. Eksekusi akun real tidak diizinkan tanpa instruksi eksplisit pemilik proyek.

## Tujuan Proyek

- Membangun pipeline data historis `XAUUSDm` yang bersih, kausal, dan dapat direproduksi langsung dari MetaTrader 5.
- Menguji strategi secara jujur: bebas *look-ahead bias*, biaya transaksi konservatif, validasi kronologis (*in-sample* / *out-of-sample* terkunci sekali pakai), serta menolak ide yang gagal uji (*Occam's Razor*).
- Menegakkan manajemen risiko wajib (SL berbasis ATR sejak entry dan *max daily loss circuit breaker*) sebelum *forward test* Akun Demo.

## Arsitektur Modul

| Path | Peran |
| --- | --- |
| `src/mt5_client.py` | Konektor MT5 *read-only* (fail-closed Demo guard), spesifikasi kontrak simbol, & penarik data historis UTC |
| `src/eda.py` | *Exploratory Data Analysis* sesi UTC, profil spread/rollover, distribusi *log return*, ACF, & rekomendasi split IS/OOS |
| `src/risk_manager.py` | Kalkulasi lot dinamis dari spesifikasi tick (`XAUUSDm` USD & `XAUUSDc` Cent, *floor rounding*) & `DailyLossGuard` (`2,0%`) |
| `src/strategy_baseline.py` | Baseline A — H1 Session Trend-Breakout (`EMA 50/200` + `Donchian 20 shift(1)`, `07:00–16:00 UTC`, blokir `19:00–22:00 UTC`) |
| `src/strategy_pullback.py` | Baseline B — H1 Confirmed Trend-Pullback (`EMA 20/50/200` + konfirmasi searah tren) |
| `src/backtest.py` | Engine *event-driven* bar-by-bar (sinyal close `t` → open `t+1`, SL-first intra-bar, spread aktual, opsi *Friday flat*, kunci keras IS) |
| `src/compare_baselines.py` | Sanity check R-multiple/Sharpe & komparasi IS Breakout vs Pullback vs Combined 50/50 |
| `src/meta_labeling.py` | Ablation risiko akhir pekan (*Friday flat*) & AI Meta-Labeling (*Expanding Purged & Embargoed 48h Walk-Forward CV*) |
| `src/evaluate_oos.py` | Evaluator *one-shot OOS* ber-gate (`--confirm-unlock-oos`) dengan *embargo* `48` bar & sensitivitas biaya |
| `tests/` | Pengujian otomatis `pytest` (14 test: anti *look-ahead*, lot USD/Cent, SL-first, *daily loss*, *purge*, *Friday flat*) |
| `docs/` | Vault Obsidian: `00-context/STATUS.md`, `01-hypotheses/`, `02-backtest-logs/`, `03-demo-journal/` |

## Ringkasan Siklus Riset v1.0 (Arsip Lengkap)

Riset v1.0 dijalankan pada `10.000` closed bar `XAUUSDm` **H1** (`2025-04-16` → `2026-12-24 UTC`), dengan bukti *freeze* pra-OOS di commit **`694b9da`**:

| Tahap & Segmen | Konfigurasi | Total Return | Profit Factor | `Sharpe Daily √252` | Max DD Harian | Worst Trade (R) | Status |
| --- | --- | ---: | ---: | ---: | ---: | ---: | :---: |
| **IS** (`2025-04-16` → `2026-06-30`, `7.105` bar) | Baseline A (Breakout, FF OFF) | `+14,58%` | `1,460` | `1,547` | `4,27%` | `-2,894R` | Arsip |
| **IS** (`2025-04-16` → `2026-06-30`, `7.105` bar) | Baseline B (Pullback, FF OFF) | `+13,80%` | `1,301` | `1,385` | `3,57%` | `-2,648R` | Arsip |
| **IS** (`2025-04-16` → `2026-06-30`, `7.105` bar) | Combined 50/50 (FF OFF) | `+14,29%` | — | `1,744` | `3,00%` | `-2,894R` | Arsip |
| **IS** (`2025-04-16` → `2026-06-30`, `7.105` bar) | Combined 50/50 (**FF ON**) | `+15,09%` | — | `2,020` | `2,15%` | `-1,061R` | *Frozen v1.0* |
| **IS Purged WF** (`201` OOF / pool `301`) | AI Meta-Labeling (`LogReg`/`RF`) | `+7,24%` / `+2,00%` | `1,598` / `1,174` | `1,684` / `0,558` | `2,67%` / `3,13%` | `-2,648R` | **`DROP`** |
| **One-Shot OOS** (`2026-07-03` → `2026-12-24`, `2.847` bar) | **Combined 50/50 Frozen v1.0 (FF ON)** | **`-1,46%`** | **`0,897`** | **`-0,615`** | **`2,41%`** | **`-1,000R`** | **`FAIL` (Do Not Deploy)** |
| **One-Shot OOS** (pembanding) | Buy & Hold `XAUUSDm` | `-12,59%` | — | `-0,869` | `24,35%` | — | Benchmark |

- **Mengapa AI Meta-Labeling v1.0 di-`DROP`**: Pada sampel kecil (`100–280` trade latih) dan rezim *win rate* non-stasioner, `LogReg` (`AUC 0,5380`, `Log-Loss 0,7282`) maupun `RF` (`AUC 0,4545`, `Log-Loss 0,7335`) kalah kalibrasi dari *Dummy base-rate* (`Log-Loss 0,7032`) dan menurunkan Sharpe OOF dibanding Combined 50/50 tanpa filter (`2,247`).
- **Mengapa v1.0 `FAIL / Do Not Deploy` di One-Shot OOS**: 3 dari 5 kriteria gagal (Return, PF, Sharpe), walau risk engine berhasil menahan Max DD di `2,41%` dan `worstR = -1,000R` saat emas turun `-12,59%` (Max DD `26,44%`). Rentang `2026-07-01` → `2026-12-24` kini berstatus *sudah dilihat* — tidak dilakukan *re-tuning* di atasnya.

## Arah Riset v2.0

1. **Perluasan dataset multi-tahun** `XAUUSDm` `H1` (target mulai `2018-01-01 UTC` atau paling awal di server Exness) agar mencakup berbagai rezim makro (sideways, COVID-19, kenaikan suku bunga, reli 2024–2025, koreksi 2026).
2. **Validasi *Rolling Walk-Forward* lintas rezim**, penyempurnaan model biaya/slippage (memisahkan spread barrier vs slippage/komisi langsung pada PnL), serta evaluasi ulang strategi dan *regime-aware AI Meta-Labeling* hanya ketika sampel trade memadai (`>= 1.000+` trade).

## Memulai Secara Lokal

1. Salin `.env.example` menjadi `.env`, isi kredensial **Akun Demo** Exness (`MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER`), dan pastikan `TRADING_MODE=DEMO`.
2. Instal dependensi di `.venv/`: `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
3. Baca [AGENTS.md](AGENTS.md) dan pantau status terbaru di [docs/00-context/STATUS.md](docs/00-context/STATUS.md).
