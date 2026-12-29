# glowing-sniffle

**LibrarySecurity** merupakan library Runtime Application Self-Protection (RASP) untuk aplikasi Android dan iOS. Aplikasi memilih operasi yang dilindungi. Backend memverifikasi bukti integritas, sesi aktif, dan hak akses pengguna sebelum menyimpan perubahan.

**Pilot 0.1.0-pilot.2** · Repositori ini memuat source kedua library, contoh integrasi, backend referensi dan pengujian. Bangun artefak dari source untuk pengujian internal.

[Panduan Android](docs/integrasi-android.md) · [Panduan iOS](ios/README.md) · [Backend Play](docs/pilot-integrity.md) · [Matriks kontrol](docs/RASP-CONTROL-MATRIX.md) · [Verifikasi](docs/SECURITY-VERIFICATION.md)

| Platform | Paket | Fitur pilot |
|---|---|---|
| Android API 24+ | AAR Kotlin | Pemeriksaan identitas aplikasi dan status debug, perlindungan UI, kebijakan WebView, integrasi Play Integrity opsional |
| iOS 15+ | Swift Package | Registrasi kunci App Attest, penyimpanan ID kunci di Keychain, dan assertion per operasi |

## Build dan verifikasi

Untuk Android, siapkan JDK 17, Android SDK Platform 34 dan Build Tools 34.0.0. Atur `ANDROID_HOME` atau `sdk.dir` di `local.properties`. Jalankan dari root proyek.

```sh
./gradlew :security:check :security:lintRelease :security:exportAar
```

AAR tersedia di `dist/LibrarySecurity.aar`. Untuk menguji konsumen R8, adapter Play dan backend sekaligus, jalankan `python3 tools/verify_sdk.py --bundle` dengan Python 3.10+ dan `ANDROID_HOME`.

Untuk iOS, gunakan folder [ios/](ios/) langsung di Xcode atau buat ZIP source dengan `python3 tools/package_ios.py`. Ikuti [langkah verifikasi iOS](ios/README.md#verifikasi) untuk pengujian Swift dan backend Python 3.12.

## Integrasi Android

Salin `LibrarySecurity.aar` ke `app/libs/` dan tambahkan `implementation(files("libs/LibrarySecurity.aar"))` ke blok `dependencies` aplikasi Kotlin. Ambil application ID dan fingerprint SHA-256 sertifikat app signing dari konfigurasi rilis tepercaya.

```kotlin
import dev.librarysecurity.AndroidRasp

val guard = AndroidRasp(applicationContext, expectedAppId, setOf(releaseCertSha256))
worker.execute {
    val report = guard.runIfAllowed { submitOrder() }
    if (!report.allowed) runOnUiThread { showBlockedState() }
}
```

Cuplikan menunjukkan alur keputusan. Jalankan pemeriksaan di worker thread dan perbarui UI di main thread. Build debug akan ditahan oleh kebijakan ini. Otorisasi dan integritas transaksi tetap diperiksa backend.

### Kebijakan WebView

Batasi tujuan navigasi pada host HTTPS yang disetujui. Periksa ulang target pengalihan di aplikasi.

```kotlin
import dev.librarysecurity.WebViewPolicy

val policy = WebViewPolicy(navigationHosts = setOf("shop.example.org"))
policy.loadIfAllowed(webView, url)
```

## Integrasi iOS

Tambahkan folder yang memuat `Package.swift` sebagai paket lokal di Xcode dan pilih produk `LibrarySecurity`. Konfigurasikan App Attest untuk App ID konsumen dan samakan lingkungan dengan server. Gunakan satu `AppAttestClient` per akun dan instalasi.

## Batas pengujian

Pengujian lokal menggunakan bukti sintetis. Sebelum rilis, uji aplikasi bertanda tangan pada perangkat fisik dengan layanan Play Integrity atau App Attest serta backend yang digunakan aplikasi.
