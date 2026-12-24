# `xauusd-ai-quant`

Sistem riset dan eksekusi *quantitative trading* untuk instrumen **XAUUSD** (`XAUUSDm` pada broker Exness) menggunakan **MetaTrader 5** di Windows dan Python (`.venv/`).

> **Catatan Keamanan — Mode `DEMO` Default:** Proyek ini dimulai dan dikembangkan pada **Akun Demo Exness MT5** (`TRADING_MODE=DEMO`). Seluruh kredensial disimpan di file lokal `.env` (di-ignore Git) dan dilarang keras di-hardcode atau di-commit. Eksekusi pada akun real tidak diizinkan tanpa instruksi dan konfirmasi eksplisit dari pemilik proyek.

## Tujuan Proyek

- Membangun pipeline data historis `XAUUSDm` dari MetaTrader 5 yang bersih dan dapat direproduksi.
- Menguji hipotesis strategi secara disiplin: bebas *look-ahead bias*, memperhitungkan simulasi spread/komisi/slippage, serta memisahkan data secara kronologis (*in-sample* dan *out-of-sample*).
- Menerapkan manajemen risiko wajib (Stop Loss di setiap posisi dan batas *max daily loss*) sebelum melakukan *forward-test* di Akun Demo.

## Struktur Folder

```text
xauusd-ai-quant/
├── src/                    # Kode sumber utama (konektor MT5, data, fitur, strategi, backtest, risiko, eksekusi)
├── tests/                  # Pengujian otomatis (termasuk uji anti look-ahead bias dan risk guard)
├── data/                   # Data historis & dataset lokal (di-ignore Git)
├── results/                # Output hasil eksperimen/backtest lokal
├── docs/
│   ├── 00-context/         # STATUS.md — status proyek & log handoff antar agent
│   ├── 01-hypotheses/      # Dokumen hipotesis strategi & desain eksperimen
│   ├── 02-backtest-logs/   # Log hasil backtest in-sample / out-of-sample
│   └── 03-demo-journal/    # Jurnal evaluasi forward-test Akun Demo
├── .env.example            # Template variabel environment (salin ke .env)
├── .gitignore              # Daftar file/folder yang dikecualikan dari Git
├── AGENTS.md               # Aturan permanen proyek & protokol handoff coding agent
└── README.md               # Pengantar awal proyek
```

## Memulai Secara Lokal

1. Salin `.env.example` menjadi `.env`, lalu isi kredensial **Akun Demo** Exness (`MT5_LOGIN`, `MT5_PASSWORD`, `MT5_SERVER`) dan pastikan `TRADING_MODE=DEMO`.
2. Baca [AGENTS.md](AGENTS.md) untuk aturan kerja dan standar backtest/risiko proyek.
3. Pantau progres terkini dan langkah berikutnya di [docs/00-context/STATUS.md](docs/00-context/STATUS.md).
