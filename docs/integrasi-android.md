# Integrasi Android

## Tambahkan AAR

Setelah menjalankan `./gradlew :security:exportAar`, integrasikan ke aplikasi Kotlin dengan menyalin `dist/LibrarySecurity.aar` ke `app/libs/` lalu menambah dependensi berikut di `app/build.gradle.kts`.

```kotlin
dependencies {
    implementation(files("libs/LibrarySecurity.aar"))
}
```

AAR lokal memerlukan Kotlin stdlib di aplikasi. Gunakan aplikasi dengan minSdk minimal 24. Aplikasi pemilik WebView menyediakan permission internet bila dibutuhkan. Tinjau dependensi dan uji integrasi sebelum distribusi.

## RASP sebelum aksi sensitif

Inisialisasi sekali dengan konteks aplikasi, application ID yang diharapkan dan sidik jari SHA-256 sertifikat rilis tepercaya. Ambil dari konfigurasi penandatangan yang dikelola tim rilis. Untuk Play App Signing, gunakan sertifikat **app signing** yang menandatangani distribusi ke pengguna. Upload key dapat berbeda. Lihat [Android App Signing](https://developer.android.com/studio/publish/app-signing).

```kotlin
import android.content.Context
import android.os.Handler
import android.os.Looper
import dev.librarysecurity.AndroidRasp
import java.util.concurrent.Executor

class ProtectedCheckout(
    context: Context,
    productionAppId: String,
    signingCertificateSha256: String,
    private val worker: Executor,
) {
    private val guard = AndroidRasp(
        context,
        expectedPackageName = productionAppId,
        expectedSignerSha256 = setOf(signingCertificateSha256),
    )
    private val main = Handler(Looper.getMainLooper())

    fun submit(sendToServer: () -> Unit, onBlocked: () -> Unit) {
        worker.execute {
            val report = guard.runIfAllowed { sendToServer() }
            if (!report.allowed) main.post { onBlocked() }
        }
    }
}
```

`worker` harus menjalankan operasi di luar thread UI. Ikat callback ke lifecycle aplikasi dan tangani kesalahan transaksi di sisi pemanggil. `runIfAllowed` menjalankan blok secara sinkron sekali ketika lolos. Exception dari blok diteruskan ke pemanggil. Tidak ada retry atau penghentian proses. `check()` mengembalikan snapshot untuk diagnostik. Jangan memakai ulang hasil lama untuk mengizinkan operasi baru.

| Temuan | Arti dan tindak lanjut |
|---|---|
| `PACKAGE_MISMATCH` | Application ID berbeda dari konfigurasi rilis. Periksa varian. |
| `SIGNER_MISMATCH` | Himpunan sertifikat aktif tidak cocok persis. Cocokkan dengan jalur distribusi resmi. |
| `SIGNER_UNAVAILABLE`, `CHECK_UNAVAILABLE` | Bukti lokal tidak tersedia. Aksi diblokir. Sediakan pemulihan tanpa melewati pemeriksaan. |
| `DEBUGGABLE_BUILD`, `TEST_ONLY_BUILD` | Flag paket mengizinkan debug atau instalasi khusus tes. Gunakan kandidat rilis untuk menguji jalur sukses. |
| `DEBUGGER_ATTACHED` | Android melaporkan debugger aktif saat pemeriksaan. |
| `CLEARTEXT_PERMITTED` | Kebijakan proses mengizinkan trafik tanpa TLS. Periksa juga pengecualian domain di XML rilis. |

Gunakan fingerprint heksadesimal 64 karakter, boleh berupa 32 pasang dengan pemisah titik dua. Jangan menghitung nilai **yang diharapkan** dari aplikasi terpasang. Konfigurasi kosong atau malformed ditolak saat konstruksi. Untuk APK dengan beberapa penandatangan simultan, berikan semua fingerprint aktif. Pada API 28+ library mengambil penandatangan terkini dari [SigningInfo](https://developer.android.com/reference/android/content/pm/SigningInfo). Pada API 24–27 library memakai `GET_SIGNATURES`. Riwayat rotasi bukan daftar alternatif yang diizinkan. Rencanakan uji per kanal dan versi OS sebelum rotasi, khususnya bila Play mendistribusikan sertifikat berbeda.

**Cakupan proteksi.** Pemeriksaan lokal memberi sinyal saat dipanggil. Kode pada perangkat bisa dimodifikasi. [Integrasi Play opsional](pilot-integrity.md) menyediakan pengikatan aksi, adapter dan verifikator backend referensi. Belum ada deteksi khusus root, emulator atau hook. Untuk aksi bernilai tinggi, ikat permintaan ke aksi menggunakan `requestHash` dan verifikasi token Play Integrity di backend bila memakai distribusi Play. Lanjutkan otorisasi, pemeriksaan kepemilikan dan pencegahan transaksi ganda di server. Lihat [alur Play Integrity](https://developer.android.com/google/play/integrity/standard) dan [NetworkSecurityPolicy](https://developer.android.com/reference/android/security/NetworkSecurityPolicy).

## Lindungi layar sensitif

Panggil di thread UI sebelum konten tampil. Pilih jendela khusus dan tombol konfirmasi yang relevan.

```kotlin
import dev.librarysecurity.SensitiveUi

SensitiveUi.protect(window, confirmButton)
```

`FLAG_SECURE` berlaku pada seluruh jendela sampai dilepas aplikasi atau jendela dihancurkan. `filterTouchesWhenObscured` berlaku per view dan membantu menolak sentuhan yang tertutup overlay. Untuk view konfirmasi khusus, gabungkan `super.onFilterTouchEventForSecurity(event) && !SensitiveUi.isObscured(event)` di override `onFilterTouchEventForSecurity`. Helper membaca flag overlay parsial mulai API 29 dan perlu dipanggil eksplisit. Uji aksesibilitas dan overlay nyata secara terpisah. Ini tidak menjamin pencegahan semua bentuk rekaman. Rujuk [proteksi activity Android](https://developer.android.com/security/fraud-prevention/activities) dan [tapjacking](https://developer.android.com/privacy-and-security/risks/tapjacking).

## Batasi navigasi

Gunakan daftar terkecil yang memenuhi kebutuhan fitur. Pisahkan halaman transaksi dan halaman lain bila memiliki tingkat kepercayaan berbeda. Setiap entri wajib berupa nama DNS ASCII lengkap tanpa skema, wildcard, path atau port. Host dibandingkan tanpa membedakan kapital. Subdomain belum mendapat izin sampai ditambahkan secara eksplisit.

```kotlin
import android.webkit.CookieManager
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import dev.librarysecurity.WebViewPolicy

fun openTrustedPage(view: WebView, url: String): Boolean {
    val policy = WebViewPolicy(setOf("shop.example.org"))
    view.settings.apply {
        javaScriptEnabled = false
        allowFileAccess = false
        allowContentAccess = false
        mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
    }
    CookieManager.getInstance().setAcceptThirdPartyCookies(view, false)
    view.webViewClient = object : WebViewClient() {
        override fun shouldOverrideUrlLoading(
            view: WebView,
            request: WebResourceRequest,
        ): Boolean = !policy.allowsNavigation(request.url.toString())
    }
    return policy.loadIfAllowed(view, url)
}
```

Gunakan contoh pada WebView khusus yang baru, di thread UI. Bila aplikasi sudah memiliki client, gabungkan pemeriksaan dengan callback yang ada. Pada penolakan, tampilkan keadaan aman tanpa memuat URL mentah. Hindari log URL lengkap. Biarkan validasi TLS platform aktif.

- `allowsNavigation` memeriksa skema HTTPS, host yang cocok persis dan port bawaan atau `:443`. Nilai `true` dari `loadIfAllowed` berarti panggilan diteruskan ke WebView. Keberhasilan pemuatan halaman dipantau terpisah.
- Validasi URL asli juga di titik masuk intent, notifikasi dan router. Jangan mengubah URL setelah pemeriksaan. Parameter seperti tujuan redirect, jenis transaksi serta path perlu validasi sesuai kontrak fitur.
- `shouldOverrideUrlLoading` tidak menerima setiap permintaan, termasuk pemanggilan `loadUrl` oleh aplikasi dan POST. Terapkan kebijakan redirect dan CSP di server, terutama `form-action`, `frame-src` dan `connect-src` sesuai kebutuhan. Uji sumber daya eksternal, unduhan, jendela baru dan alur pembayaran secara terpisah. [Android WebViewClient](https://developer.android.com/reference/android/webkit/WebViewClient#shouldOverrideUrlLoading(android.webkit.WebView,%20android.webkit.WebResourceRequest)) menjelaskan cakupan callback.
- Untuk konten yang tidak dipercaya, pisahkan dari WebView bersesi. Tinjau [validasi URI Android](https://developer.android.com/privacy-and-security/risks/unsafe-uri-loading) dan [risiko akses file](https://developer.android.com/privacy-and-security/risks/webview-unsafe-file-inclusion).

## Sesi web

Utamakan `Set-Cookie` dari backend setelah pertukaran kode sekali pakai. Bila kontrak integrasi memerlukan jembatan native, aktifkan dengan `sessionHost` eksplisit. Pakai sesi web pendek yang diterbitkan server khusus untuk host tersebut. Jangan memasukkan JWT aplikasi, nomor anggota, password atau OTP.

```kotlin
val policy = WebViewPolicy(
    navigationHosts = setOf("shop.example.org", "help.example.org"),
    sessionHost = "shop.example.org",
)
```

Gunakan instance yang sama pada callback navigasi. Panggil `policy.setSessionCookie(url, webSession) { success -> … }` dari thread UI. Input yang ditolak menghasilkan `false` seketika. Penulisan yang diteruskan menggunakan callback [CookieManager](https://developer.android.com/reference/android/webkit/CookieManager). Hanya saat sukses, layar masih aktif dan sesi masih sesuai, jalankan `policy.loadIfAllowed(webView, url)` dengan URL yang sama. Bila gagal, jangan buka halaman dengan sesi lama.

| Properti | Kontrak prototipe |
|---|---|
| Tujuan tulis | Hanya `https://shop.example.org/` pada contoh. URL host bantuan boleh dibuka tetapi permintaan penulisan cookie ke sana ditolak. |
| Nama dan nilai | `__Host-Session` dengan nilai opaque 1–3800 karakter dari alfabet `A-Z a-z 0-9 _ -`. Batas format ini tidak mengukur entropi atau validitas sesi. |
| Atribut | `Secure`, `HttpOnly`, `SameSite=Strict`, `Path=/`, tanpa `Domain`. Backend mengatur masa berlaku dan pencabutan. |
| Logout | Cabut sesi di server dan panggil `policy.clearSessionCookie { success -> … }`. Tunggu hasilnya sebelum beralih akun. Tangani kegagalan sebagai sesi yang belum bersih. |

Cookie dipakai bersama oleh WebView dalam profil yang sama dan tidak dibatasi berdasarkan port. Kebijakan ini hanya mengontrol penulisan melalui API library. Server dan kode lain masih dapat membuat cookie. Hindari penggunaan profil bersesi untuk konten luar. Pakai instance kebijakan yang sama di thread UI. Bila logout terjadi saat penulisan berlangsung, callback login mengembalikan false dan penghapusan menunggu penulisan selesai. Penulisan lain ditolak selama operasi berlangsung. Aplikasi tetap perlu mengoordinasikan instance lain, menangani kegagalan dan mencabut sesi di server. `SameSite=Strict` dapat memengaruhi callback lintas situs. Uji kembali alur pembayaran. [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) menjadi acuan atribut cookie.

## Pemeriksaan rilis

1. Ambil manifest aplikasi **hasil merge** dan resource XML jaringan yang benar-benar dipilih oleh varian rilis yang sama. Gunakan XML teks terurai. Jangan memasukkan APK, AAB, XML biner atau manifest library ke alat.
2. Untuk komponen internal nyatakan `android:exported="false"`. Tinjau setiap launcher, alias, callback, service, receiver dan provider yang harus dapat diakses dari luar. Validasi otorisasi, state dan data inputnya.
3. Periksa asal komponen debug transitif di laporan manifest merger. Hapus dari source set rilis dengan `tools:node="remove"` pada nama kelas lengkap yang ditemukan, atau gunakan versi SDK yang tidak menyertakannya. Periksa kembali hasil merge. Lihat [panduan manifest merger](https://developer.android.com/build/manage-manifests).
4. Kaitkan `android:networkSecurityConfig` ke resource rilis dengan `base-config cleartextTrafficPermitted="false"`. Pisahkan pengecualian debug ke `src/debug/`. Lihat [contoh XML](../examples/release/res/xml/network_security_config.xml) dan [panduan konfigurasi Android](https://developer.android.com/privacy-and-security/security-config).
5. Jalankan pemeriksa berikut dari root proyek dengan path lokal dan nama kelas lengkap yang sudah ditinjau. Ulangi opsi `--allow-exported` untuk setiap komponen publik yang sah. Jika tidak ada, hilangkan opsi tersebut.

```sh
python3.15 tools/check_release.py \
  --manifest "$MERGED_RELEASE_MANIFEST" \
  --network-config "$RELEASE_NETWORK_XML" \
  --allow-exported org.example.shop.MainActivity
```

Kode keluar `0` berarti kedua XML lolos aturan alat, `1` berarti ada pelanggaran, dan `2` berarti input tidak bisa dinilai. Baseline ini sengaja meminta atribut exported eksplisit dan konfigurasi jaringan dengan nama resource yang cocok. Periksa semua varian resource yang relevan. Alat tidak menjalankan resource merger, memverifikasi isi APK, atau memastikan kedua file berasal dari build yang sama.

Sebelum menutup temuan, simpan identitas kandidat rilis, hasil cek manifest dan hasil pengujian alur sah maupun ditolak. Uji validasi sesi, logout, pergantian akun, callback pihak ketiga dan perilaku saat offline di aplikasi konsumen.
