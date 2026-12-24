# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 16:07 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Fase 2B selesai (Hipotesis v1.0, Risk Manager, Backtest Engine IS-only, & 9/9 unit test) — menunggu review pemilik sebelum `git commit`
- **Mode trading default**: `DEMO`
- **Instrumen target**: `XAUUSDm` (Exness via MetaTrader 5, Windows)

## Ringkasan Progres

### Selesai
- Struktur folder proyek tersedia (`src/`, `tests/`, `data/`, `results/`, `docs/00-context/`, `docs/01-hypotheses/`, `docs/02-backtest-logs/`, `docs/03-demo-journal/`).
- Virtual environment `.venv/` menggunakan **Python 3.14.8**.
- Commit riwayat di `origin/main`:
  - `72dd1e8` — inisialisasi fondasi workspace
  - `4945113` — read-only MT5 Demo client & historical fetcher
  - `9fc03b2` — **checkpoint Fase 2A (EDA `XAUUSDm`)**
- `.env` tetap ter-ignore (`.gitignore:2:.env`), template `.env.example` bersih; `data/xauusd_h1.csv` & `data/xauusd_m15.csv` tersimpan lokal (ter-ignore Git).
- **Fase 2B selesai (belum di-commit)**:
  - `pytest-9.2.0` diinstal di `.venv/` & `requirements.txt` diperbarui.
  - Dokumen hipotesis *pre-registered*: `docs/01-hypotheses/01-h1-breakout-meta-labeling.md` (H1 only, bebas M15, rencana Lapis 2 AI Meta-Labeling Fase 2C).
  - Modul inti dibuat:
    - `src/risk_manager.py` — lot sizing dinamis berbasis spesifikasi simbol (kompatibel Standard USD `XAUUSDm` & Standard Cent `XAUUSDc`, *floor rounding*) + `DailyLossGuard` (`max_daily_loss = 2.0%`).
    - `src/strategy_baseline.py` — `EMA(50/200)` + `Donchian(20, shift(1))` kausal, sesi `07:00–16:00 UTC`, blokir rollover `19:00–22:00 UTC`, spread `<= 300 pts`, SL/TP berbasis `ATR(14)`.
    - `src/backtest.py` — engine event-driven (signal close `t` → open `t+1`), spread aktual per bar + `extra_cost_points=100`, intra-bar SL-first konservatif, perbandingan Buy & Hold, dan **kunci keras IS (`<= 2026-06-30 23:00 UTC`)**.
  - Unit test: `tests/test_backtest.py` → **`9 passed in 2.94s`** (anti look-ahead, eksekusi `t+1` & biaya, lot USD/Cent, SL-first Long/Short, *max daily loss*, rollover/spread filter, dan hard IS cutoff).
  - **Hasil Backtest Baseline v1.0 (In-Sample Only, `7.105` bar H1, `2025-04-16` → `2026-06-30 UTC`, OOS TERKUNCI)**:
    - Total Return: **`+14,58%`** (`$10.000,00 → $11.458,08`) | CAGR: `+11,96%`
    - Sharpe Ratio: **`1,936`** | Max Drawdown: **`4,60%`**
    - Trades: `124` (`75` Long, `49` Short) | Win Rate: `44,35%` | PF: **`1,460`** | Expectancy: **`+0,307R`**
    - Total biaya: `$77,74` (rata-rata spread entry `189,9 pts` + buffer `100 pts`) | Daily breaker trips: `0`
    - Buy & Hold (IS): `+19,85%` | CAGR `+16,21%` | Sharpe `0,706` | Max DD `28,76%`
  - Artefak hasil: `results/baseline_v1_is.png`, `results/baseline_v1_is_summary.json`, dan log `docs/02-backtest-logs/01-baseline-v1-is.md`.

