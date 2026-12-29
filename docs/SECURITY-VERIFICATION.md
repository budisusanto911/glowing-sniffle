# Prosedur verifikasi RASP

Gunakan aplikasi uji milik tim, akun sintetis dan lingkungan terisolasi. T01–T11 adalah ID internal. Uji di bawah merupakan target penerimaan. Lihat [kemajuan lokal](IMPLEMENTATION-PLAN.md#kemajuan-lokal) untuk membedakannya dari pekerjaan yang direncanakan.

## Baseline yang dapat diulang

[Petunjuk pilot](pilot-integrity.md) menjelaskan tes konsumen sementara dengan R8, pengikatan aksi dan pengujian keputusan server. Jalankan `python3.15 tools/verify_sdk.py --play` dengan `ANDROID_HOME` untuk tes dan build konsumen tanpa token Play asli.

Jalankan dari root sesuai [prasyarat proyek](../README.md). Sesuaikan nama interpreter Python bila diperlukan.

```sh
./gradlew :security:check :security:lintRelease :security:exportAar
python3.15 -m unittest discover -s tools -v
```

Pada emulator uji khusus, jalankan `./gradlew :security:connectedDebugAndroidTest`. Untuk artefak aplikasi gunakan [pemeriksaan rilis](integrasi-android.md#pemeriksaan-rilis). Catat hasil pada API 24–27, API 28+, perangkat fisik dan versi OS tertinggi yang didukung konsumen. Tandai lingkungan yang belum tersedia.

## Evaluasi tahap 4

Gunakan [panduan rilis pilot](release-pilot.md) untuk T08–T10. `python3.15 tools/verify_sdk.py --bundle` membangun ZIP setelah tes. Tambahkan `--emulator SERIAL` untuk menjalankan fixture yang memeriksa hitungan guard. Untuk T09, jalankan `python3.15 tools/evaluate_pilot.py hasil.csv` pada data berlabel independen yang sesuai SHA-256 AAR. Kategori yang belum diukur dilaporkan terpisah. Uji CSV dan simulasi verdict hanya membuktikan logika program.

Untuk iOS, ikuti [verifikasi Swift Package dan backend](../ios/README.md#verifikasi). Bedakan hasil klien sintetis dan rantai sertifikat lokal dari bukti pada perangkat iOS.

## Kasus penerimaan

| ID | Prosedur | Hasil yang diharapkan |
|---|---|---|
| T01 | Pasang AAR di build konsumen rilis. Uji paket dan signer sah, konfigurasi berbeda, set signer tidak lengkap serta rotasi resmi. | Callback sekali untuk konfigurasi tepat, nol untuk ketidakcocokan. Sertifikat historis saja tidak meloloskan build. |
| T02 | Simulasikan sinyal debug, test-only, debugger dan kegagalan pembacaan melalui unit test. Ulangi di perangkat uji dengan build yang sesuai. | Temuan tepat, callback nol, aplikasi tetap responsif. Keputusan lama tidak dipakai ulang. |
| T03 | Periksa jendela dan tombol konfirmasi sebelum dan sesudah rotasi. Uji aksesibilitas serta tampilan tertutup penuh dan sebagian. | Flag dan filter aktif pada target. Alur sah berfungsi. Dokumentasikan batas overlay parsial dan hasil perangkat. |
| T04 | Uji URL awal, redirect, host bantuan, penulisan cookie gagal, logout saat callback tertunda dan login akun kedua. | URL ditolak tidak dimuat. Host tanpa izin tidak menerima penulisan cookie. Tidak ada sesi lama yang dipakai akun baru. |
| T05 | Bandingkan hasil merger dan XML setiap varian. Uji fixture dengan cleartext atau komponen publik tak disetujui. Jalankan aplikasi rilis dengan optimasi aktif. | Alat memberi 0 untuk baseline, 1 untuk pelanggaran dan 2 untuk input tidak cocok. API SDK tetap berfungsi. Simpan hasil konfigurasi R8 dan bukti asal artefak. |
| T06 | Gunakan unit test layanan dengan dua akun, satu objek, bukti hilang dan pengiriman ulang ID operasi, termasuk dua permintaan bersamaan. Cabut atau rotasi sesi selama verifikasi bukti dan uji kedaluwarsa sebelum commit. Pastikan logout mencakup rotasi serentak dan mempertahankan login independen. | Hanya pemilik yang terotorisasi dapat mengubah objek. Maksimal satu mutasi per ID. Hasil penolakan tidak mengubah data. |
| T07 | Bandingkan bukti Play valid dengan fixture permintaan berbeda, bukti lama, pengulangan, kanal tak didukung dan timeout. Ulangi kasus sah di kanal uji Play. | Server mencocokkan `requestHash` dengan aksi, identitas aplikasi, waktu dan verdict sesuai kebijakan. Bukti wajib yang tidak sah atau hilang tidak mengizinkan transaksi. [Play Integrity](https://developer.android.com/google/play/integrity/standard). |
| T08 | Periksa event sukses, ditolak dan layanan tidak tersedia. Simulasikan pengiriman telemetri gagal dan rollback kebijakan. | Hanya kode keputusan, versi SDK, kanal dan waktu yang disepakati terkirim. Tidak ada kredensial atau bukti mentah. Gangguan telemetri tidak mengubah keputusan keamanan. |
| T09 | Bandingkan laporan evaluasi integritas perangkat dan proses untuk kandidat rilis yang sama dengan kelompok perangkat sah. Catat cakupan tiap sinyal secara terpisah. | Laporkan jumlah deteksi, sinyal tidak tersedia, salah blokir dan kasus belum diuji. Tanpa bukti khusus, status root, emulator atau hook tetap belum terverifikasi. |
| T10 | Tinjau inventaris dependensi dan kunci, log sintetis, backup, pemulihan dan rotasi kredensial uji. Uji segera setelah migrasi dan setelah periode transisi. | Tidak ada rahasia server di artefak. Kunci lama ditolak setelah masa transisi. Pemulihan tidak melewati otorisasi. |
| T11 | Di perangkat iOS yang didukung, daftarkan kunci App Attest dan uji assertion sah, challenge berbeda, counter berulang, instalasi ulang dan layanan tidak tersedia. | Server memvalidasi identitas aplikasi, lingkungan, kanal, versi build, challenge, kaitan aksi dan kenaikan counter. Jalur pemulihan tidak otomatis meloloskan aksi. [Apple App Attest](https://developer.apple.com/documentation/devicecheck/validating-apps-that-connect-to-your-server). |

## Catatan bukti per pengujian

Simpan ID kontrol dan uji, tanggal, penguji, versi aplikasi dan SDK, checksum, kanal, versi OS, jenis perangkat, input sintetis, hasil yang diharapkan dan aktual, jumlah callback dan mutasi, status serta tautan bukti tersanitasi. Gunakan status **lulus**, **gagal**, **tertunda** atau **tidak berlaku dengan alasan**. Catat pemilik tindak lanjut dan ulangi pengujian setelah perubahan yang memengaruhi kontrol terkait.
