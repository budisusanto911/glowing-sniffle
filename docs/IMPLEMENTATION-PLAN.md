# Rencana implementasi LibrarySecurity

**Status** · Tahap 0–3 dijalankan dalam lingkup [pilot lokal](pilot-integrity.md). AAR inti, fixture konsumen R8, adapter Play dan referensi backend sudah tersedia. [Tahap 4](release-pilot.md) memiliki metrik agregat, simulasi kebijakan tambahan, evaluator CSV, inventaris dependensi serta ZIP pilot lokal. Bukti dari aplikasi pemilik, perangkat fisik, kanal Play dan deployment masih diperlukan. [Tahap 5](../ios/README.md) memiliki Swift Package dan backend pilot lokal. Verifikasi perangkat iOS masih terbuka.

**Tujuan rilis pertama** · Satu aplikasi konsumen memasang AAR, melindungi satu operasi sensitif dari awal sampai server, dan menangani kegagalan tanpa transaksi ganda. Kandidat pilot adalah perubahan keranjang menggunakan akun sintetis karena terkait N8. Pemilik produk menentukan alur produksi.

[Standar](SECURITY-STANDARDS.md) · [Matriks kontrol](RASP-CONTROL-MATRIX.md) · [Prosedur uji](SECURITY-VERIFICATION.md)

## Urutan kerja

| Tahap | Pemilik dan dependensi | Hasil yang diserahkan | Syarat selesai |
|---|---|---|---|
| 0 · Baseline | Android, Security, Release | Daftar varian, sertifikat per kanal dan OS, minSdk, aset sensitif, pemilik, serta contoh aplikasi konsumen di lingkungan uji terpisah | AAR bisa dibangun ulang. Identitas sah dan salah diuji dengan artefak yang sama. T01–T02 |
| 1 · Pilot lokal | Android dan QA setelah 0 | Pasang `runIfAllowed` di titik terakhir sebelum permintaan, `SensitiveUi` pada konfirmasi, serta kebijakan WebView bila alur memakai web. Tambahkan pemeriksaan XML rilis ke CI konsumen | Tidak ada pengiriman saat ditolak. Alur sah, logout, rotasi layar, callback pembayaran dan build teroptimasi tetap berjalan. T01–T05 |
| 2 · Keputusan server | Backend dan Security mulai bersamaan dengan 1 setelah memilih aksi pilot | Kontrak bukti per aksi, otorisasi objek N8, idempotensi, aturan ketika bukti hilang, serta simulator respons untuk tes | Verifikasi dua akun dan permintaan berulang lulus. Tidak ada perubahan data tanpa otorisasi. T06 |
| 3 · Integritas Android | Android, Backend dan Release setelah 1–2. Perlu kanal Play dan konfigurasi proyek uji | Adapter Play Integrity opsional di aplikasi konsumen, verifikator di server, serta kebijakan untuk kanal non-Play | Server menerima bukti sah terikat aksi. Bukti tidak cocok, kedaluwarsa atau berulang tidak memicu transaksi. Jalur gangguan layanan teruji. T07 |
| 4 · Evaluasi dan rilis | Security, QA, Release dan Operasional setelah 3 | Evaluasi cakupan root, hook dan manipulasi runtime, batas dukungan, telemetri minimal, inventaris dependensi, prosedur rollback | T08–T10 selesai untuk lingkup yang dipilih. Kekurangan dan risiko tersisa tercatat dengan pemilik. Pilot memenuhi ambang yang disepakati |
| 5 · iOS opsional | iOS dan Backend setelah kontrak 2 stabil dan target iOS disetujui | Paket Swift melalui Swift Package Manager, integrasi App Attest dan pengujian perangkat. Gunakan kontrak keputusan bersama | Aplikasi uji iOS mengimpor paket, memverifikasi aksi di server dan lulus T06, T08, T11. Rilis iOS dinilai terpisah |

Tahap 5 dapat berjalan paralel dengan 3–4. Besaran sprint mengikuti ketersediaan tim dan akses kanal distribusi. Tahap 0–2 dapat dimulai dengan data sintetis. Bukti simulator tidak menutup pengujian perangkat dan layanan asli.

## Kemajuan lokal

- [x] Android · Uji logika rotasi penandatangan, perubahan status runtime dan kegagalan bukti. Uji satu percobaan per aksi serta logout saat menunggu.
- [x] QA · Otomasi konsumen rilis sementara dan pemeriksaan XML dengan `tools/verify_sdk.py`. AAR tetap satu modul.
- [x] Backend referensi · Uji dua akun, kepemilikan saat commit, bukti kedaluwarsa dan konkurensi menggunakan SQLite.
- [x] Integritas · Cocokkan vektor hash Kotlin dan Python. Kompilasi adapter Play dan uji kebijakan verdict memakai data sintetis.

