# SSCASN Data Extractor

Database lokal ada di `data/sscasn.db`. Buka dengan klien SQLite atau modul Python `sqlite3`. Gunakan view `formasi_detail` untuk snapshot aktif. Satu baris mewakili satu ID formasi BKN. Semua kolom sumber, termasuk nilai kosong dan struktur bersarang, tersedia dalam `raw_json`.

## Menjalankan

Untuk permintaan rutin “jalankan get data”, ikuti [panduan pembaruan data](AGENTS.md).

Gunakan Python 3.10+ dari direktori proyek.

```powershell
python -m pip install -r requirements.txt
python main.py --mode all
python main.py --mode update
python main.py --mode validate
python main.py --mode export
python main.py --mode export --jenjang "S-1" --jurusan "TEKNIK INFORMATIKA"
```

Mode all dan update masing-masing melakukan satu GET tanpa parameter ke API publik, menyimpan respons asli, mengimpor snapshot dalam satu transaksi, memvalidasi, lalu menulis laporan dan workbook. Di Windows program memakai klien HTTP bawaan PowerShell. Di sistem lain program memakai requests. Jalankan satu proses CLI pada satu waktu. Kesalahan HTTP menghentikan pengambilan. Pengunduhan tidak memakai login atau cookie pribadi.

Mode validate membaca database dan salinan JSON lokal untuk mencocokkan hash. Mode export hanya membaca SQLite. Jika impor terhenti setelah berkas mentah dan metadatanya tersimpan, gunakan `python main.py --mode resume`.

## Sumber dan audit

- `data/raw/formasi_raw.json` berisi seluruh respons terakhir. File pendamping `formasi_raw.meta.json` memuat URL, waktu UTC, HTTP status, parameter, ukuran, struktur dan SHA-256.
- `raw_responses.body_zlib` menyimpan byte asli setiap respons berbeda menggunakan kompresi zlib. Hubungkan SHA-256 dengan `scrape_runs` untuk memperoleh metadata setiap pengambilan. `formasi_history` menyimpan versi sebelum perubahan. Baris yang absen dari snapshot sukses terakhir tetap tersimpan dengan active=0. Status ini hanya menyatakan kehadiran pada sumber.
- `output/schema_report.json` mencakup seluruh record dan field persyaratan bersarang. Persentase kelengkapan menghitung nilai terisi per objek induk. Jumlah unik mengabaikan null. Untuk array atau objek, keunikan memakai representasi JSON kanonis.
- `output/source_mapping.json` merangkum sumber dropdown, aturan tab, detail, dan null per seleksi. Komponen halaman resmi yang diperiksa tersedia di `data/raw/daftar_formasi.js`. Pemetaan ini mengacu pada versi komponen yang tercantum dalam laporan.
- `output/validation_report.json` membandingkan isi respons dengan SQLite, persyaratan, relasi pendidikan, opsi filter per tab, total kuota, serta pemeriksaan integritas dan foreign key. Angka tampilan dihitung dari logika komponen resmi. Akses browser untuk pemeriksaan visual langsung tidak tersedia saat pengujian. Cakupan historis nasional dan kemungkinan batas internal server belum diketahui.

## Tabel dan query offline

`master_filter_options` menyimpan kode filter, value dan label. `filter_relationships` menghubungkan pilihan dengan tab event serta subevent. ID opsi numerik merupakan kunci lokal snapshot dan dapat berubah saat update. Kolom value event menyimpan ID sumber. Pada empat dropdown, situs menggunakan teks label sebagai value. Kode jabatan asli tersedia di `master_jabatan`. Master instansi, jenis pengadaan, jenis formasi, lokasi dan periode berupa view dari snapshot aktif. Hierarki penempatan yang ditulis sumber dengan pemisah pipa dapat dibaca di `lokasi_hierarki`. Arti administratif tiap segmen dan ID unit kerja tidak disediakan tersendiri.

`formasi_pendidikan` menghubungkan ID formasi dengan label unik `master_pendidikan`. Awalan jenjang yang dapat dikenali disimpan terpisah; label asli dan group_pendidikan tetap tersedia. `formasi_persyaratan.sumber` membedakan persyaratan API dan persyaratan kondisional tambahan yang ditampilkan situs. Aktifkan foreign key pada setiap koneksi yang digunakan untuk menulis.

```sql
SELECT id, instansi, nama_jabatan, lokasi_formasi, jumlah, nama_pendidikan
FROM formasi_detail AS f
WHERE EXISTS (
  SELECT 1 FROM formasi_pendidikan AS p
  WHERE p.formasi_id = f.id
    AND p.pendidikan IN ('S-1 TEKNIK INFORMATIKA', 'S-1 SEMUA JURUSAN')
)
ORDER BY jumlah DESC;

SELECT instansi, SUM(jumlah) AS kebutuhan
FROM formasi_detail GROUP BY instansi ORDER BY kebutuhan DESC;
```

## Workbook

`output/teknik_informatika.xlsx` berisi delapan hasil pengujian. Kolom pendidikan mempertahankan semua alternatif asli. Lembar penerimaan jurusan mencakup kecocokan eksplisit dan SEMUA JURUSAN pada jenjang yang sama. Lembar khusus jurusan mensyaratkan tepat satu label. Kategori IT merupakan pengelompokan analitis lokal berdasarkan pola nama yang tercantum pada lembar Ringkasan. Lintas rumpun IT mencakup formasi dengan pilihan IT dan pilihan di luar pola IT, atau kualifikasi SEMUA JURUSAN. Kedua lembar rumpun mencakup semua jenjang. Lembar kuota terbesar memuat seluruh formasi yang menyamai kuota maksimum. Seluruh perhitungan kuota menggunakan satu baris per formasi.

Lembar Lintas rumpun pendidikan menguji semua jenjang menggunakan pola delapan rumpun lokal di Ringkasan. Dua alternatif harus terpetakan secara tunggal ke rumpun berbeda, kecuali label SEMUA JURUSAN. Hasil ini konservatif karena BKN tidak memublikasikan taksonomi rumpun dalam respons.

## Halaman web lokal

Jalankan `python web.py` lalu buka http://127.0.0.1:8765/ di browser. Pilih seleksi dan instansi/jenis pengadaan untuk membatasi opsi berikutnya. Klik nama jabatan untuk membuka detail. Halaman membaca snapshot aktif dari SQLite. Untuk menyegarkan sumber, jalankan `python main.py --mode update` lalu muat ulang halaman. Hentikan server dengan Ctrl+C.

Pada desktop, pilih kartu untuk membandingkan daftar dengan detail di sebelah kanan. Pada layar kecil, ketuk kartu dan gunakan **Kembali ke daftar**. Filter dan halaman tercatat di URL untuk membuka kembali hasil yang sama. Logo instansi dibaca dari aset lokal. Tautan pendaftaran membuka portal resmi dan membutuhkan internet.

## Situs statis

Jalankan `python export_static.py` untuk menghasilkan `docs/` dari snapshot aktif di SQLite. Uji dengan `python -m http.server 8766 --bind 127.0.0.1 --directory docs` lalu buka http://127.0.0.1:8766/. Hosting cukup menyajikan isi folder ini. Indeks JSON memuat informasi pencarian, sedangkan rincian formasi dibaca per kelompok saat dibuka. JSON yang diterbitkan dapat diunduh oleh pengunjung.

Untuk memperbarui situs, jalankan `python main.py --mode update`, ulangi ekspor, periksa perubahan di `docs/`, lalu commit dan push. Untuk GitHub Pages, gunakan branch main dan folder /docs sebagai sumber publikasi.
