# Menjalankan pembaruan data SSCASN

Untuk permintaan seperti “jalankan get data”, “ambil data terbaru”, atau “update formasi”, langsung jalankan perintah berikut dari direktori yang berisi file ini. Pemeriksaan seluruh proyek tidak diperlukan.

```powershell
python main.py --mode update
```

Jalankan satu proses pembaruan pada satu waktu. Perintah ini mengambil seluruh daftar formasi dari API publik BKN, memperbarui `data/sscasn.db`, memvalidasi data, lalu menulis `output/teknik_informatika.xlsx`. Jika modul Python belum terpasang, jalankan `python -m pip install -r requirements.txt` lalu ulangi pembaruan.

## Memastikan hasil

Tunggu hingga proses selesai dengan kode keluar 0. Ambil waktu pengambilan dari `snapshot.fetched_at`, jumlah formasi dari `unique_formasi`, dan total kebutuhan dari `total_quota` di `output/validation_report.json`. Pastikan `passed` bernilai `true`. Waktu pengambilan tercatat dalam UTC, tambahkan tujuh jam untuk WIB.

Halaman lokal yang dijalankan melalui `web.py` membaca SQLite dan cukup dimuat ulang. Jika permintaan juga mencakup pembaruan situs statis, jalankan `python export_static.py` setelah pembaruan berhasil untuk membangun ulang `docs/`.

## Jika pembaruan gagal

- **Koneksi gagal atau HTTP 502 saat mengunduh.** Pastikan proses memiliki akses jaringan ke `https://api-rekrutmen.bkn.go.id/portal/api/spf`, lalu coba kembali. Jika masih gagal, jalankan `python main.py --mode validate` untuk memeriksa snapshot lokal. Laporkan kegagalan pengambilan bersama waktu snapshot terakhir yang berhasil divalidasi.
- **Impor terputus setelah unduhan selesai.** Jika respons baru dan metadata pendamping sudah tersimpan di `data/raw/`, jalankan `python main.py --mode resume`. Mode ini memeriksa hash lalu melanjutkan impor dari berkas lokal.
- **Hanya ekspor Excel yang gagal.** Jika workbook sedang terbuka, tutup dahulu, lalu jalankan `python main.py --mode export` untuk membuatnya kembali dari SQLite.