- [x] Evaluasi lokal · Uji mode observasi dan wajib, rollback kebijakan, perubahan jumlah pemeriksaan konkuren dan keputusan ketika sinyal tambahan hilang.
- [x] Paket · Bangun AAR berversi dalam ZIP dengan checksum, inventaris runtime dan petunjuk pemulihan.

- [x] iOS · Siapkan Swift Package, contoh klien dan backend terisolasi. Uji registrasi dan transaksi dengan kunci uji serta CA sementara.

- [x] Pilot.2 · Kedua server referensi memeriksa sesi sebelum verifikasi dan dalam transaksi tulis. Uji rotasi, logout bersamaan dan kedaluwarsa saat operasi masih berlaku (#10, N8, T06).

## Pekerjaan yang tersisa di aplikasi pemilik

- [ ] **iOS** · Bangun dengan SDK iOS, uji Keychain dan App Attest di perangkat bertanda tangan, termasuk perubahan akun, pemulihan, kelengkapan ekstensi build, dan kompatibilitas kanal.

- [ ] **Android** · Pertahankan API `AndroidRasp.check()` dan `runIfAllowed`. Ulangi regresi pada kanal distribusi dengan sertifikat asli dan rotasi resmi.
- [ ] **Release** · Catat fingerprint publik dari sumber rilis tepercaya, cocokkan dengan kanal distribusi dan simpan checksum AAR. Jangan memasukkan kunci privat. Tinjau kompatibilitas API 24–27.
- [ ] **QA** · Terapkan uji yang sama pada aplikasi pemilik. Hitung pemanggilan callback dan jumlah mutasi server secara terpisah.
- [ ] **Backend** · Tulis uji kepemilikan N8 sebelum mengubah handler. Identitas berasal dari sesi terverifikasi. Tinjau semua jalur operasi yang sama. Hubungkan lifecycle sesi login, rotasi, kedaluwarsa dan logout ke sumber identitas otoritatif di setiap layanan. Ulangi uji T06 dengan permintaan yang sedang diproses.
- [ ] **Security dan Produk** · Tentukan tindakan yang harus ditahan, opsi pemulihan, kanal yang didukung, toleransi salah blokir, biaya latensi dan pemilik keputusan rollback.

## Kontrak antarkomponen yang diusulkan

1. Aplikasi meminta konteks transaksi dari backend. Backend mengikat ID operasi sekali pakai, batas waktu, jenis aksi dan objek ke sesi pengguna.
2. Aplikasi menjalankan pemeriksaan lokal tepat sebelum operasi. Jika tertahan, tampilkan pemulihan dan jangan kirim operasi. Library tidak menghentikan proses.
3. Untuk aksi yang mewajibkan attestasi, adapter memperoleh bukti platform yang terikat konteks dan isi aksi. Kirim bukti bersama operasi melalui TLS. Pisahkan adapter dari AAR inti agar pengguna fitur lokal tetap dapat memasang satu AAR tanpa dependensi Play.
4. Server memverifikasi bukti, sesi, otorisasi objek dan aturan bisnis. Konsumsi ID operasi dan perubahan data secara atomik. Percobaan ulang dengan ID sama tidak boleh menggandakan transaksi.
5. Hasil server berupa `ALLOW`, `DENY`, `STEP_UP` atau `RETRY_LATER`. Tiga hasil terakhir tidak mengubah data. Setelah pemulihan, periksa kembali konteks dan bukti. Batasi retry dengan tenggat. Jika status transaksi tidak diketahui, baca hasil berdasarkan ID operasi sebelum mencoba lagi.

## Peluncuran dan pemulihan

- Mulai dari pengujian internal. Amati sinyal baru tanpa melonggarkan otorisasi dan kontrol yang sudah berlaku. Bandingkan rasio salah blokir terkonfirmasi, bukti tidak tersedia, crash dan latensi p95 per versi terhadap baseline.
- Usulan perluasan setelah persetujuan pemilik risiko adalah 5%, 25%, lalu seluruh pengguna yang memenuhi syarat. Tetapkan ambang, durasi observasi dan volume minimum sebelum pilot. Hentikan ekspansi bila bukti belum cukup.
- Jika muncul mutasi tanpa izin atau transaksi ganda, hentikan pilot dan tahan alur terdampak. Bila terjadi regresi kompatibilitas, kembalikan kebijakan server ke versi aman terakhir dan siapkan build aplikasi dengan SDK sebelumnya. Uji kembali otorisasi objek setelah rollback.
- Rilis menyertakan AAR berversi, checksum, daftar perubahan API, dukungan OS, hasil pengujian, risiko residual dan panduan pemulihan. Distribusi publik memerlukan keputusan pemilik proyek.

## Pekerjaan terpisah yang tetap mendesak

Tim backend perlu menguji rotasi kunci, pembatasan laju, perlindungan OTP dan pencabutan sesi pada layanan yang digunakan aplikasi. Pekerjaan ini dapat berjalan bersamaan dengan integrasi SDK.