### Belum Dimulai / Menunggu
- Review hasil Fase 2B (kode, unit test, log backtest, grafik) sebelum `git commit`.
- Fase 2C: Pembangunan **Lapis 2 (AI Meta-Labeling)** dengan triple-barrier labeling & *Purged Walk-Forward CV* **hanya di dalam IS**.
- Evaluasi tunggal **OOS (`>= 2026-07-01 UTC` + embargo `48` bar)** setelah Baseline + Meta-Labeling dibekukan.

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- **Data OOS (`>= 2026-07-01 UTC`) masih terkunci** dan belum pernah dievaluasi.
- `data/xauusd_m15.csv` tetap tidak disentuh (100% berada di dalam OOS H1).
- `git commit` untuk Bagian B (`requirements.txt`, `src/risk_manager.py`, `src/strategy_baseline.py`, `src/backtest.py`, `tests/test_backtest.py`, `results/baseline_v1_is*`, `docs/01-hypotheses/01-h1-breakout-meta-labeling.md`, `docs/02-backtest-logs/01-baseline-v1-is.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Fase 2B**: Review kode, unit test, log `01-baseline-v1-is.md`, dan grafik `baseline_v1_is.png`, lalu commit & push bila sudah sesuai.
2. **Fase 2C — AI Meta-Labeling (IS Only)**: Bangun dataset fitur kausal + *triple-barrier labels* dari sinyal Lapis 1 di IS, latih model meta terregularisasi dengan *Purged Walk-Forward CV* untuk memfilter *false breakout* (khususnya periode *chop* Mei–Agu 2025 & Apr–Jun 2026), lalu bandingkan hasil IS vs Baseline v1.0.
3. **Final Freeze & Uji OOS Sekali Pakai**: Bekukan parameter + threshold final sebelum membuka periode OOS (`>= 2026-07-01 UTC` dengan embargo `48` bar).

## Log Handoff

| Tanggal (WIB) | Agent | Ringkasan | File Utama | Langkah Berikutnya |
| --- | --- | --- | --- | --- |
| 2026-12-24 00:52 | Antigravity | Inisialisasi 4 file fondasi proyek (tanpa git commit). | `.gitignore`, `.env.example`, `AGENTS.md`, `docs/00-context/STATUS.md` | Review user, isi `.env`, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 14:59 | Antigravity | Buat `README.md`, rename branch ke `main`, set identitas Git global & remote `origin`, rapikan `STATUS.md` untuk initial commit & push ke `origin/main`. | `README.md`, `docs/00-context/STATUS.md` | Isi `.env` Demo, verifikasi dependensi Python/MT5, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 15:41 | Antigravity | Install dependensi Python 3.14 (`metatrader5==5.0.6231`, `pandas`, `numpy`, `python-dotenv`, `matplotlib`), buat `requirements.txt` & `src/mt5_client.py` (read-only); eksekusi tertunda karena `.env` belum ada di root. | `requirements.txt`, `src/mt5_client.py`, `docs/00-context/STATUS.md` | Tempatkan `.env` di root, jalankan `src/mt5_client.py`, verifikasi hasil & update `STATUS.md`. |
| 2026-12-24 15:55 | Antigravity | Salin `.env.example` ke `.env`, restore template bersih, jalankan Fase 1 `src/mt5_client.py` (Demo `Exness-MT5Trial14` terverifikasi, 10.000 closed bar `M15` & `H1` tersimpan ke `data/`). Tanpa `git commit`. | `src/mt5_client.py`, `requirements.txt`, `docs/00-context/STATUS.md` | Review hasil Fase 1 & commit; lanjut EDA data & hipotesis awal di `docs/01-hypotheses/`. |
| 2026-12-24 16:01 | Antigravity | Checkpoint Fase 1 di-commit & push (`4945113`). Selesaikan Fase 2A EDA (`src/eda.py`, 3 grafik + `eda_summary.json` di `results/`, laporan Obsidian `00-eda-xauusd.md`); Bagian B belum di-commit. | `src/eda.py`, `results/*`, `docs/01-hypotheses/00-eda-xauusd.md`, `docs/00-context/STATUS.md` | Review hasil EDA & commit; lanjut hipotesis #1 dan backtest engine + risk guard. |
| 2026-12-24 16:07 | Antigravity | Checkpoint Fase 2A di-commit & push (`9fc03b2`). Selesaikan Fase 2B (hipotesis v1.0, `risk_manager.py`, `strategy_baseline.py`, `backtest.py` IS-only, `test_backtest.py` 9/9 passed, Baseline v1.0 IS: `+14.58%`, Sharpe `1.936`, Max DD `4.60%`, PF `1.46`). Tanpa `git commit`. | `src/risk_manager.py`, `src/strategy_baseline.py`, `src/backtest.py`, `tests/test_backtest.py`, `docs/01-hypotheses/01-h1-breakout-meta-labeling.md`, `docs/02-backtest-logs/01-baseline-v1-is.md`, `results/baseline_v1_is*`, `docs/00-context/STATUS.md` | Review hasil Fase 2B & commit; lanjut Fase 2C (AI Meta-Labeling IS-only). |
