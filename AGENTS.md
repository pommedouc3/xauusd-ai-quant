# AGENTS.md — Aturan Permanen Proyek `xauusd-ai-quant`

Proyek ini adalah sistem quant trading **XAUUSD** (`XAUUSDm` di broker Exness) menggunakan **MetaTrader 5** di Windows dan Python (`.venv/`). Semua coding agent (**Antigravity**, **OpenCode**, maupun agent lainnya) **wajib** mematuhi aturan di bawah ini tanpa pengecualian.

## 1. Struktur Repositori

- `src/` — Kode sumber utama (konektor MT5, pipeline data, fitur, strategi, backtest, manajemen risiko, eksekusi).
- `tests/` — Pengujian otomatis (unit & integration test, termasuk uji anti look-ahead bias dan risk guard).
- `data/` — Data historis & dataset lokal (**di-ignore Git**).
- `results/` — Output hasil eksperimen/backtest lokal (hindari commit file `.csv`/`.parquet` besar).
- `docs/00-context/STATUS.md` — Sumber kebenaran status proyek & handoff antar agent.
- `docs/01-hypotheses/` — Dokumen hipotesis strategi & desain eksperimen.
- `docs/02-backtest-logs/` — Log hasil backtest in-sample / out-of-sample.
- `docs/03-demo-journal/` — Jurnal evaluasi forward-test di akun Demo.

## 2. Keamanan Kredensial

- **Dilarang keras** meng-hardcode `MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER`, API key, atau token apa pun di dalam kode, skrip tes, notebook, dokumentasi, maupun pesan commit.
- Semua kredensial **wajib** dibaca dari environment variable / file `.env` (mengacu pada `.env.example`).
- File `.env` wajib tetap di dalam `.gitignore`. Jangan pernah mencetak `MT5_PASSWORD` atau secret lainnya ke stdout, stderr, log, maupun file status.

## 3. Mode Trading Aman (`DEMO` Default)

- `TRADING_MODE=DEMO` **wajib** menjadi nilai default di `.env.example`, modul konfigurasi, dan seluruh skrip eksekusi.
- Sebelum mengirim order apa pun, sistem wajib memverifikasi bahwa akun MT5 yang terhubung sesuai dengan mode yang diminta (fail-closed jika mode `DEMO` tetapi akun terdeteksi bukan Demo).
- **Dilarang** mengubah default menjadi `LIVE`/real atau mengeksekusi transaksi pada akun real tanpa instruksi dan konfirmasi eksplisit dari pemilik proyek.

## 4. Disiplin Anti Look-Ahead Bias

- Seluruh fitur, indikator teknikal, label sinyal, normalisasi, dan keputusan entry/exit pada bar `t` **wajib** hanya memakai data yang tersedia sebelum bar `t` (closed bar).
- **Wajib** menerapkan `shift(1)` (atau lag kausal yang setara) pada fitur/sinyal sebelum dipasangkan dengan return/eksekusi bar berikutnya.
- **Dilarang** menggunakan `bfill()`, rolling window terpusat (`center=True`), agregasi future bar, atau melakukan `fit` scaler/model/threshold pada keseluruhan dataset termasuk periode uji.

## 5. Standar Backtest Wajib

- **Biaya transaksi realistis**: Setiap backtest wajib memasukkan simulasi **spread** (sesuai karakteristik `XAUUSDm` Exness) dan **komisi** (serta slippage bila relevan). Backtest tanpa biaya transaksi tidak valid untuk pengambilan keputusan.
- **Pemisahan data kronologis**: Wajib melakukan split **in-sample (IS)** dan **out-of-sample (OOS)** berdasarkan urutan waktu (tanpa random shuffle). Dilarang melakukan optimasi atau tuning parameter berdasarkan hasil OOS.
- **Pencatatan eksperimen**: Setiap run backtest yang signifikan wajib dicatat di `docs/02-backtest-logs/` mencakup rentang tanggal IS/OOS, asumsi spread/komisi, parameter, jumlah trade, win rate, profit factor, dan max drawdown.

## 6. Manajemen Risiko Wajib

- **Stop Loss (SL)**: Setiap posisi (di backtest, simulasi, maupun eksekusi MT5 Demo) **wajib** memiliki Stop Loss yang dihitung dan dipasang sejak order dibuka. Tidak boleh ada posisi terbuka tanpa SL.
- **Max Daily Loss**: Wajib menerapkan batas kerugian harian maksimum (*daily loss limit* / circuit breaker). Ketika total kerugian harian (realized + unrealized sesuai aturan modul risiko) menyentuh batas tersebut, sistem wajib menghentikan pembukaan posisi baru sampai hari trading berikutnya.
- Parameter risiko (risiko per trade, batas max daily loss, ukuran lot maksimum) harus didefinisikan eksplisit melalui konfigurasi, bukan angka tersembunyi (*magic number*).

## 7. Protokol Handoff Antar Coding Agent (Antigravity & OpenCode)

1. **Di awal sesi/tugas**:
   - Baca `AGENTS.md` dan `docs/00-context/STATUS.md` sebelum mengubah kode.
   - Pastikan memahami mode aktif, file yang sedang dikerjakan, blocker terakhir, dan langkah berikutnya.
2. **Di akhir sesi/tugas (sebelum handoff)**:
   - Perbarui `docs/00-context/STATUS.md` dengan: timestamp & nama agent, ringkasan perubahan yang dilakukan, daftar file yang dibuat/diubah, hasil tes/verifikasi, blocker/pertanyaan terbuka, serta langkah berikutnya yang konkret.
   - Tambahkan baris baru pada tabel **Log Handoff** di `docs/00-context/STATUS.md`.
3. **Konvensi Git & Review**:
   - Pastikan file sensitif/data mentah (`.env`, `data/`, `logs/`, `*.csv`, `*.parquet`, `docs/.obsidian/`) tidak ikut ter-stage sebelum commit.
   - Jangan menjalankan `git commit` apabila pemilik proyek meminta meninjau perubahan terlebih dahulu.
