# REVISI REQUIREMENT: COMPLETE SSCASN DATABASE EXTRACTION

Tujuan utama project bukan hanya melakukan scraping formasi Teknik Informatika, tetapi membangun database lokal yang merepresentasikan seluruh dataset publik yang tersedia pada:

https://sscasn.bkn.go.id/daftar-formasi/

Saya ingin seluruh data publik yang dapat diakses melalui website tersebut disimpan dalam satu database SQLite bernama `sscasn.db`.

Database harus memungkinkan saya melakukan pencarian, filtering, pengelompokan, dan analisis secara offline tanpa harus mengakses website SSCASN kembali.

## 1. Complete Master Data Extraction

Identifikasi dan ekstrak seluruh data master yang digunakan oleh website, termasuk seluruh pilihan dropdown dan filter.

Target data master mencakup, tetapi tidak terbatas pada:

- Seluruh jenjang pendidikan.
- Seluruh program studi.
- Seluruh kualifikasi pendidikan.
- Seluruh instansi.
- Seluruh jenis instansi.
- Seluruh jabatan.
- Seluruh jenis pengadaan.
- Seluruh jenis formasi.
- Seluruh lokasi penempatan.
- Seluruh unit kerja.
- Seluruh wilayah.
- Seluruh periode seleksi.
- Seluruh filter tambahan yang ditemukan pada website aktual.

Untuk setiap pilihan dropdown, simpan seluruh atribut yang tersedia, termasuk:

- ID asli dari sumber data.
- Value.
- Label atau nama yang ditampilkan.
- Parent ID jika terdapat relasi.
- Status jika tersedia.
- Metadata tambahan.
- Raw JSON.

Jangan hanya mengambil pilihan dropdown Teknik Informatika. Ambil seluruh pilihan yang tersedia secara publik.

Identifikasi apakah dropdown memiliki hubungan bertingkat atau dependent dropdown, misalnya jenjang pendidikan terhadap program studi.

Simpan hubungan tersebut dalam database.

## 2. Complete Formasi Data Extraction

Ambil seluruh entri formasi nasional yang tersedia pada website, tanpa membatasi program studi, instansi, jabatan, atau wilayah jika website mendukung pengambilan tanpa filter.

Jika pengambilan tanpa filter tidak tersedia, gunakan kombinasi filter minimum yang diperlukan untuk memperoleh seluruh dataset publik.

Hindari kombinasi filter yang tidak perlu dan lakukan deduplikasi.

Ambil seluruh field yang ditampilkan dalam tabel hasil pencarian, halaman detail formasi, dan respons data publik.

Target field antara lain:

- ID formasi asli.
- Kode formasi.
- ID instansi.
- Nama instansi.
- ID jabatan.
- Nama jabatan.
- Jenis pengadaan.
- Jenis formasi.
- Lokasi penempatan.
- Unit kerja.
- Jumlah kebutuhan.
- Seluruh kualifikasi pendidikan.
- Penghasilan minimum.
- Penghasilan maksimum.
- Deskripsi pekerjaan.
- Jumlah pelamar jika tersedia.
- Persyaratan tambahan.
- URL detail.
- Status formasi.
- Periode seleksi.
- Metadata lainnya.

Daftar tersebut bukan batasan. Semua field tambahan yang ditemukan harus dipertahankan.

Jangan membatasi data hanya pada field yang telah ditentukan dalam prompt.

Simpan raw JSON atau representasi asli setiap record agar field yang belum dinormalisasi tidak hilang.

## 3. Database SQLite

Gunakan SQLite sebagai database utama.

Nama database:

`sscasn.db`

Gunakan modul sqlite3 bawaan Python apabila memungkinkan.

Buat skema database berdasarkan struktur data aktual yang ditemukan.

Rancangan tabel awal:

- master_jenjang
- master_pendidikan
- master_instansi
- master_jabatan
- master_pengadaan
- master_jenis_formasi
- master_lokasi
- master_filter
- master_filter_options
- filter_relationships
- formasi
- formasi_pendidikan
- formasi_detail
- formasi_history
- raw_responses
- scrape_runs
- scrape_checkpoint

Tambahkan tabel lain apabila struktur website membutuhkannya.

Gunakan primary key, foreign key, unique constraints, dan index yang sesuai.

Jangan mengarang ID asli. Jika sumber tidak menyediakan ID, gunakan surrogate key dan simpan atribut sumber yang dapat digunakan untuk identifikasi.

Simpan relasi many-to-many antara formasi dan kualifikasi pendidikan.

Satu formasi dapat menerima banyak kualifikasi pendidikan. Jangan menyimpan formasi berulang kali untuk setiap jurusan.

Pastikan penghitungan total kuota tidak terduplikasi akibat relasi pendidikan.

Aktifkan foreign key enforcement pada SQLite.

## 4. Preserve All Original Data

Pertahankan seluruh field asli yang ditemukan.

Jika terdapat field yang belum memiliki kolom khusus, simpan dalam raw_json atau extra_data.

Simpan juga:

- URL sumber.
- Parameter request publik.
- Waktu pengambilan.
- HTTP status.
- ID proses scraping.
- Hash record untuk mendeteksi perubahan.

