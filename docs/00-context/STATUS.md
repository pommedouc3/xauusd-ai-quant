# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 16:01 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Fase 2A (EDA `XAUUSDm`) selesai — menunggu review pemilik sebelum `git commit` Bagian B
- **Mode trading default**: `DEMO`
- **Instrumen target**: `XAUUSDm` (Exness via MetaTrader 5, Windows)

## Ringkasan Progres

### Selesai
- Struktur folder proyek tersedia (`src/`, `tests/`, `data/`, `results/`, `docs/00-context/`, `docs/01-hypotheses/`, `docs/02-backtest-logs/`, `docs/03-demo-journal/`).
- Virtual environment `.venv/` menggunakan **Python 3.14.8**.
- Commit awal workspace (`72dd1e8`) dan **checkpoint Fase 1 (`4945113`)** (`feat: add read-only MT5 Demo client and historical XAUUSD fetcher`) sudah di-push ke `origin/main`.
- `.env` tetap ter-ignore (`.gitignore:2:.env`), template `.env.example` bersih.
- Akun MT5 Demo `Exness-MT5Trial14` (`*****3841`) terverifikasi; `data/xauusd_m15.csv` dan `data/xauusd_h1.csv` (masing-masing 10.000 closed bar UTC) tersimpan lokal di `data/` (ter-ignore Git).
- **Fase 2A — EDA `XAUUSDm` selesai (belum di-commit)**:
  - Skrip [src/eda.py](../../src/eda.py) dibuat dan dijalankan lewat `.venv/` (exit code `0`).
  - 3 grafik resolusi tinggi + ringkasan JSON tersimpan di `results/`:
    - `results/eda_session_profile_h1.png`
    - `results/eda_returns_h1.png`
    - `results/eda_m15_profile.png`
    - `results/eda_summary.json`
  - Laporan EDA lengkap untuk Obsidian tersimpan di `docs/01-hypotheses/00-eda-xauusd.md`.
  - **Temuan inti**:
    - Puncak volatilitas utama `12:00–15:00 UTC` (puncak `13:00` range rata-rata `$27,37/oz`), puncak sekunder Asia `01:00 UTC` (`$25,57/oz`), rollover/break harian di `21:00–22:00 UTC` (bergeser ikut US DST; jam `21:00` hanya 119 bar, `22:00` 310 bar), dan ekor spread ekstrem di `19:00–20:00 UTC` (max `768–773 pts`).
    - Rezim spread bergeser dari `159–160 pts` (Apr 2025–Jan 2026) ke `240–280 pts` (Feb–Nov 2026, P95 `364 pts` di Mar 2026) lalu `200 pts` (Des 2026). Ini menjelaskan mengapa median spread M15 (`240 pts`) > H1 (`200 pts`).
    - Return sangat *fat-tailed* (`H1` skew `-1,04`, excess kurtosis `19,44`; `M15` excess kurtosis `13,09`). Lag-1 *mean-reversion* sangat lemah (M15 `-0,0210` ≈ `0,32 bps` < spread `~0,60 bps`), sementara momentum multi-jam (`H1` lag 8 `+0,0243`, `M15` lag 4 `+0,0363` & lag 8 `+0,0405`) dan ***volatility clustering*** (`|ret|` ACF H1 lag 1 `+0,2525`) jauh lebih kuat.
    - Rekomendasi split kronologis H1: **IS `7.105` bar (`71,05%`)** `2025-04-16 20:00` → `2026-06-30 23:00 UTC` | **OOS `2.895` bar (`28,95%`)** `2026-07-01 00:00` → `2026-12-24 07:00 UTC` (+ purge/embargo `24–48` bar).

### Belum Dimulai / Menunggu
- Review hasil Fase 2A (grafik + `docs/01-hypotheses/00-eda-xauusd.md`) sebelum `git commit` Bagian B.
- Penulisan dokumen hipotesis strategi pertama di `docs/01-hypotheses/`.
- Pembuatan modul backtest engine (spread aktual/konservatif + komisi/slippage + split kronologis IS/OOS), risk guard (SL wajib + *max daily loss*), dan unit test anti *look-ahead bias*.

