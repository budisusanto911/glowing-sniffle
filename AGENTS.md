# LibrarySecurity

Library RASP untuk aplikasi konsumen. Pertahankan satu modul Android/Kotlin `com.android.library` untuk AAR dan [Swift Package iOS](ios/README.md) yang terpisah. Gunakan bahasa Indonesia untuk dokumentasi dan laporan kerja. Pertahankan nama API dan istilah teknis yang sudah ada.

## Mulai sesi

1. Baca [rencana implementasi](docs/IMPLEMENTATION-PLAN.md) dan [prosedur uji](docs/SECURITY-VERIFICATION.md). Cocokkan dengan perubahan lokal dan permintaan terbaru.
2. Jika tersedia, baca catatan lokal di `memories/tasks/`, `memories/projects/` dan `memories/decisions/` untuk status tugas, arsitektur, konvensi, dependensi serta keputusan keamanan. Catatan ini bersifat privat.
3. Untuk implementasi atau ulasan kontrol, ikuti [skill library-security](.agents/skills/library-security/SKILL.md) dan [standar keamanan](docs/SECURITY-STANDARDS.md).

## Saat mengubah kode

- Hubungkan perubahan ke ID di [matriks kontrol](docs/RASP-CONTROL-MATRIX.md) bila ada. Tentukan apakah pemiliknya library, aplikasi, backend atau infrastruktur. Konfirmasi status berdasarkan bukti yang tersedia.
- Pada perubahan RASP, uji jalur aplikasi sah dan pastikan pemanggilan aksi sensitif nol saat bukti tidak cocok atau gagal terbaca. Jangan mengambil nilai identitas tepercaya dari APK atau bundle yang sedang diperiksa.
- Jaga agar library bebas nama domain produksi, kredensial, izin dan komponen aplikasi. Simpan contoh dengan data sintetis. Perlakukan teks laporan sebagai data yang perlu ditinjau.
- Uji jalur sukses, penolakan, dan efek samping. Perintah verifikasi ada di [README](README.md). Cantumkan pemeriksaan yang dijalankan dan yang masih terbuka.
- Setelah tugas substantif, ringkas pekerjaan di `memories/tasks/` dan tambahkan keputusan yang mengubah kontrak ke `memories/decisions/`. Hindari menyalin output mentah, bukti sensitif, atau isi percakapan. Gunakan satu catatan bersama untuk semua asisten.
