# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 18:43 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Siklus v1.0 resmi ditutup (`5553b00`, `FAIL / Do Not Deploy`); sanity check biaya selesai & data **`XAUUSDm` H1 multi-tahun (`2018–2026`, `52.977` bar)** siap untuk riset v2.0 — menunggu review sebelum commit Bagian B/C
- **Mode trading default**: `DEMO`
- **Instrumen target**: `XAUUSDm` (Exness via MetaTrader 5, Windows)

## Ringkasan Progres

### Selesai
- Struktur folder proyek tersedia (`src/`, `tests/`, `data/`, `results/`, `docs/00-context/`, `docs/01-hypotheses/`, `docs/02-backtest-logs/`, `docs/03-demo-journal/`).
- Virtual environment `.venv/` menggunakan **Python 3.14.8**.
- Commit riwayat di `origin/main` (siklus v1.0 ditutup bersih):
  - `72dd1e8` — inisialisasi fondasi workspace
  - `4945113` — read-only MT5 Demo client & historical fetcher
  - `9fc03b2` — checkpoint Fase 2A (EDA `XAUUSDm`)
  - `b0a8d0f` — checkpoint Fase 2B (backtest engine, risk manager, Baseline v1.0 IS)
  - `457e8fc` — checkpoint komparasi Breakout vs Pullback IS
  - `694b9da` — checkpoint pra-OOS Fase 2C (bukti freeze sebelum OOS dibuka)
  - `5553b00` — **penutupan v1.0 (`FAIL / Do Not Deploy`) & update `README.md`**
- **Sanity Check Sensitivitas Biaya OOS (Bagian B — selesai)**:
  - Penyebab pasti perubahan return hanya `-1,46% → -1,47%` (`-$1,35` pada Combined 50/50) antara `extra_cost_points = 0` vs `300`:
    1. Pada `src/backtest.py`, `sl_price`/`tp_price` untuk *Long* di-anchor ke `entry_price = open + cost` (bukan `open`), dan *Short* diisi tepat di `sl_price`/`tp_price` tanpa *exit slippage*. Artinya `extra_cost_points` **hanya** menggeser batas bar yang menyentuh SL/TP (efek probabilistik di sampel besar), **tidak** memotong dolar PnL trade yang tetap kena SL/TP.
    2. Di sampel `115` trade SL/TP OOS, **`0` trade** berubah outcome antara `0` vs `300 pts` (`SL/TP PnL` tetap persis `-$100,13` untuk A dan `-$241,11` untuk B).
    3. Selisih `-$1,50` (A: `0,05` lot × `$30`) dan `-$1,20` (B: `0,04` lot × `$30`) murni berasal dari **`6` trade `FRIDAY_FLAT`** (`0,5 × (-$1,50 - $1,20) = -$1,35` = `-0,0135%`).
  - **Tindak lanjut v2.0**: Pisahkan `spread` (mekanisme Bid/Ask barrier) dari **`commission_per_lot`** dan **`slippage_points`** (dipotong langsung dari PnL terealisasi saat entry/SL/market exit) agar uji stres biaya realistis bahkan di sampel terbatas. *(Arsip hasil v1.0 tidak diubah retroaktif.)*
- **Data Historis `XAUUSDm` H1 Multi-Tahun (Bagian C — selesai, belum di-commit)**:
  - `src/mt5_client.py` diperluas dengan opsi `--multiyear-h1 --start-year 2018` (`mt5.copy_rates_range` per blok tahunan, tetap *read-only* & *fail-closed* Demo guard, arsip `data/xauusd_h1.csv` tidak ditimpa).
  - Dataset tersimpan: **`data/xauusd_h1_multiyear.csv`** (di-ignore Git).
  - **Audit Kualitas**:
    - Total bar: **`52.977` closed H1 bar** | **`2018-01-02T06:00:00+00:00` → `2026-12-24T10:00:00+00:00`** (9 tahun penuh).
    - Gap besar (`> 120 jam / 5 hari kalender`): **`0`**.
    - Kelengkapan `spread`: **`52.977 / 52.977` non-null**; terdapat `21` bar `spread == 0` (`2019: 15`, `2021: 2`, `2023: 4`) yang wajib dibersihkan secara kausal (mis. *floor* spread > 0 / ffill) sebelum backtest v2.0.
    - Rezim harga & spread: `2018` (`1.166–1.365`, med `163`), `2019` (`1.268–1.555`, med `260`), `2020` (`1.456–2.070`, med `300`, P95 `624`, max **`2.400`**), `2021` (`1.678–1.958`, med `200`), `2022` (`1.617–2.069`, med `200`, max `1.955`), `2023` (`1.808–2.118`, med `200`), `2024` (`1.987–2.789`, med `199`), `2025` (`2.624–4.547`, med `160`), `2026` (`3.446–5.563`, med `240`, P95 `280`).

