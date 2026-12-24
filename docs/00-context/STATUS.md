# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 19:14 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Fase 3B selesai (`V2-A H4` & `V2-B D1` positif lintas 6 tahun IS v2.0 `2018–2023`, `22/22` unit test, Holdout `>= 2024` terkunci) — menunggu review sebelum `git commit` & lanjut Fase 3C
- **Mode trading default**: `DEMO`
- **Instrumen target**: `XAUUSDm` (Exness via MetaTrader 5, Windows)

## Ringkasan Progres

### Selesai
- Struktur folder proyek tersedia (`src/`, `tests/`, `data/`, `results/`, `docs/00-context/`, `docs/01-hypotheses/`, `docs/02-backtest-logs/`, `docs/03-demo-journal/`).
- Virtual environment `.venv/` menggunakan **Python 3.14.8**.
- Commit riwayat di `origin/main`:
  - `72dd1e8` — inisialisasi fondasi workspace
  - `4945113` — read-only MT5 Demo client & historical fetcher
  - `9fc03b2` — checkpoint Fase 2A (EDA `XAUUSDm`)
  - `b0a8d0f` — checkpoint Fase 2B (backtest engine, risk manager, Baseline v1.0 IS)
  - `457e8fc` — checkpoint komparasi Breakout vs Pullback IS
  - `694b9da` — checkpoint pra-OOS Fase 2C
  - `5553b00` — penutupan v1.0 (`FAIL / Do Not Deploy`) & update `README.md`
  - `a30e94e` — checkpoint fetcher H1 multi-tahun (`2018–2026`, `52.977` bar)
  - `d94916f` — **checkpoint Fase 3A** (model biaya realistis v2.0 & diagnostik 6 tahun H1 IS)
- **Fase 3B — Resampler Kausal, Trailing/Channel Exit, & Evaluasi `H4`/`D1` (IS v2.0 `2018–2023`, Holdout `>= 2024` TERKUNCI — belum di-commit)**:
  - `src/data_utils.py` dibuat (`resample_ohlcv_causal` untuk `'4h'` & `'1D'`, **`spread=first`**, `d1_session_offset_hours=2` NY-rollover agar `310` stub candle Minggu malam tergabung ke Senin).
  - `src/backtest.py` diperluas secara *backward-compatible*: `tp_price=None` (*uncapped*), Chandelier ATR `trailing_atr_mult` (ratchet kausal `extreme_price` pasca-exit bar), kolom `trail_stop_long`/`trail_stop_short`, label `TRAIL_SL`/`TRAIL_GAP`, serta metrik `gross_pnl_money`, `net_pnl_money`, `avg_hold_days`, `median_r`, `p90_r`, `max_r`, `worst_r`.
  - **`pytest -v`**: **`22 passed in 6.31s`** (`0` warning; seluruh 18 test lama + 4 test baru).
  - Hipotesis pre-registered & kode: `docs/01-hypotheses/06-v2-higher-tf-trend-following.md`, `src/strategy_trend_v2.py`, `src/evaluate_v2_is.py`.
  - **Hasil IS v2.0 (`2018–2023`, `slip=50 pts/sisi`, `max_spr/ATR=0,15`, `H4 FF=OFF`)**:
    - **V2-A (`H4` Chandelier)**: Gross `+$1.834,86`, Cost `$263,58`, Net **`+$1.571,28` (`+15,71%`)**, CAGR `+2,47%`, `ShpD +0,605`, DD `7,96%`, `237` trade, WR `34,6%`, PF **`1,298`**, Exp **`+0,138R`**, `maxR +12,219R`, `worstR -1,015R`, hold `3,5d`, `spr/ATR 0,0335`.
    - **V2-B (`D1` Turtle S1)**: Gross `+$401,92`, Cost `$16,95`, Net **`+$384,97` (`+3,85%`)**, CAGR `+0,63%`, `ShpD +0,366`, DD **`2,38%`**, `41` trade\* (`skipped_min_lot=36`), WR `36,6%`, PF **`1,549`**, Exp **`+0,168R`**, `maxR +5,010R`, `worstR -1,005R`, hold `22,1d`, `spr/ATR 0,0126`.
    - **Combined 50/50**: Gross `+$2.236,78`, Cost **`$280,52`** (**14,5× lebih rendah** dari H1 `$4.065`!), Net **`+$1.956,25` (`+9,74%`)**, `ShpD +0,623` (vs B&H `+0,597`), DD **`4,53%`** (vs B&H `21,34%`), PF **`1,327`**, Exp **`+0,142R`**, korelasi `+0,3637`.
    - **4/6 tahun positif** (`2018: +0,38%`, `2019: +3,17%`, `2020: +5,20%`, `2023: +2,70%`; choppy `2021: -1,48%`, `2022: -0,62%`).
    - **Stres slippage (`0 / 50 / 100 / 150 pts/sisi`)**: `+10,19%` / `+9,74%` / `+9,38%` / **`+9,13%`** (`PF 1,346 → 1,302`).
    - **Asimetri Long vs Short (pooled)**: `LONG` **`+$1.922,64` (`PF 1,564`, `+0,254R`)** vs `SHORT` `+$33,61` (`PF 1,013`, `+0,001R`; H4 Short masih `PF 1,088`).
    - **`H4 Friday flat = ON`**: merusak *edge* (`+15,71% → +3,42%`, `ShpD 0,605 → 0,177`) — **wajib `OFF`** untuk `H4`/`D1`.
  - Artefak hasil: `results/v2_higher_tf_is.png`, `results/v2_higher_tf_is.json`, `docs/02-backtest-logs/06-v2-higher-tf-is.md`.