## Blocker & Catatan Teknis
- Tidak ada blocker teknis untuk riset `H1`.
- **Peringatan data leakage M15**: **100% dari `data/xauusd_m15.csv` (`2026-07-24` → `2026-12-24`) berada di dalam periode OOS H1 (`>= 2026-07-01`)**. Jangan melakukan tuning parameter pada file M15 tersebut; tarik histori M15 lebih panjang terlebih dahulu bila ingin riset strategi M15/MTF.
- **Biaya backtest**: gunakan kolom `spread` aktual per bar (jangan konstan `160 pts`) karena rezim spread berubah signifikan pada 2026.
- `git commit` untuk Bagian B (`src/eda.py`, `results/`, `docs/01-hypotheses/00-eda-xauusd.md`, `docs/00-context/STATUS.md`) sengaja **belum** dijalankan hingga direview pemilik proyek.

## Langkah Berikutnya
1. **Review & Commit Fase 2A**: Review grafik di `results/` dan laporan `docs/01-hypotheses/00-eda-xauusd.md`, lalu commit bila sudah sesuai.
2. **Tulis Hipotesis Strategi #1 (Fase 2B)**: Definisikan aturan *entry/exit* kausal (`shift(1)`), filter sesi (`12:00–16:00 UTC` / hindari `20:00–23:00 UTC`), filter volatilitas ATR, SL berbasis ATR, dan batas *max daily loss* di `docs/01-hypotheses/`.
3. **Bangun Backtest Engine & Risk Guard + Unit Test**: Implementasikan modul di `src/` beserta pengujian anti *look-ahead bias* dan *daily loss circuit breaker* di `tests/`.
4. **Opsional — Perpanjang Histori M15**: Jika ingin memakai M15 untuk entry presisi atau konfirmasi MTF, tarik histori M15 sebelum `2026-07-01` agar tersedia periode IS yang sah.

## Log Handoff

| Tanggal (WIB) | Agent | Ringkasan | File Utama | Langkah Berikutnya |
| --- | --- | --- | --- | --- |
| 2026-12-24 00:52 | Antigravity | Inisialisasi 4 file fondasi proyek (tanpa git commit). | `.gitignore`, `.env.example`, `AGENTS.md`, `docs/00-context/STATUS.md` | Review user, isi `.env`, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 14:59 | Antigravity | Buat `README.md`, rename branch ke `main`, set identitas Git global & remote `origin`, rapikan `STATUS.md` untuk initial commit & push ke `origin/main`. | `README.md`, `docs/00-context/STATUS.md` | Isi `.env` Demo, verifikasi dependensi Python/MT5, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 15:41 | Antigravity | Install dependensi Python 3.14 (`metatrader5==5.0.6231`, `pandas`, `numpy`, `python-dotenv`, `matplotlib`), buat `requirements.txt` & `src/mt5_client.py` (read-only); eksekusi tertunda karena `.env` belum ada di root. | `requirements.txt`, `src/mt5_client.py`, `docs/00-context/STATUS.md` | Tempatkan `.env` di root, jalankan `src/mt5_client.py`, verifikasi hasil & update `STATUS.md`. |
| 2026-12-24 15:55 | Antigravity | Salin `.env.example` ke `.env`, restore template bersih, jalankan Fase 1 `src/mt5_client.py` (Demo `Exness-MT5Trial14` terverifikasi, 10.000 closed bar `M15` & `H1` tersimpan ke `data/`). Tanpa `git commit`. | `src/mt5_client.py`, `requirements.txt`, `docs/00-context/STATUS.md` | Review hasil Fase 1 & commit; lanjut EDA data & hipotesis awal di `docs/01-hypotheses/`. |
| 2026-12-24 16:01 | Antigravity | Checkpoint Fase 1 di-commit & push (`4945113`). Selesaikan Fase 2A EDA (`src/eda.py`, 3 grafik + `eda_summary.json` di `results/`, laporan Obsidian `00-eda-xauusd.md`); Bagian B belum di-commit. | `src/eda.py`, `results/*`, `docs/01-hypotheses/00-eda-xauusd.md`, `docs/00-context/STATUS.md` | Review hasil EDA & commit; lanjut hipotesis #1 dan backtest engine + risk guard. |
