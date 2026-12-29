---
name: library-security
description: Terapkan dan uji mitigasi Android dan iOS di LibrarySecurity untuk RASP, Swift Package App Attest, pemeriksaan integritas paket, proteksi UI, WebView, cookie sesi, manifest rilis, dan cleartext. Gunakan juga untuk memetakan rekomendasi laporan keamanan ke pemilik dan bukti verifikasinya.
---

# Dari temuan ke kontrol Android dan iOS

Semua jalur relatif terhadap root LibrarySecurity. Baca `docs/RASP-CONTROL-MATRIX.md` untuk ID yang relevan. Jika tersedia, periksa juga `docs/temuan.md` dan `memories/decisions/security-rules.md` lokal.

1. Tentukan aset, titik masuk, operasi sensitif, dan pihak yang punya kendali. Bedakan versi yang direview, branch perbaikan, serta artefak yang benar-benar dirilis. Bila bukti bertentangan, pertahankan ketidakpastian dan sebutkan bukti yang dibutuhkan.
2. Buat kasus regresi dengan domain contoh dan sesi sintetis. Untuk URL, uji tujuan sah, domain yang mirip, userinfo, port, skema, dan pengalihan. Untuk cookie, pastikan penolakan menghasilkan nol penulisan dan callback gagal tidak membuka halaman.
3. Pilih tempat mitigasi.
   - **RASP, #4/#24/N5** — gunakan `AndroidRasp` untuk memeriksa identitas aplikasi dan membatasi callback aksi. Uji penandatangan sah, berbeda dan tidak tersedia. Bedakan sinyal lokal dari verifikasi server. Uji `SensitiveUi` pada jendela dan view milik aplikasi uji.
   - **N1/N2** — validasi URL utuh di `WebViewPolicy`, dengan izin cookie yang lebih sempit. Jangan gunakan data dari URL untuk memperluas host tepercaya. Periksa navigasi awal serta navigasi lanjutan di integrasi aplikasi.
   - **#16/#27/#31/N4/N5** — jalankan `tools/check_release.py` pada manifest gabungan dan resource efektif dari varian yang sama. Jika hanya tersedia contoh, laporkan sebagai uji alat. Jangan menambah pengecualian hanya agar tes hijau.
   - **iOS, C13** — baca `ios/README.md`. Jaga kesamaan vektor transaksi Android, Swift dan Python. Uji perubahan sesi saat registrasi serta submit, pemilik objek, counter dan pengiriman paralel. Pisahkan hasil fixture T06/T08/T11 dari bukti pada aplikasi bertanda tangan di perangkat.
   - **Backend dan cloud** — catat kriteria penerimaan pada pemilik yang benar. Untuk N8, minta pengujian otorisasi per objek dengan dua identitas sintetis di unit test backend. Identitas harus berasal dari sesi terverifikasi.
4. Gunakan perintah verifikasi di `README.md` yang relevan. Perubahan integrasi Android perlu bukti dari API Android. Uji Swift dan server iOS secara terpisah sesuai `ios/README.md`. Bila perangkat uji tidak tersedia, tandai verifikasi perangkat tertunda.
5. Laporkan ID, perubahan, hasil pengujian, risiko tersisa dan pemilik tindak lanjut. Perbarui `memories/tasks/` setelah perubahan substantif. Hanya nyatakan temuan tertutup jika ada bukti pada lingkup yang sama.
