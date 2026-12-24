# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 16:14 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Sanity check & adu Baseline A (Breakout) vs Baseline B (Pullback) vs Combined 50/50 selesai (IS Only) — menunggu review pemilik sebelum `git commit`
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
  - `b0a8d0f` — **checkpoint Fase 2B** (backtest engine, risk manager, Baseline v1.0 IS)
- `.env` tetap ter-ignore (`.gitignore:2:.env`), `data/` tetap ter-ignore; `src/backtest.py` dan `src/risk_manager.py` tidak diubah.
- **Sanity Check & Adu Baseline A vs B (IS Only, `7.105` bar H1, `<= 2026-06-30 23:00 UTC`, OOS TERKUNCI — belum di-commit)**:
  - **Sanity check Baseline A lolos 100%**: `54` TP reguler tepat `+2,000000R`, `65` SL reguler tepat `-1,000000R`, `sum(pnl) - equity_delta = 0,0`, `avg_win = +2,023R` terkonfirmasi murni dari `1` `TP_GAP` akhir pekan (`+3,2706R`, `2026-02-27 → 2026-03-01`). Ditemukan 3 dari 4 `SL_GAP` juga terjadi saat gap akhir pekan (`-2,894R`, `-2,648R`, `-1,630R`).
  - Hipotesis & modul baru: `docs/01-hypotheses/02-h1-pullback-comparison.md`, `src/strategy_pullback.py`, `src/compare_baselines.py`.
  - Unit test `tests/test_backtest.py`: **`11 passed in 2.48s`** (+ anti look-ahead & blokir *falling knife* untuk Pullback).
  - **Hasil IS**:
    - **Baseline A (Breakout)**: `+14,58%` | `124` trade | WR `44,35%` | PF **`1,460`** | Exp **`+0,307R`** | `ShpH 1,936` | **`ShpD252 1,547`** | DD_H `4,60%` / DD_D `4,27%`
    - **Baseline B (Pullback)**: `+13,80%` | `177` trade | WR `40,68%` | PF `1,301` | Exp `+0,198R` | `ShpH 1,533` | `ShpD252 1,385` | DD_H `4,05%` / DD_D `3,57%`
    - **Combined (50/50)**: **`+14,29%`** | `ShpH 2,052` | **`ShpD252 1,744`** (`ShpDObs 1,939`) | DD_H **`3,32%`** / DD_D **`3,00%`**
    - **Korelasi return harian A vs B**: **`+0,4063`** (`+0,4041` hari aktif; `62` hari entry bersama dari `113` A / `145` B).
    - Buy & Hold (IS): `+19,85%` (`+19,57%` D) | `ShpH 0,706` / `ShpD252 0,615` | DD_H `28,76%` / DD_D `27,34%`.
  - Artefak hasil: `results/baseline_breakout_vs_pullback_is.png`, `results/baseline_breakout_vs_pullback_is_summary.json`, `docs/02-backtest-logs/02-breakout-vs-pullback-is.md`.

### Belum Dimulai / Menunggu
- Review hasil perbandingan Breakout vs Pullback & Combined 50/50 sebelum `git commit` Bagian B.
- Keputusan arah Fase 2C: fokus Meta-Labeling pada Baseline A saja atau portofolio A + B (`301` trade gabungan di IS), plus opsi uji *Friday flat-before-close* (IS only).
- Evaluasi tunggal **OOS (`>= 2026-07-01 UTC` + embargo `48` bar)** setelah strategi & Lapis 2 final dibekukan.

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- **Data OOS (`>= 2026-07-01 UTC`) masih terkunci** dan `data/xauusd_m15.csv` tetap tidak disentuh.
- `git commit` untuk Bagian B (`src/strategy_pullback.py`, `src/compare_baselines.py`, `tests/test_backtest.py`, `results/baseline_breakout_vs_pullback_is*`, `docs/01-hypotheses/02-h1-pullback-comparison.md`, `docs/02-backtest-logs/02-breakout-vs-pullback-is.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Perbandingan A vs B**: Review log `02-breakout-vs-pullback-is.md`, grafik, dan kode `strategy_pullback.py` / `compare_baselines.py`, lalu commit & push bila sudah sesuai.
2. **Uji Manajemen Risiko Gap Akhir Pekan (opsional, IS only)**: Cek dampak *Friday flat-before-close* terhadap `SL_GAP`/`TP_GAP` akhir pekan tanpa mengubah strategi inti.
3. **Fase 2C — AI Meta-Labeling (IS Only)**: Latih model meta dengan *triple-barrier labels* & *Purged Walk-Forward CV* di dalam IS (pertimbangkan gabungan A + B untuk sampel lebih kaya).
4. **Final Freeze & Uji OOS Sekali Pakai**: Bekukan parameter + threshold final sebelum membuka OOS (`>= 2026-07-01 UTC`, embargo `48` bar).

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
