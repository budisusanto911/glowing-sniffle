# glowing-sniffle

**LibrarySecurity** adalah library Runtime Application Self-Protection (RASP) untuk Android dan iOS. Aplikasi memanggil SDK di titik yang ingin dilindungi, misalnya saat pengguna mengonfirmasi penghapusan item keranjang. Untuk operasi yang memerlukan bukti integritas, backend memeriksa bukti, sesi, dan hak akses sebelum menyimpan perubahan.

**Versi 0.1.0-pilot.2** · [Cara pakai Android](#cara-pakai-android) · [Cara pakai iOS](#cara-pakai-ios) · [Integrasi backend](#integrasi-backend) · [Verifikasi](#verifikasi)

## Di mana LibrarySecurity sudah digunakan?

Implementasi yang bisa diverifikasi saat ini ada di **proyek uji dalam repositori ini**. Belum ada penggunaan di aplikasi produksi yang terkonfirmasi.

| Proyek atau lingkungan | Bagian yang sudah diimplementasikan | Bukti dan batas pengujian |
|---|---|---|
| [Aplikasi uji Android `org.example.raspsmoke`](tools/consumer/SmokeActivity.kt) | AAR dipasang di aplikasi terpisah. `SmokeActivity` menjalankan pemeriksaan RASP, proteksi tombol, kebijakan WebView, dan simulasi `cart.remove`. | Build rilis R8 berhasil. Di emulator Android 13 (API 33), aksi sah terkirim sekali. Pengiriman ulang dan sertifikat yang salah ditolak. Token Play masih sintetis. |
| [Contoh konsumen Swift](ios/Verification/Consumer.swift) | `ProtectedCart` memakai `AppAttestClient` untuk registrasi kunci dan pengiriman bukti per operasi. | Integrasi Swift Package Manager diuji di macOS. Build iOS dan App Attest pada aplikasi bertanda tangan di iPhone masih perlu diuji. |
| [Backend Android](integrations/backend/cart.py) dan [backend iOS](ios/Backend/app_attest.py) | Dua contoh Python/SQLite untuk memeriksa sesi, pemilik item, bukti integritas, dan pemakaian ulang ID operasi. | Tes lokal dengan akun dan bukti sintetis mencakup logout saat verifikasi, perubahan pemilik, dan permintaan bersamaan. |

## Cara pakai Android

### 1. Bangun dan pasang AAR

Gunakan aplikasi Kotlin dengan **minSdk 24+**. Untuk membangun library, siapkan JDK 17, Android SDK Platform 34, dan Build Tools 34.0.0. Atur `ANDROID_HOME` atau `sdk.dir` di `local.properties`.

```sh
git clone https://github.com/budisusanto911/glowing-sniffle.git
cd glowing-sniffle
./gradlew :security:exportAar
```

Salin `dist/LibrarySecurity.aar` ke `app/libs/` di proyek aplikasi. Tambahkan dependensi berikut di `app/build.gradle.kts`, lalu lakukan Gradle Sync.

```kotlin
dependencies {
    implementation(files("libs/LibrarySecurity.aar"))
}
```

### 2. Lindungi aksi sebelum request dikirim

Buat [AndroidRasp](security/src/main/kotlin/dev/librarysecurity/AndroidRasp.kt) sekali dengan application ID dan seluruh fingerprint SHA-256 sertifikat penandatangan aktif dari konfigurasi rilis tepercaya. Untuk Play App Signing, gunakan sertifikat **app signing** yang menandatangani APK pengguna. Fingerprint boleh memakai pemisah titik dua.

```kotlin
import android.content.Context
import dev.librarysecurity.AndroidRasp

class ProtectedCheckout(
    context: Context,
    expectedAppId: String,
    signingFingerprints: Set<String>
) {
    private val guard = AndroidRasp(
        context.applicationContext, expectedAppId, signingFingerprints
    )

    // Panggil dari worker thread saat pengguna mengonfirmasi pesanan.
    fun submit(sendToServer: () -> Unit): Boolean {
        val report = guard.runIfAllowed { sendToServer() }
        return report.allowed
    }
}
```

Dari aplikasi, panggil `checkout.submit { orderApi.submitOrder() }` di worker thread. `checkout` adalah instance `ProtectedCheckout` dan `orderApi` milik aplikasi. Jika hasilnya `false`, callback tidak dijalankan. Tampilkan status tertahan di UI. Jika `true`, pemeriksaan lokal lolos. Tunggu konfirmasi server sebelum menampilkan pesanan berhasil.

**Uji dengan build rilis bertanda tangan.** Guard menahan build debuggable, sertifikat yang tidak cocok, dan kegagalan membaca bukti. Lihat [panduan integrasi Android](docs/integrasi-android.md) untuk konfigurasi dan penanganan kegagalan.

### 3. Pilih perlindungan tambahan

| Kebutuhan | Pemakaian di aplikasi |
|---|---|
| Layar atau tombol sensitif | Panggil [`SensitiveUi.protect(window, confirmButton)`](security/src/main/kotlin/dev/librarysecurity/SensitiveUi.kt) di UI thread sebelum menampilkan konten. |
| WebView | Buat [`WebViewPolicy`](security/src/main/kotlin/dev/librarysecurity/WebViewPolicy.kt) dengan `navigationHosts = setOf("shop.example.org")`. Ganti host contoh dengan host yang disetujui. Panggil `policy.loadIfAllowed(webView, url)` dan periksa juga pengalihan. |
| Bukti Play Integrity | Ikuti [panduan Play](docs/pilot-integrity.md) untuk memasang [adapter opsional](integrations/play/PlayTokenProvider.kt). Gunakan [`IntegrityAction.submit`](security/src/main/kotlin/dev/librarysecurity/IntegrityAction.kt) untuk mengikat bukti ke operasi dan byte request. Adapter dipasang terpisah dari AAR. |

## Cara pakai iOS

1. Gunakan **iOS 15+ dan Swift 5.7+**. Setelah clone, tambahkan folder [`ios/`](ios/) yang berisi [Package.swift](ios/Package.swift) sebagai local package di Xcode. Pilih produk `LibrarySecurity` untuk target aplikasi.
2. Aktifkan App Attest untuk App ID aplikasi dan samakan lingkungan dengan backend. Contoh `ProtectedCart` membuat [`AppAttestClient`](ios/Sources/LibrarySecurity/AppAttestClient.swift) untuk satu akun dan instalasi.
3. Salin [Consumer.swift](ios/Verification/Consumer.swift) ke target aplikasi untuk memakai contoh di bawah. Ganti `com.example.cart` dengan Bundle ID rilis. Siapkan `accountScope` berupa ID akun internal yang stabil dan tidak sensitif. Buat `transport` yang mengimplementasikan `CartTransport` melalui HTTPS dengan sesi pengguna. `ProtectedCart` dan `CartTransport` hanya tersedia di file contoh.

```swift
import LibrarySecurity

// Di fungsi async throws, buat dan simpan satu instance per sesi.
let cart = try ProtectedCart(accountScope: accountScope, api: transport)

// Gunakan satu attempt untuk satu konfirmasi pengguna.
let attempt = try await cart.prepare(itemID: "item-42")
let decision = try await cart.submit(attempt)
```

Hanya `.allow` yang menandakan perubahan berhasil disimpan. Jika terjadi error atau keputusan lain, tahan aksi. Jika respons terputus, cek status `attempt.operationID` sebelum mencoba lagi. Lihat [contoh penanganan keputusan dan pemulihan kunci](ios/README.md).

## Integrasi backend

Contoh kedua platform melindungi operasi `cart.remove`. Aplikasi menyediakan transport dan autentikasi. Backend referensi berjalan sebagai kode Python dalam layanan milik tim, tanpa server HTTP bawaan.

1. **Saat login**, middleware mendaftarkan sesi terverifikasi melalui `cart.sessions.start(session, expires_at=...)` dengan waktu kedaluwarsa absolut dalam detik Unix. Hubungkan rotasi dan logout ke [registri sesi](integrations/backend/session_registry.py).
2. **Saat konfirmasi**, backend memeriksa pemilik item dan menerbitkan ID operasi sekali pakai yang berlaku 120 detik. Aplikasi mengirim bukti bersama ID operasi dan byte ID item yang sama.
3. **Saat menyimpan perubahan**, backend memverifikasi [token Play](integrations/backend/play.py) atau [assertion App Attest](ios/Backend/app_attest.py), lalu mengecek ulang sesi dan pemilik item dalam transaksi yang sama dengan penghapusan. Tampilkan sukses hanya setelah server mengembalikan `ALLOW`.

## Verifikasi

Jalankan dari root repositori. Untuk perintah Python Android, gunakan Python 3.10+ dan atur `ANDROID_HOME`.

| Tujuan | Perintah |
|---|---|
| Unit test, lint, dan build AAR | `./gradlew :security:check :security:lintRelease :security:exportAar` |
| Uji backend Android, alat keamanan, dan build konsumen R8 dengan adapter Play | `python3 tools/verify_sdk.py --bundle` |
| Buat ZIP source iOS | `python3 tools/package_ios.py` |
| Uji Swift di Mac dengan Xcode | `swift test --package-path ios` |
| Uji backend iOS dengan Python 3.12 dan uv | `(cd ios/Backend && uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover)` |

Sebelum rilis, uji aplikasi bertanda tangan di perangkat fisik dengan layanan Play Integrity atau App Attest asli dan backend yang akan digunakan.

[Matriks kontrol](docs/RASP-CONTROL-MATRIX.md) · [Prosedur pengujian](docs/SECURITY-VERIFICATION.md) · [Rencana implementasi](docs/IMPLEMENTATION-PLAN.md)