### Belum Dimulai / Menunggu
- Review & `git commit` perubahan `src/mt5_client.py` + `docs/00-context/STATUS.md` (Bagian B/C).
- Desain **v2.0**:
  1. Perbaiki model biaya di backtest engine (pisahkan `spread` barrier vs `commission` + `slippage` langsung pada PnL) dan sanitasi `21` bar `spread == 0` secara kausal.
  2. EDA multi-tahun `2018–2026` (perubahan rezim volatilitas, *spread-to-ATR*, serta kinerja *baseline* v1.0 di tiap tahun untuk diagnostik awal).
  3. Rancang protokol **Rolling / Anchored Walk-Forward** lintas tahun + holdout terbaru & uji ulang strategi maupun *regime-aware AI Meta-Labeling* dengan sampel besar (`>= 1.000+` trade).

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- `data/xauusd_h1.csv` (arsip v1.0) dan `data/xauusd_h1_multiyear.csv` (v2.0) sama-sama ter-ignore Git (`data/`).
- Perhatikan pada v2.0: filter tetap `max_spread_points = 300` akan memblokir banyak bar normal di `2019–2020`; pertimbangkan filter relatif berbasis **`spread / ATR_14`** atau persentil kausal.
- `git commit` untuk Bagian B/C (`src/mt5_client.py`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Multi-Year Fetcher**: Review `src/mt5_client.py` dan audit `xauusd_h1_multiyear.csv`, lalu commit & push.
2. **Backtest Engine v2.0 (Biaya Realistis)**: Tambahkan `commission_per_lot` + `slippage_points` yang langsung mengurangi PnL terealisasi, sanitasi `21` bar `spread == 0` secara kausal, dan perbaiki 2 warning deprecation minor (`day_of_week`, `alpha`).
3. **EDA & Diagnostik Multi-Rezim (`2018–2026`)**: Petakan rezim pasar & *spread/ATR* per tahun, lalu rancang protokol *Rolling Walk-Forward* v2.0 beserta hipotesis baru di `docs/01-hypotheses/`.

## Log Handoff

| Tanggal (WIB) | Agent | Ringkasan | File Utama | Langkah Berikutnya |
| --- | --- | --- | --- | --- |
| 2026-12-24 00:52 | Antigravity | Inisialisasi 4 file fondasi proyek (tanpa git commit). | `.gitignore`, `.env.example`, `AGENTS.md`, `docs/00-context/STATUS.md` | Review user, isi `.env`, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 14:59 | Antigravity | Buat `README.md`, rename branch ke `main`, set identitas Git global & remote `origin`, rapikan `STATUS.md` untuk initial commit & push ke `origin/main`. | `README.md`, `docs/00-context/STATUS.md` | Isi `.env` Demo, verifikasi dependensi Python/MT5, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 15:41 | Antigravity | Install dependensi Python 3.14 (`metatrader5==5.0.6231`, `pandas`, `numpy`, `python-dotenv`, `matplotlib`), buat `requirements.txt` & `src/mt5_client.py` (read-only); eksekusi tertunda karena `.env` belum ada di root. | `requirements.txt`, `src/mt5_client.py`, `docs/00-context/STATUS.md` | Tempatkan `.env` di root, jalankan `src/mt5_client.py`, verifikasi hasil & update `STATUS.md`. |
| 2026-12-24 15:55 | Antigravity | Salin `.env.example` ke `.env`, restore template bersih, jalankan Fase 1 `src/mt5_client.py` (Demo `Exness-MT5Trial14` terverifikasi, 10.000 closed bar `M15` & `H1` tersimpan ke `data/`). Tanpa `git commit`. | `src/mt5_client.py`, `requirements.txt`, `docs/00-context/STATUS.md` | Review hasil Fase 1 & commit; lanjut EDA data & hipotesis awal di `docs/01-hypotheses/`. |
| 2026-12-24 16:01 | Antigravity | Checkpoint Fase 1 di-commit & push (`4945113`). Selesaikan Fase 2A EDA (`src/eda.py`, 3 grafik + `eda_summary.json` di `results/`, laporan Obsidian `00-eda-xauusd.md`); Bagian B belum di-commit. | `src/eda.py`, `results/*`, `docs/01-hypotheses/00-eda-xauusd.md`, `docs/00-context/STATUS.md` | Review hasil EDA & commit; lanjut hipotesis #1 dan backtest engine + risk guard. |
| 2026-12-24 16:07 | Antigravity | Checkpoint Fase 2A di-commit & push (`9fc03b2`). Selesaikan Fase 2B (hipotesis v1.0, `risk_manager.py`, `strategy_baseline.py`, `backtest.py` IS-only, `test_backtest.py` 9/9 passed, Baseline v1.0 IS: `+14.58%`, Sharpe `1.936`, Max DD `4.60%`, PF `1.46`). Tanpa `git commit`. | `src/risk_manager.py`, `src/strategy_baseline.py`, `src/backtest.py`, `tests/test_backtest.py`, `docs/01-hypotheses/01-h1-breakout-meta-labeling.md`, `docs/02-backtest-logs/01-baseline-v1-is.md`, `results/baseline_v1_is*`, `docs/00-context/STATUS.md` | Review hasil Fase 2B & commit; lanjut Fase 2C (AI Meta-Labeling IS-only). |
| 2026-12-24 16:14 | Antigravity | Checkpoint Fase 2B di-commit & push (`b0a8d0f`). Sanity check Baseline A lolos 100%, buat `strategy_pullback.py` & `compare_baselines.py`, `pytest` 11/11 passed. Combined 50/50 IS: `+14.29%`, `ShpD252 1.744`, DD_D `3.00%` (korelasi `+0.4063`). Tanpa `git commit`. | `src/strategy_pullback.py`, `src/compare_baselines.py`, `tests/test_backtest.py`, `docs/01-hypotheses/02-h1-pullback-comparison.md`, `docs/02-backtest-logs/02-breakout-vs-pullback-is.md`, `results/baseline_breakout_vs_pullback_is*`, `docs/00-context/STATUS.md` | Review hasil & commit; putuskan A saja vs A+B untuk Fase 2C (AI Meta-Labeling IS-only). |
| 2026-12-24 16:28 | Antigravity | Checkpoint A vs B di-commit & push (`457e8fc`). Install `scikit-learn 1.10.0`, jalankan Friday-flat ablation (`KEEP`: Combined `ShpD252 1.744->2.020`, DD `3.00->2.15%`, `worstR -2.894->-1.061R`) & AI Meta-Labeling Purged WF (`DROP`: `LogReg` & `RF` kalah Log-Loss/Brier dari Dummy dan menurunkan Sharpe OOF). `pytest` 14/14 passed. Tanpa `git commit`. | `requirements.txt`, `src/backtest.py`, `src/meta_labeling.py`, `tests/test_meta_labeling.py`, `results/friday_flat_ablation_is.png`, `results/meta_labeling_wf_is.png`, `results/meta_labeling_and_weekend_is_summary.json`, `docs/01-hypotheses/03-ai-meta-labeling-and-weekend-risk.md`, `docs/02-backtest-logs/03-weekend-risk-and-ai-meta-labeling-is.md`, `docs/00-context/STATUS.md` | Review & commit; putuskan *final freeze* Combined 50/50 + Friday flat sebelum uji OOS tunggal. |
| 2026-12-24 16:36 | Antigravity | Checkpoint pra-OOS di-commit & push (`694b9da`). One-Shot OOS Frozen v1.0 selesai: **`FAIL`** (`-1.46%`, PF `0.897`, `ShpD252 -0.615`, DD `2.41%`, `worstR -1.000R`; B&H `-12.59%`). File core tidak diubah; tanpa `git commit`. | `docs/01-hypotheses/04-v1-freeze-and-oos-criteria.md`, `src/evaluate_oos.py`, `results/v1_oos_evaluation.png`, `results/v1_oos_summary.json`, `docs/02-backtest-logs/04-v1-oos-evaluation.md`, `docs/00-context/STATUS.md` | Review hasil OOS & commit; tarik histori H1 multi-tahun untuk riset v2.0 lintas rezim. |
| 2026-12-24 18:43 | Antigravity | Tutup v1.0 & push (`5553b00`). Temukan akar sensitivitas biaya (SL/TP di-anchor ke `entry_price` tanpa exit slippage → hanya 6 trade `FRIDAY_FLAT` berubah `-$1,35`). Tarik `data/xauusd_h1_multiyear.csv` (`52.977` bar, `2018-01-02` → `2026-12-24 UTC`, `0` gap besar, `21` bar `spread==0`). Tanpa `git commit` Bagian B/C. | `src/mt5_client.py`, `docs/00-context/STATUS.md` | Review & commit; perbaiki model biaya v2.0 & mulai EDA/Walk-Forward lintas rezim `2018–2026`. |
