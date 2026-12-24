# Status Proyek — `xauusd-ai-quant`

- **Terakhir diperbarui**: 2026-12-24 15:55 WIB
- **Agent terakhir**: Antigravity
- **Tahap**: Fase 1 selesai — Koneksi MT5 Demo terverifikasi & data historis `XAUUSDm` tersimpan (menunggu review sebelum `git commit`)
- **Mode trading default**: `DEMO`
- **Instrumen target**: `XAUUSDm` (Exness via MetaTrader 5, Windows)

## Ringkasan Progres

### Selesai
- Struktur folder proyek tersedia (`src/`, `tests/`, `data/`, `results/`, `docs/00-context/`, `docs/01-hypotheses/`, `docs/02-backtest-logs/`, `docs/03-demo-journal/`).
- Virtual environment `.venv/` menggunakan **Python 3.14.8**.
- 4 file fondasi proyek + `README.md` telah dibuat, di-commit (`72dd1e8`), dan di-push ke `origin/main`.
- File `.env` berhasil dipindahkan dari `.env.example` (template `.env.example` sudah di-restore bersih tanpa diff), dan `git check-ignore -v .env` lolos (`.gitignore:2:.env`).
- Dependensi Python berhasil diinstal di `.venv/` (termasuk wheel resmi `metatrader5==5.0.6231` untuk `cp314-win_amd64`, `pandas==3.1.2`, `numpy==2.5.5`, `python-dotenv==1.2.4`, `matplotlib==3.11.2`) dan dicatat ke `requirements.txt`.
- `src/mt5_client.py` (murni *read-only*, *fail-closed* Demo guard, `mt5.shutdown()` di `finally`) berhasil dibuat dan dijalankan dengan exit code `0`.
- **Verifikasi Akun MT5 Demo**:
  - `TRADING_MODE=DEMO`, `account_info().trade_mode == DEMO` (verified)
  - Login: `*****3841` | Server: `Exness-MT5Trial14` | Company: `Exness Technologies Ltd`
  - Currency: `USD` | Leverage: `1:400`
  - Terminal: `MetaTrader 5` build `6416` (`connected=True`)
- **Spesifikasi Simbol `XAUUSDm`**:
  - `digits=3`, `point=0.001`, `spread=200` pts (`0.200`)
  - `trade_contract_size=100.0`, `trade_tick_value=0.1`, `trade_tick_size=0.001`
  - `volume_min=0.01`, `volume_step=0.01`, `currency_profit=USD`
  - Tick terakhir (`2026-12-24T08:55:00+00:00`): `bid=3654.959`, `ask=3655.159`, spread `0.2` (`200.0 pts`)
- **Dataset Historis Tersimpan (closed bars, `start_pos=1`, UTC, ter-ignore Git)**:
  - `data/xauusd_m15.csv` — `10.000` bar | `2026-07-24T07:30:00+00:00` s.d. `2026-12-24T08:30:00+00:00` | `last_bar_spread=200 pts` | `median_spread=240.0 pts`
  - `data/xauusd_h1.csv` — `10.000` bar | `2025-04-16T20:00:00+00:00` s.d. `2026-12-24T07:00:00+00:00` | `last_bar_spread=200 pts` | `median_spread=200.0 pts`

### Belum Dimulai / Menunggu
- Review hasil Fase 1 oleh pemilik proyek sebelum `git commit` (`requirements.txt`, `src/mt5_client.py`, `docs/00-context/STATUS.md`).
- Dokumentasi hipotesis strategi pertama & desain eksperimen di `docs/01-hypotheses/`.
- Pembuatan modul fitur kausal (`shift(1)`), backtest engine (spread/komisi/slippage + split kronologis IS/OOS), dan risk guard (SL wajib + batas *max daily loss*).

## Blocker & Catatan Teknis
- Tidak ada blocker teknis.
- Perhatikan untuk asumsi biaya backtest `XAUUSDm`: median spread bar M15 (`240.0 pts` / `0.240`) sedikit lebih tinggi dari H1 (`200.0 pts` / `0.200`) — gunakan spread aktual per bar atau minimal konservatif (`>= 200–240 pts`) plus asumsi komisi/slippage bila relevan.
- `git commit` sengaja **belum** dijalankan hingga pemilik proyek selesai mengecek hasil Fase 1.

## Langkah Berikutnya
1. **Review & Commit Fase 1**: Review `requirements.txt`, `src/mt5_client.py`, dan `docs/00-context/STATUS.md`, lalu commit bila sudah sesuai (pastikan `.env` dan `data/` tetap tidak ter-stage).
2. **Audit Singkat Kualitas Data (EDA)**: Cek gap waktu (akhir pekan/libur), distribusi spread per jam/sesi, dan volatilitas `XAUUSDm` pada `M15` & `H1` untuk menetapkan asumsi biaya & jam trading.
3. **Dokumentasikan Hipotesis Awal**: Tulis hipotesis strategi pertama di `docs/01-hypotheses/` lengkap dengan rencana split kronologis IS/OOS, aturan anti look-ahead (`shift(1)`), asumsi spread/komisi, serta aturan SL dan *max daily loss*.
4. **Bangun Engine Backtest & Risk Guard + Unit Test**: Implementasikan modul di `src/` dan uji otomatis (termasuk uji anti look-ahead bias dan *daily loss circuit breaker*) di `tests/`.

## Log Handoff

| Tanggal (WIB) | Agent | Ringkasan | File Utama | Langkah Berikutnya |
| --- | --- | --- | --- | --- |
| 2026-12-24 00:52 | Antigravity | Inisialisasi 4 file fondasi proyek (tanpa git commit). | `.gitignore`, `.env.example`, `AGENTS.md`, `docs/00-context/STATUS.md` | Review user, isi `.env`, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 14:59 | Antigravity | Buat `README.md`, rename branch ke `main`, set identitas Git global & remote `origin`, rapikan `STATUS.md` untuk initial commit & push ke `origin/main`. | `README.md`, `docs/00-context/STATUS.md` | Isi `.env` Demo, verifikasi dependensi Python/MT5, cek koneksi MT5 Demo, tarik data historis `XAUUSDm`. |
| 2026-12-24 15:41 | Antigravity | Install dependensi Python 3.14 (`metatrader5==5.0.6231`, `pandas`, `numpy`, `python-dotenv`, `matplotlib`), buat `requirements.txt` & `src/mt5_client.py` (read-only); eksekusi tertunda karena `.env` belum ada di root. | `requirements.txt`, `src/mt5_client.py`, `docs/00-context/STATUS.md` | Tempatkan `.env` di root, jalankan `src/mt5_client.py`, verifikasi hasil & update `STATUS.md`. |
| 2026-12-24 15:55 | Antigravity | Salin `.env.example` ke `.env`, restore template bersih, jalankan Fase 1 `src/mt5_client.py` (Demo `Exness-MT5Trial14` terverifikasi, 10.000 closed bar `M15` & `H1` tersimpan ke `data/`). Tanpa `git commit`. | `src/mt5_client.py`, `requirements.txt`, `docs/00-context/STATUS.md` | Review hasil Fase 1 & commit; lanjut EDA data & hipotesis awal di `docs/01-hypotheses/`. |
