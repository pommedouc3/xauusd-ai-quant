# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 18:59 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Fase 3A selesai (Engine biaya realistis v2.0, `18/18` test, & diagnostik 6 tahun IS v2.0 `2018–2023`) — menunggu review sebelum `git commit` & pivot timeframe/strategi v2.0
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
  - `a30e94e` — **checkpoint fetcher H1 multi-tahun (`2018–2026`, `52.977` bar)**
- **Fase 3A — Engine v2.0 & Diagnostik IS v2.0 (`2018–2023`, Holdout `>= 2024` TERKUNCI — belum di-commit)**:
  - `src/backtest.py` di-upgrade secara *backward-compatible*: `sanitize_spread_causal()`, `max_spread_atr_ratio`, `slippage_points` (dipotong langsung dari PnL dengan SL/TP di-anchor ke harga *pre-slippage*), `commission_per_lot`, helper `_close_position()`, `load_h1_multiyear_in_sample()` (`<= 2023-12-31 23:00 UTC`), serta perbaikan warning `day_of_week`.
  - **`pytest -v`**: **`18 passed in 6.27s`** (`0` warning; seluruh 14 test v1.0 lolos tanpa diubah + 4 test baru v2.0).
  - Protokol v2.0: `docs/01-hypotheses/05-v2-multiyear-protocol.md`.
  - Diagnostik 6 tahun (`src/diagnose_v2_is.py`, `35.322` bar H1 `2018-01-02` → `2023-12-29 UTC`, `slip=50 pts/sisi`, `max_spr/ATR=0,15`):
    - **Combined 50/50 OFF**: **`-22,87%`**, `ShpD -0,583`, DD `28,05%`, `1.811` trade, WR `31,8%`, PF `0,902`, Exp `-0,058R`, `SLg=4`, `TPg=11`, `worstR -1,621R`, `cost$=$4.065,18` (`slip$=$1.135,50`).
    - **Combined 50/50 ON (`Friday flat`)**: **`-23,46%`**, `ShpD -0,631`, DD `28,67%`, `1.775` trade, WR `33,0%`, PF `0,894`, Exp `-0,062R`, **`SLg=0`**, `TPg=4`, **`worstR -1,045R`**.
    - **Temuan kunci**: Net PnL gabungan `A+B` = `-$4.581,28` sementara total biaya = `$4.065,18` (`88,7%` rugi akibat biaya; edge kotor H1 ≈ `0,00R`!). Tidak ada asimetri *Long* vs *Short* (`-0,061R` vs `-0,054R`). Hanya `2022–2023` yang sedikit positif; `2018–2021` semuanya negatif.
    - **Uji stres slippage 100% responsif**: `0 / 50 / 100 / 150 pts/sisi` → `-17,61%` / `-23,46%` / `-28,29%` / `-32,36%` (`slip$ = $0 / $1.166 / $2.253 / $3.261`).
    - Buy & Hold `2018–2023`: `+56,25%` D (`+57,48%` H), `ShpD +0,531`, Max DD `21,36%`.
  - Artefak hasil: `results/v2_is_regime_diagnostics.png`, `results/v2_is_regime_diagnostics.json`, `docs/02-backtest-logs/05-v2-is-baseline-diagnostics.md`.

### Belum Dimulai / Menunggu
- Review hasil Fase 3A sebelum `git commit` Bagian B/C.
- **Fase 3B (Hipotesis & Eksperimen v2.0 di IS `2018–2023`)**: pindah ke timeframe lebih tinggi (**`H4` / `D1`** hasil resample kausal dari `xauusd_h1_multiyear.csv`) dengan strategi *low-turnover trend-following / breakout* (`trailing stop` / tanpa TP ketat `3 ATR`) untuk menekan rasio biaya terhadap ATR.

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- **Holdout v2.0 (`>= 2024-01-01 UTC`) tetap terkunci rapat** (dan catat bahwa sebagian `2025–2026` pernah terlihat di v1.0, sehingga validasi murni akhir tetap di MT5 Demo Forward Test).
- **Kesimpulan tegas**: keluarga strategi H1 `1,5/3,0 ATR` (`~300` trade/tahun) **gagal** secara struktural di 6 tahun segar `2018–2023` — jangan di-tuning di H1 lagi; lakukan pivot arsitektur ke timeframe lebih tinggi (`H4`/`D1`) dan *trend-following* ber-turnover rendah.
- `git commit` Bagian B/C (`src/backtest.py`, `src/diagnose_v2_is.py`, `tests/test_backtest.py`, `results/v2_is_regime_diagnostics.*`, `docs/01-hypotheses/05-v2-multiyear-protocol.md`, `docs/02-backtest-logs/05-v2-is-baseline-diagnostics.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Fase 3A**: Review upgrade `backtest.py`, `18/18` unit test, laporan `05-v2-is-baseline-diagnostics.md`, dan grafik; lalu commit & push.
2. **Fase 3B — Riset Strategi Low-Turnover `H4` / `D1` (IS v2.0 `2018–2023`)**: Pre-register hipotesis `H4`/`D1` (*Donchian + ATR trailing stop* atau *Time-Series Momentum / volatility targeting*) dan uji dengan engine biaya realistis v2.0 (`slip=50 pts/sisi`).
3. **Evaluasi Lapis 2 & Rolling Walk-Forward**: Uji ulang *regime filter* / *AI Meta-Labeling* hanya bila baseline `H4`/`D1` menunjukkan *edge* bersih positif lintas rezim di `2018–2023`.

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
