# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 23:58 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: **One-Shot Holdout v2.0 SELESAI — `PASS (5/5)`** (`Frozen v2.0` commit `4b57366`, `25/25` unit test, core beku) — menunggu review sebelum `git commit` & masuk **Fase 4 (MT5 Demo Forward Test / Shadow Desk)**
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
  - `58e9360` — **checkpoint Fase 3B** (resampler kausal `H4`/`D1`, trailing stop engine, hasil IS v2.0 trend-following)
  - `4b57366` — **checkpoint Fase 3C / Pre-Holdout Freeze** (sizing `D1`, asimetri `1,0L/0,5S`, purged WF regime/AI v2.0 IS)
- **Final Freeze v2.0 & One-Shot Holdout (`2024-01-05` → `2026-12-24 UTC`, belum di-commit)**:
  - Pre-registration: `docs/01-hypotheses/08-v2-freeze-and-holdout-criteria.md`. Evaluator fail-closed: `src/evaluate_v2_holdout.py` (`GATE_EXIT_CODE=2` tanpa `--confirm-unlock-holdout`). File inti (`data_utils.py`, `backtest.py`, `risk_manager.py`, `strategy_trend_v2.py`) **tidak disentuh**.
  - **`pytest -v`**: **`25 passed in 5,90s`** (`0` warning).
  - **Papan Skor `Frozen v2.0` (`Combined 50/50 Asym 1,0L/0,5S`, `$50k @ 0,5%`, `slip=50 pts/sisi`, `FF=OFF`) — `PASS (5/5)`**:
    - Total Return: **`+9,62%`** (`CAGR +3,14%`) `> 0,0%` ✅
    - Profit Factor (w): **`1,906`** (`Sym PF 1,597`) `>= 1,15` ✅
    - `Sharpe Daily √252`: **`1,267`** (`Sym MTM 0,930`, `B&H 0,982`) `>= 0,50` ✅
    - Max DD Harian: **`1,70%`** (`B&H 34,66%`) `<= 10,0%` ✅
    - Worst Single-Trade R (raw): **`-1,007R`** (`SL_GAP=0`, `TRAIL_GAP=1`, `daily_breaker=0`) `>= -2,00R` ✅
  - **Pembanding & Breakdown**:
    - `143` trade (`H4=120`, `D1=23`, `skip=6`), WR `44,8%`, Gross `+$9.363,26`, Cost **`$212,21`** (`2,27%` dari gross!), Net `+$9.151,06`, `corr +0,3934`, replay vs MTM `Sym` diff `+0,37 pp` (`+8,46%` vs `+8,09%`).
    - `LONG`: `90` tr, WR `53,3%`, PF `2,530`, `+0,504R` | `SHORT`: `53` tr, WR `30,2%`, PF `0,681`, `-0,205R` raw (`0,5×` menekan rugi, tetapi membantu di `2026`).
    - Per tahun: **`2024 +2,04%`** (`B&H +28,30%`), **`2025 +6,35%`** (`B&H +62,52%`), **`2026 +1,12%`** (`Sym +1,84%`, `B&H -15,81%`), **`H2-2026 +0,28%`** (`PF 1,136`, `DD 0,69%`, `B&H -9,54%`).
    - **Stres slippage (`0/50/100/150 pts/sisi`)**: `+9,69% / +9,62% / +9,55% / +9,48%` (`PF 1,917 → 1,884`).
    - **Dampak modal kecil `$10k @ 0,5%`**: `+3,61%` karena **`skip=232` (`H4=129`, `D1=103`)** saat harga emas `$1.984–$5.595/oz`.
    - **Modal `XAUUSDc` aktual Holdout (`0,5%` risk, `P95/Max`)**: `H4` **`$218/$721`**, `D1` **`$645/$911`** (`P90 = $463`).
  - Artefak: `results/v2_holdout_evaluation.png`, `results/v2_holdout_summary.json`, `docs/02-backtest-logs/08-v2-holdout-evaluation.md`.