### Belum Dimulai / Menunggu
- Review hasil Fase 3B sebelum `git commit` Bagian B/C.
- **Fase 3C (Penyempurnaan Terarah di IS `2018–2023`)**: cek efek `skipped_min_lot=36` pada `V2-B (D1)` (profil Cent / risiko `1,0%`), uji filter rezim sederhana (untuk tahun sideways `2021–2022`), uji asimetri risiko *Long/Short*, dan siapkan *freeze* akhir sebelum membuka **Holdout v2.0 (`>= 2024-01-01 UTC`)**.

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- **Perhatian ukuran lot `V2-B (D1)`**: pada modal `$10.000` Standard USD (`0,5%` = `$50`), `36` sinyal `D1` terlewat karena `2,0 × ATR(D1) > $50/oz` (terutama 2020). Gunakan profil Standard Cent (`XAUUSDc`) atau risiko `1,0%` saat mengevaluasi `V2-B` murni di Fase 3C.
- **Holdout v2.0 (`>= 2024-01-01 UTC`) tetap terkunci rapat.**
- `git commit` Bagian B/C (`src/data_utils.py`, `src/backtest.py`, `src/strategy_trend_v2.py`, `src/evaluate_v2_is.py`, `tests/test_backtest.py`, `results/v2_higher_tf_is.*`, `docs/01-hypotheses/06-v2-higher-tf-trend-following.md`, `docs/02-backtest-logs/06-v2-higher-tf-is.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Fase 3B**: Review laporan `06-v2-higher-tf-is.md`, grafik `v2_higher_tf_is.png`, dan kode baru, lalu commit & push.
2. **Fase 3C (IS v2.0 `2018–2023`)**: Evaluasi `V2-B (D1)` tanpa halangan `min_lot`, bandingkan `risk 0,5% vs 1,0%` (DD saat ini hanya `4,53%`), uji asimetri bobot *Long/Short* & filter rezim tren/volatilitas sederhana (tanpa *grid search*).
3. **Final Freeze v2.0 & Holdout (`2024–2026`, embargo `48` bar)**: Bekukan kandidat terbaik untuk satu kali evaluasi Holdout sebelum masuk *forward test* MT5 Demo.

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
| 2026-12-24 18:59 | Antigravity | Checkpoint fetcher multi-tahun (`a30e94e`). Upgrade `backtest.py` (sanitasi spread kausal, `max_spread_atr_ratio`, slippage/komisi langsung ke PnL; `pytest` 18/18 passed, 0 warning). Diagnostik 6 tahun IS v2.0 (`2018–2023`, Holdout `>=2024` terkunci): Combined 50/50 `-22,87%` OFF / `-23,46%` ON (88,7% rugi dari biaya, edge kotor H1 ≈ 0R). Tanpa `git commit`. | `src/backtest.py`, `src/diagnose_v2_is.py`, `tests/test_backtest.py`, `docs/01-hypotheses/05-v2-multiyear-protocol.md`, `docs/02-backtest-logs/05-v2-is-baseline-diagnostics.md`, `results/v2_is_regime_diagnostics.*`, `docs/00-context/STATUS.md` | Review & commit Fase 3A; pivot ke strategi *low-turnover* timeframe **`H4`/`D1`** di IS `2018–2023`. |
| 2026-12-24 19:14 | Antigravity | Checkpoint Fase 3A (`d94916f`). Buat `data_utils.py` (`spread=first`, `D1` NY-aligned `+2h`), perluas `backtest.py` (`tp_price=None`, Chandelier ATR & channel ratchet), `pytest` `22/22` passed (0 warning). Fase 3B IS `2018–2023`: **Combined 50/50 (`V2-A H4` + `V2-B D1`) `+9,74%`, `ShpD +0,623`, DD `4,53%`, PF `1,327`, Cost `$280,52`** (`14,5×` < H1!). Tanpa `git commit`. | `src/data_utils.py`, `src/backtest.py`, `src/strategy_trend_v2.py`, `src/evaluate_v2_is.py`, `tests/test_backtest.py`, `results/v2_higher_tf_is.*`, `docs/01-hypotheses/06-v2-higher-tf-trend-following.md`, `docs/02-backtest-logs/06-v2-higher-tf-is.md`, `docs/00-context/STATUS.md` | Review & commit Fase 3B; lanjut Fase 3C (atasi `min_lot=36` di `D1`, evaluasi filter rezim / asimetri *Long/Short*). |
