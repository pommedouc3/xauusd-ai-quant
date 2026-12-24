# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 16:36 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Evaluasi *One-Shot OOS* Frozen v1.0 selesai → **`FAIL` (3/5 kriteria gagal, JANGAN deploy v1.0)** — menunggu review pemilik sebelum `git commit` & keputusan riset v2.0 multi-tahun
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
  - `694b9da` — **checkpoint pra-OOS Fase 2C (bukti freeze sebelum OOS dibuka)**
- `.env` dan `data/` tetap ter-ignore; file inti (`strategy_baseline.py`, `strategy_pullback.py`, `risk_manager.py`, `backtest.py`) **tidak diubah** saat maupun sesudah OOS.
- **Evaluasi *One-Shot Out-of-Sample* Frozen v1.0 (`2026-07-03 02:00` → `2026-12-24 07:00 UTC`, `2.847` bar pasca-embargo `48` bar — belum di-commit)**:
  - Dokumen freeze pra-OOS: `docs/01-hypotheses/04-v1-freeze-and-oos-criteria.md`.
  - Evaluator ber-gate: `src/evaluate_oos.py --confirm-unlock-oos`.
  - **Hasil Utama Combined 50/50 (`Friday flat = ON`, `+100 pts`) → `FAIL`:**
    - Total Return: **`-1,46%`** (`FAIL`, syarat `> 0%`) | CAGR: `-3,05%`
    - Profit Factor (A+B): **`0,897`** (`FAIL`, syarat `>= 1,15`) | `121` trade (`L=39`, `S=82`), WR `33,88%`, Exp `+0,003R`
    - `Sharpe Daily √252`: **`-0,615`** (`FAIL`, syarat `>= 0,80`) | `ShpH = -0,703`
    - Max DD Harian: **`2,41%`** (`PASS`, syarat `<= 8,0%`) | `DD_H = 2,58%`
    - Worst Single-Trade R: **`-1,000R`** (`PASS`, syarat `>= -1,50R`) | `SL_GAP=0`, `TP_GAP=0`, `FF=6`
    - Pembanding Buy & Hold OOS: **`-12,59%`** (`-12,41%` D), `ShpD252 = -0,869`, Max DD `26,44%` (`24,35%` D).
    - Korelasi harian OOS A vs B: **`+0,4388`** (konsisten dengan IS `+0,4063`).
  - **Diagnostik transparan**:
    - Sensitivitas biaya `extra = 0, 100, 200, 300 pts`: `-1,46%`, `-1,46%`, `-1,47%`, `-1,47%` (kegagalan **bukan** karena biaya transaksi).
    - Pembanding `Friday flat = OFF`: `+0,50%`, `ShpD252 = +0,220`, `PF = 1,032`, `DD = 2,06%`, `SL_GAP=0` — **masih `FAIL`** terhadap ambang `PF >= 1,15` & `Sharpe >= 0,80`.
  - Artefak hasil: `results/v1_oos_evaluation.png`, `results/v1_oos_summary.json`, `docs/02-backtest-logs/04-v1-oos-evaluation.md`.

### Belum Dimulai / Menunggu
- Review hasil evaluasi One-Shot OOS sebelum `git commit` Bagian B.
- Pengambilan histori `XAUUSDm` H1 multi-tahun (`5–10` tahun jika tersedia di Exness MT5) untuk siklus riset v2.0 lintas rezim.

## Blocker & Catatan Teknis
- **Keputusan deployment**: v1.0 **`FAIL`** pada evaluasi One-Shot OOS — **jangan** dilanjutkan ke eksekusi forward-test sebagai strategi tervalidasi.
- **Integritas data**: Rentang `2026-07-01` → `2026-12-24 UTC` kini berstatus **sudah dilihat/terpakai**; dilarang melakukan *re-tuning* parameter v1.0 pada rentang ini.
- `git commit` Bagian B (`docs/01-hypotheses/04-v1-freeze-and-oos-criteria.md`, `src/evaluate_oos.py`, `results/v1_oos_evaluation.png`, `results/v1_oos_summary.json`, `docs/02-backtest-logs/04-v1-oos-evaluation.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Hasil OOS v1.0**: Simpan hasil `FAIL` secara jujur ke repositori Git sebagai catatan riset yang utuh.
2. **Perpanjang Data Historis `XAUUSDm` (v2.0)**: Cek batas histori maksimum `H1` (dan `M15` bila perlu) di Exness MT5 (`copy_rates_range`) untuk memperoleh `5–10` tahun data lintas berbagai rezim pasar (sideways, COVID, kenaikan suku bunga, reli 2024–2025, koreksi 2026).
3. **Riset v2.0 Berbasis *Rolling Walk-Forward***: Rancang hipotesis baru (mis. filter rezim tren/volatilitas jangka panjang, strategi *mean-reversion/range* atau horizon lebih tinggi, serta uji ulang *Friday flat* pada ratusan akhir pekan) dan uji ulang AI Meta-Labeling hanya bila sampel trade sudah `>= 1.000`.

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