### Belum Dimulai / Menunggu
- Review & `git commit` hasil Holdout v2.0 + update `README.md`.
- **Fase 4 — MT5 Demo Forward Test (Shadow Desk)** pada `TRADING_MODE=DEMO` (mencatat *swap overnight*, *spread*/komisi riil, dan *slippage* selama `1–3` bulan sebelum evaluasi modal Cent riil).

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- **Catatan kejujuran Holdout**: `2024–2025` adalah *secular bull run* historis (`+28,3%`, `+62,5%`) dan `2025-04 → 2026-12` pernah terobservasi pada v1.0 (`H1`). Jangan mengandalkan `ShpD 1,27` sebagai ekspektasi permanen; wajib uji di MT5 Demo Forward Test (termasuk biaya **swap overnight** karena rata-rata hold `6,7` hari!).
- **Modal riil `XAUUSDc` di harga `$5.000+/oz`**: `$500` Cent hanya menutup `~P90` risiko `D1` (`$463`); `$700–$1.000` Cent dibutuhkan untuk `skip ≈ 0` di `D1` pada risiko `0,5%`, atau jalankan `V2-A (H4)` solo untuk modal lebih kecil.
- `git commit` hasil Holdout v2.0 (`docs/01-hypotheses/08-v2-freeze-and-holdout-criteria.md`, `src/evaluate_v2_holdout.py`, `results/v2_holdout_evaluation.png`, `results/v2_holdout_summary.json`, `docs/02-backtest-logs/08-v2-holdout-evaluation.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Holdout v2.0** (plus perbarui `README.md` agar merangkum pencapaian v2.0 `PASS`).
2. **Desain Fase 4 — MT5 Demo Forward Test (Shadow Desk)**: bangun runner `TRADING_MODE=DEMO` fail-closed untuk `Frozen v2.0` (`H4` + `D1`, SL wajib sejak entry, trailing stop otomatis, *daily loss limit*, anti-duplicate order, pencatatan *swap* & *slippage* riil di `docs/03-demo-journal/`).
3. **Evaluasi Forward Test (`1–3` bulan)** sebelum mempertimbangkan deployment modal kecil Real Standard Cent (`XAUUSDc`).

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
| 2026-12-24 20:51 | Antigravity | Checkpoint Fase 3B (`58e9360`). Fase 3C IS `2018–2023` (Holdout `>=2024` terkunci, `pytest` `25/25` passed, 0 warning): buka `min_lot` `D1` (`+3,85% → +1,64%`, `PF 1,549 → 1,147`), modal `XAUUSDc` aman `$250–$500`; `Asymmetric 1,0L/0,5S` **`KEEP`** (`ShpD 0,493→0,556`, `DD 4,64→4,58%`, `Cal 0,308→0,323`); `Rule-Based ADX/ER` **`DROP`** (`ShpD 0,039→-0,184`); `AI Soft-Sizing v2.0` **`DROP`** (`AUC 0,4313`, `LL 0,6909` vs Dummy `0,6458`). Tanpa `git commit`. | `docs/01-hypotheses/07-v2-sizing-and-regime-filter.md`, `src/regime_v2.py`, `src/evaluate_v2_phase3c.py`, `tests/test_regime_v2.py`, `results/v2_phase3c_is.*`, `docs/02-backtest-logs/07-v2-phase3c-sizing-and-regime-is.md`, `docs/00-context/STATUS.md` | Review & commit Fase 3C; siapkan **Final Freeze v2.0** & jalankan **One-Shot Holdout `2024–2026`**. |
| 2026-12-24 23:58 | Antigravity | Checkpoint Fase 3C (`4b57366`). Pre-reg `Frozen v2.0` & jalankan One-Shot Holdout (`2024-01-05` → `2026-12-24`, `GATE_EXIT_CODE=2`, `pytest` `25/25`): **`PASS 5/5`** (`+9,62%`, `PF_w 1,906`, `ShpD 1,267`, `DD 1,70%`, `worstR -1,007R`; `H2-2026 +0,28%` vs `B&H -9,54%`; `$10k` `skip=232`). Core tidak diubah; tanpa `git commit`. | `docs/01-hypotheses/08-v2-freeze-and-holdout-criteria.md`, `src/evaluate_v2_holdout.py`, `results/v2_holdout_evaluation.png`, `results/v2_holdout_summary.json`, `docs/02-backtest-logs/08-v2-holdout-evaluation.md`, `docs/00-context/STATUS.md` | Review & commit Holdout v2.0; lanjut desain **Fase 4 (Shadow Desk MT5 Demo Forward Test)**. |
