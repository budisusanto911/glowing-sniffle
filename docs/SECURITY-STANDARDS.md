# Standar keamanan LibrarySecurity

Dokumen kerja berdasarkan lampiran pengguna *Additional Security Standards for Android and iOS RASP* v1.0. Gunakan bersama [matriks kontrol](RASP-CONTROL-MATRIX.md). Pemetaan ini merupakan usulan rekayasa. Tidak ada klaim sertifikasi.

## Kriteria penerimaan yang diusulkan

1. Aksi sensitif harus memiliki pemilik, aset, keputusan lokal, aturan server dan skenario pemulihan yang terdokumentasi. Server selalu memeriksa sesi dan izin per objek.
2. Bukti yang wajib tetapi tidak tersedia menahan aksi terkait. Berikan jalur pemulihan yang jelas. Jangan menyimpulkan perangkat disusupi hanya dari kegagalan layanan.
3. Rahasia layanan tetap di backend. Simpan kunci perangkat sesuai kebutuhan platform. Pisahkan lingkungan, rencanakan rotasi dan uji pemulihan.
4. Telemetri keamanan harus dibatasi pada tujuan yang disetujui. Hindari token, sidik jari unik perangkat, ID pengguna, URL lengkap dan bukti attestasi mentah.
5. Setiap klaim kemampuan harus merujuk ke kontrol, artefak, pengujian, tanggal, hasil dan batas cakupan. Bukti lokal dan produksi dicatat terpisah.

## Referensi dan penggunaannya

| Referensi | Keputusan proyek dan bukti |
|---|---|
| [OWASP MASVS Resilience](https://mas.owasp.org/MASVS/11-MASVS-RESILIENCE/) dan [MASTG](https://mas.owasp.org/MASTG/) | Kelompokkan kontrol integritas platform, anti-tampering dan ketahanan analisis. Pilih prosedur relevan per platform dan rekam versi saat pengujian. |
| [Mobile Top 10](https://owasp.org/www-project-mobile-top-10/), [MASWE](https://mas.owasp.org/MASWE/) dan [CWE](https://cwe.mitre.org/) | Klasifikasikan risiko dan kelemahan yang sudah memiliki bukti. Pisahkan dugaan dan duplikat. |
| [MITRE ATT&CK Mobile](https://attack.mitre.org/matrices/mobile/) dan [NIST Mobile Threat Catalogue](https://pages.nist.gov/mobile-threat-catalogue/) | Buat daftar skenario risiko, dampak dan cakupan deteksi. Katalog ancaman pada lampiran dirujuk ke penerbitnya, NIST. |
| [Android Security](https://developer.android.com/privacy-and-security), [Play Integrity](https://developer.android.com/google/play/integrity/standard), [Apple Platform Security](https://support.apple.com/guide/security/welcome/web) dan [App Attest](https://developer.apple.com/documentation/devicecheck/validating-apps-that-connect-to-your-server) | Tentukan kontrak bukti masing-masing platform dan verifikasi server. Uji jalur perangkat yang tidak didukung. |
| [OWASP SAMM](https://owaspsamm.org/), ISO/IEC 27001 dan 27034 | Tim Security memetakan tanggung jawab, review perubahan, risiko dan bukti siklus pengembangan. |
| FIPS 140-3, ISO/IEC 15408 dan PCI DSS 4.0.1 | Tim kepatuhan menetapkan apakah evaluasi modul kriptografi, produk atau lingkungan pembayaran masuk lingkup. Bila berlaku, dokumentasikan versi, cakupan dan bukti evaluasi yang relevan. |

Gunakan status **belum dinilai**, **sebagian**, **terverifikasi pada lingkup tertentu**, atau **di luar lingkup dengan alasan**. Setiap pengecualian mencatat pemilik risiko, alasan, kontrol kompensasi dan tanggal tinjau ulang.
