# glowing-sniffle

**LibrarySecurity** adalah library Runtime Application Self-Protection (RASP) untuk Android dan iOS. Aplikasi memanggil SDK di titik yang ingin dilindungi, misalnya saat pengguna mengonfirmasi penghapusan item keranjang. Untuk operasi yang memerlukan bukti integritas, backend memeriksa bukti, sesi, dan hak akses sebelum menyimpan perubahan.

**Versi 0.1.0-pilot.2** · [Hasil pengujian](#hasil-pengujian) · [Cara pakai Android](#cara-pakai-android) · [Cara pakai iOS](#cara-pakai-ios) · [Integrasi backend](#integrasi-backend) · [Verifikasi](#verifikasi)

## Di mana LibrarySecurity sudah digunakan?

Implementasi yang bisa diverifikasi saat ini ada di **proyek uji dalam repositori ini**. Belum ada penggunaan di aplikasi produksi yang terkonfirmasi.

| Proyek atau lingkungan | Bagian yang sudah diimplementasikan | Bukti dan batas pengujian |
|---|---|---|
| [Aplikasi uji Android `org.example.raspsmoke`](tools/consumer/SmokeActivity.kt) | AAR dipasang di aplikasi terpisah. `SmokeActivity` menjalankan pemeriksaan RASP, proteksi tombol, kebijakan WebView, dan simulasi `cart.remove`. | Diuji pada emulator Android 13 (API 33) dengan token sintetis. Lihat [hasil uji rilis R8](#hasil-pengujian). |
| [Contoh konsumen Swift](ios/Verification/Consumer.swift) | `ProtectedCart` memakai `AppAttestClient` untuk registrasi kunci dan pengiriman bukti per operasi. | Integrasi Swift Package Manager diuji di macOS. Build iOS dan App Attest pada aplikasi bertanda tangan di iPhone masih perlu diuji. |
| [Backend Android](integrations/backend/cart.py) dan [backend iOS](ios/Backend/app_attest.py) | Dua contoh Python/SQLite untuk memeriksa sesi, pemilik item, bukti integritas, dan pemakaian ulang ID operasi. | Tes lokal dengan akun dan bukti sintetis mencakup logout saat verifikasi, perubahan pemilik, dan permintaan bersamaan. |

## Hasil pengujian

**29 Desember 2026 · Pilot 0.1.0-pilot.2** · [Source yang diuji (`a19cae3`)](https://github.com/budisusanto911/glowing-sniffle/tree/a19cae31b1ffdc951056cb683353ad7336e5ad12) · [Daftar kasus dan cuplikan hasil tes](docs/hasil-uji/a19cae3.md)

Pengujian lokal dimulai dari salinan bersih source. Di emulator Android 13, [aplikasi uji rilis](tools/consumer/SmokeActivity.kt) memanggil fungsi pengiriman **tepat satu kali**. Percobaan pertama menghasilkan `SUBMITTED`, pengulangan menghasilkan `ALREADY_ATTEMPTED`, dan sertifikat yang salah menghasilkan `LOCAL_DENIAL`.

| Pengujian | Hasil | Yang diperiksa |
|---|---|---|
| [Unit Android](security/src/test/kotlin/dev/librarysecurity/) | **32/32 lulus** per varian | Kasus yang sama pada debug dan release untuk RASP, integritas aksi, metrik, dan WebView |
| [Instrumentasi Android](security/src/androidTest/kotlin/dev/librarysecurity/) | **5/5 lulus** | Identitas APK, proteksi jendela, sentuhan tertutup, navigasi WebView, dan cookie pada emulator API 33 |
| [Build dan integrasi AAR](tools/verify_consumer.py) | **Lulus** | Lint debug dan release tanpa temuan. APK konsumen R8 dengan adapter Play berhasil dibangun, dipasang, dan dijalankan |
| [Backend Android](integrations/backend/test_cart.py) | **29/29 lulus** | Dua permintaan serentak untuk operasi yang sama menghasilkan satu `ALLOW` dan satu `DENY` |
| [Backend iOS](ios/Backend/test_app_attest.py) | **20/20 lulus** | Empat permintaan serentak menghasilkan satu `ALLOW` dan tiga `DENY`. Logout saat verifikasi menahan perubahan item dan counter |
| [Alat pemeriksaan](tools/) | **10/10 lulus** | Tujuh tes kebijakan XML rilis dan tiga tes evaluasi metrik pilot |

Kedua backend menjalankan lima [tes sesi](integrations/backend/test_session_registry.py) yang sama. Pengujian memakai bukti Play dan App Attest sintetis.

**Swift di macOS** · Pada pengujian sebelumnya, 11/11 skenario sintetis lulus melalui [runner Swift](ios/Verification/check.sh). Pengujian ini belum diulang pada commit di atas. Tes backend iOS tidak menguji aplikasi di iPhone.

<details>
<summary>SHA-256 AAR yang digunakan APK uji di emulator</summary>

```text
6cf0f6147b2447a18b17a3e85d2e56ed589b8aa2f2b6322c3b142461bc1cff96  LibrarySecurity.aar
```

Untuk membandingkan hasil build sendiri, jalankan `shasum -a 256 dist/LibrarySecurity.aar` dari root proyek. Hash ini mengidentifikasi artefak uji tersebut.

</details>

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
| Unit test backend Android dan alat secara terpisah | `python3 -m unittest discover -s integrations/backend -v` dan `python3 -m unittest discover -s tools -v` |
| Uji skenario Swift dengan layanan sintetis di Mac | `sh ios/Verification/check.sh` |
| Uji Swift di Mac dengan Xcode | `swift test --package-path ios` |
| Uji backend iOS dengan Python 3.12 dan uv | `(cd ios/Backend && uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover)` |

Untuk mengulang pengujian Android di emulator, gunakan satu emulator uji terpisah tanpa aplikasi `org.example.raspsmoke`. Setelah membangun AAR, cek serial dengan `adb devices` dan sesuaikan contoh berikut. Skrip kedua memasang, menjalankan, lalu menghapus APK uji.

```sh
export ANDROID_SERIAL=emulator-5554
./gradlew :security:connectedDebugAndroidTest
python3 tools/verify_consumer.py --play --emulator "$ANDROID_SERIAL"
```

Sebelum rilis, uji aplikasi bertanda tangan di perangkat fisik dengan layanan Play Integrity atau App Attest asli dan backend yang akan digunakan.

[Matriks kontrol](docs/RASP-CONTROL-MATRIX.md) · [Prosedur pengujian](docs/SECURITY-VERIFICATION.md) · [Rencana implementasi](docs/IMPLEMENTATION-PLAN.md)