Jangan menyimpan credential, cookies pribadi, authorization token, atau informasi sesi sensitif dalam database atau log.

Database harus dapat digunakan kembali untuk analisis yang belum direncanakan saat ini.

## 5. Offline Filtering

Buat fitur filtering menggunakan data lokal yang sudah disimpan.

Minimal seluruh filter publik yang ditemukan pada website SSCASN harus dapat direproduksi menggunakan database lokal apabila data yang diperlukan tersedia.

Contoh filter:

- Jenjang pendidikan.
- Program studi.
- Instansi.
- Jabatan.
- Jenis instansi.
- Jenis pengadaan.
- Jenis formasi.
- Lokasi penempatan.
- Jumlah kebutuhan.
- Rentang penghasilan.

Dukung kombinasi beberapa filter secara bersamaan.

Contoh:

Menampilkan seluruh formasi yang menerima S-1 Teknik Informatika, khusus rumpun IT, dengan kuota minimal lima orang.

Query tersebut harus menggunakan database lokal, tanpa request ulang ke SSCASN.

## 6. Incremental Update

Program harus mampu memperbarui database yang sudah ada.

Saat dijalankan kembali:

- Tambahkan formasi baru.
- Perbarui formasi yang berubah.
- Hindari duplikasi.
- Simpan riwayat perubahan.
- Identifikasi data yang tidak lagi ditemukan.
- Jangan langsung menghapus record lama jika proses pengambilan data belum selesai atau gagal.
- Simpan perubahan kuota dan jumlah pelamar apabila tersedia.

Gunakan metode UPSERT berdasarkan identitas formasi yang telah diverifikasi.

## 7. Validation and Completeness Audit

Buat laporan validasi dataset.

Laporan harus memuat:

- Jumlah dropdown atau filter yang ditemukan.
- Jumlah opsi setiap dropdown.
- Jumlah master instansi.
- Jumlah master pendidikan.
- Jumlah master jabatan.
- Jumlah formasi unik.
- Jumlah relasi formasi dan pendidikan.
- Total kuota tanpa penghitungan ganda.
- Jumlah field asli yang ditemukan.
- Jumlah record duplikat.
- Jumlah record gagal.
- Jumlah halaman berhasil diambil.
- Jumlah halaman belum berhasil diambil.
- Jumlah record berdasarkan website jika tersedia.
- Selisih antara hasil pengambilan dan jumlah yang dilaporkan website.

Jangan menyatakan database lengkap apabila kelengkapannya belum dapat dibuktikan.

Periksa sampel record terhadap data asli pada website.

## 8. Export Function

Database SQLite merupakan single source of truth.

CSV, JSON, dan XLSX hanya merupakan hasil ekspor dari database tersebut.

Sediakan ekspor:

- Seluruh formasi nasional.
- Seluruh master data.
- Seluruh kualifikasi pendidikan.
- Seluruh formasi berdasarkan jurusan pilihan.
- Seluruh formasi S-1 Teknik Informatika.
- Ringkasan kuota per instansi.
- Ringkasan kuota per jabatan.
- Ringkasan kuota per pendidikan.
- Ringkasan formasi khusus IT dan lintas rumpun.

## 9. CLI

Sediakan command line yang sederhana:

`python main.py --mode inspect`

Investigasi sumber data dan seluruh filter publik.

`python main.py --mode master`

Ambil seluruh master data.

`python main.py --mode all`

Ambil seluruh master data dan seluruh formasi, kemudian simpan ke SQLite.

`python main.py --mode update`

Perbarui database yang sudah ada.

`python main.py --mode resume`

Lanjutkan proses yang terhenti.

`python main.py --mode validate`

Periksa integritas dan kelengkapan database.

`python main.py --mode export`

Ekspor dataset dari database.

`python main.py --mode export --jenjang "S-1" --jurusan "TEKNIK INFORMATIKA"`

Ekspor formasi khusus Teknik Informatika dari database lokal.

## 10. Final Project Requirements

Gunakan Python saja untuk implementasi utama.

Prioritaskan library:

- requests
- sqlite3
- pandas
- openpyxl
- beautifulsoup4 jika diperlukan
- playwright jika direct HTTP extraction tidak memungkinkan

Tidak perlu menggunakan:

- Docker.
- MySQL.
- PostgreSQL.
- Redis.
- Node.js sebagai aplikasi utama.
- React.
- Frontend.
- Dashboard.
- Microservices.
- AI API.

Pertahankan project sesederhana mungkin.

Lakukan pengambilan data dengan rate limit yang wajar dan patuhi batas akses website. Jangan melewati autentikasi, CAPTCHA, atau pembatasan keamanan.

Fokus utama adalah memperoleh seluruh dataset publik SSCASN, menyimpannya dalam satu database SQLite yang terintegrasi, memastikan relasi data benar, dan memvalidasi kelengkapan hasil pengambilan.

Jangan hanya membuat source code. Jalankan program, lakukan pengujian terhadap sumber data aktual, dan hasilkan file database yang benar-benar berisi data apabila akses memungkinkan.

Mulai dari investigasi website aktual sebelum menentukan implementasi scraper dan skema database final.