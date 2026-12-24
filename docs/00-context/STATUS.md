# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 16:28 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Weekend Gap Ablation (`KEEP`) & Fase 2C AI Meta-Labeling (`DROP`) selesai (IS Only) — menunggu review pemilik sebelum `git commit` & keputusan *final freeze* menuju uji OOS tunggal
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
  - `457e8fc` — **checkpoint komparasi Breakout vs Pullback IS**
- `.env` dan `data/` tetap ter-ignore; `scikit-learn 1.10.0` terinstal di `.venv/` & `requirements.txt` diperbarui.
- **Weekend Gap Ablation & Fase 2C AI Meta-Labeling (IS Only, `<= 2026-06-30 23:00 UTC`, OOS TERKUNCI — belum di-commit)**:
  - Hipotesis pre-registered: `docs/01-hypotheses/03-ai-meta-labeling-and-weekend-risk.md`.
  - Opsi `friday_flat_enabled=False` (default) ditambahkan aman di `src/backtest.py`.
  - Pipeline lengkap `src/meta_labeling.py` & unit test baru `tests/test_meta_labeling.py` dibuat.
  - **`pytest -v`**: **`14 passed, 3 warnings in 11.84s`**.
  - **Hasil Weekend Gap Ablation (`Friday flat`: blokir `>= 15:00`, tutup `20:00 UTC`) → `KEEP`**:
    - Combined 50/50 OFF: `+14,29%` | `ShpD252 1,744` | DD `3,00%` | `worstR -2,894R` | `SL_GAP=8`, `TP_GAP=1`
    - Combined 50/50 **ON**: **`+15,09%`** | **`ShpD252 2,020`** (`+0,276`) | DD **`2,15%`** | **`worstR -1,061R`** | **`SL_GAP=2`**, `TP_GAP=0`, `FF=29`
  - **Hasil AI Meta-Labeling (`Purged & Embargoed 48h Expanding WF CV`, pool `301` trade, `201` OOF) → `DROP` (kedua model)**:
    - Dummy: `LL=0,7032`, `Brier=0,2547` | LogReg: `AUC=0,5380`, `LL=0,7282`, `Brier=0,2632` | RF: `AUC=0,4545`, `LL=0,7335`, `Brier=0,2682`.
    - OOF Combined 50/50 Unfiltered: **`+13,33%`**, **`ShpD252 2,247`**, DD `3,17%`, PF `1,538`, Exp `+0,340R`.
    - OOF LogReg Binary `p>=0,40`: `+7,24%`, `ShpD252 1,684`, DD `2,67%`, PF `1,598`, Exp `+0,409R` (soft sizing: `+8,16%`, `ShpD252 1,984`, DD `2,29%`).
    - Cross-check MTM mengonfirmasi Unfiltered (`+12,74%`, `ShpD252 2,457`) tetap mengungguli LogReg Binary (`+7,15%`, `2,006`) & RF Binary (`+2,97%`, `1,013`).
  - Artefak hasil: `results/friday_flat_ablation_is.png`, `results/meta_labeling_wf_is.png`, `results/meta_labeling_and_weekend_is_summary.json`, `docs/02-backtest-logs/03-weekend-risk-and-ai-meta-labeling-is.md`.

### Belum Dimulai / Menunggu
- Review hasil Weekend Gap Ablation & AI Meta-Labeling sebelum `git commit` Bagian B.
- **Keputusan *Final Freeze*** strategi sebelum membuka OOS tunggal: kandidat terkuat saat ini adalah **Combined 50/50 (Breakout A + Pullback B) + `Friday flat-before-close` (tanpa AI Meta-Labeling v1.0)**.
- Evaluasi tunggal **OOS (`>= 2026-07-01 UTC` + embargo `48` bar)** lalu perencanaan forward-test MT5 Demo (Fase 3).

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- **Data OOS (`>= 2026-07-01 UTC`) masih terkunci** dan `data/xauusd_m15.csv` tetap tidak disentuh.
- Warning minor non-blocking: `Timestamp.dayofweek` (pandas 3.1) dan `LogisticRegression(C=...)` (sklearn 1.10 → `alpha=1/C` di 1.14).
- `git commit` Bagian B (`requirements.txt`, `src/backtest.py`, `src/meta_labeling.py`, `tests/test_meta_labeling.py`, `results/friday_flat_ablation_is.png`, `results/meta_labeling_wf_is.png`, `results/meta_labeling_and_weekend_is_summary.json`, `docs/01-hypotheses/03-ai-meta-labeling-and-weekend-risk.md`, `docs/02-backtest-logs/03-weekend-risk-and-ai-meta-labeling-is.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Fase 2C**: Review laporan `03-weekend-risk-and-ai-meta-labeling-is.md`, kedua grafik, dan kode; lalu commit & push bila sudah sesuai.
2. **Final Freeze & Uji OOS Sekali Pakai**: Setelah disetujui pemilik, bekukan konfigurasi **Combined 50/50 (Breakout + Pullback) + `friday_flat_enabled=True`**, lalu buka dan jalankan **1 kali** evaluasi OOS (`>= 2026-07-01 UTC` dengan embargo `48` bar).
3. **Persiapan Forward-Test MT5 Demo (Fase 3)**: Jika hasil OOS konsisten positif dan terkendali, bangun modul eksekusi Demo (*fail-closed* Demo guard, SL wajib saat order, *max daily loss*, *Friday flat*, dan logging ke `docs/03-demo-journal/`).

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
