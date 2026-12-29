# LibrarySecurity untuk iOS

Swift Package pilot internal `0.1.0-pilot.2` untuk melindungi satu operasi sensitif dengan App Attest. Target awal iOS 15+, Swift 5.7+. Target macOS 12+ tersedia untuk tes lokal. Dukungan API di OS belum menjamin perangkat menghasilkan semua bukti yang diwajibkan server. Belum ada validasi di perangkat iOS bertanda tangan atau klaim deteksi jailbreak.

## Pasang di aplikasi

1. Jika menerima ZIP, cocokkan checksum dari kanal tepercaya, ekstrak, lalu jalankan `shasum -a 256 -c SHA256SUMS` di folder hasil ekstraksi.
2. Tambahkan folder berisi [Package.swift](Package.swift) sebagai local package di Xcode. Di repo ini foldernya `ios/`. Pilih produk `LibrarySecurity` untuk target aplikasi. Hanya `Sources/LibrarySecurity` yang masuk ke target library.
3. Aktifkan App Attest pada App ID konsumen dan sesuaikan [entitlement lingkungan](https://developer.apple.com/documentation/bundleresources/entitlements/com.apple.developer.devicecheck.appattest-environment). Samakan konfigurasi server dengan kanal penandatanganan.
4. Buat satu `AppAttestClient` untuk setiap pasangan akun dan instalasi. Ambil Bundle ID yang diharapkan dari konfigurasi rilis tepercaya. Gunakan ID lingkup akun acak dan stabil, hindari email, nomor HP atau token. Buat transport yang terikat ke sesi yang sama.

[Contoh integrasi lengkap](Verification/Consumer.swift) berisi protokol `CartTransport` dan `ProtectedCart` yang bisa diadaptasi di aplikasi. Ganti `com.example.cart` dengan Bundle ID aplikasi. Implementasikan transport melalui TLS dan gunakan identitas sesi terautentikasi di server. Simpan satu `attempt` untuk satu konfirmasi pengguna, termasuk saat tombol disentuh dua kali.

```swift
import LibrarySecurity

// Di fungsi async throws milik aplikasi. Gunakan ProtectedCart dari contoh.
let attempt = try await cart.prepare(itemID: "item-42")
let decision = try await cart.submit(attempt)
switch decision {
case .allow:      break  // server telah mengubah keranjang, muat ulang
case .deny:       break  // tahan aksi
case .stepUp:     break  // minta autentikasi tambahan
case .retryLater: break  // beri opsi mencoba nanti
}
```

Saat terjadi error, tahan aksi. Jangan memanggil endpoint tanpa bukti. Jika respons terputus, simpan `attempt.operationID` untuk rekonsiliasi melalui sesi yang sama. Nilai `false` dari `committed` berarti belum tercatat saat dibaca dan permintaan masih mungkin berjalan. Jangan otomatis mengulang transaksi.

## Kontrak dengan backend

[Implementasi Python 3.12 dan SQLite](Backend/app_attest.py) berjalan terpisah di server. Ia memerlukan database tersendiri dan middleware autentikasi milik aplikasi. Skema `items` ini hanya untuk fixture. Server menentukan App ID lengkap dari prefix dan bundle ID, lingkungan, kanal, serta daftar build yang disetujui. Periksa [panduan validasi Apple](https://developer.apple.com/documentation/devicecheck/validating-apps-that-connect-to-your-server) sebelum integrasi.

```python
from app_attest import AppAttestCart, Session

cart = AppAttestCart("pilot.sqlite", "12345ABCDE.com.example.cart",
                     production=True, category=4, versions={"42"})
# Bangun saat menangani request, dari middleware tepercaya.
session = Session(subject=principal.user_id, reference=principal.session_reference)
```

| Langkah | Tindakan server | Kontrak aplikasi |
|---|---|---|
| Registrasi | `challenge(session)` lalu `await register(session, challenge, key_id, proof)` | Jika `registeredKeyID()` kosong, panggil `register`. Kirim teks challenge persis seperti diterima. `confirm` hanya boleh mengembalikan `true` setelah server menyimpan kunci. |
| Persiapan | `issue(session, key_id, body)` memeriksa pemilik dan status kunci. `None` berarti ditolak. | `body` adalah byte UTF-8 ID item ASCII dari 1–128 huruf, angka, `-` atau `_`. Gunakan hasil server sebagai `operationID`. |
| Eksekusi | `remove(session, operation, body, key_id, assertion)` mengembalikan `ALLOW` atau `DENY`. | `submit` memeriksa sesi sebelum dan sesudah membuat assertion. Jangan membentuk ulang byte body. SDK juga mengenali `STEP_UP` dan `RETRY_LATER` dari layanan konsumen. |
| Pemulihan | `committed(session, operation)` memeriksa hasil untuk sesi asal. `revoke(session, key_id)` mencabut kunci. | Setelah pencabutan atau konfirmasi kunci invalid, jalankan `forgetRegistration()`. Registrasi ulang memerlukan challenge baru. |

Kedua challenge acak berlaku 120 detik. Kirim ID kunci Base64 standar yang diberikan Apple. Jika menggunakan JSON, Base64-kan nilai biner saat mengirim dan dekode ketat di server sebelum memanggil fungsi di atas. Jangan meneruskan sesi dari body. Hash registrasi adalah SHA-256 atas byte UTF-8 challenge. Hash aksi sama dengan kontrak Android, menggunakan 32 byte mentah di App Attest.

```text
SHA256(UTF8("librarysecurity-v1\ncart.remove\n" + operationID + "\n") + body)
```

- Server memeriksa rantai ke Apple App Attestation Root CA, nonce, App ID, ID kunci, lingkungan, counter, kanal dan build. Kebijakan ini mensyaratkan ekstensi bertanda tangan pada kedua tahap. Bukti tanpa ekstensi ditolak. Verifikasi kompatibilitas perangkat sebelum rollout. Contoh memakai kategori 4 untuk App Store. Uji TestFlight menggunakan 2 dan development menggunakan 3 dengan `production=False` di lingkungan terpisah.
- Server hanya menyimpan kunci publik terverifikasi, ID dan status kunci serta konteks transaksi yang dibutuhkan. Pengecekan pemilik, konsumsi operasi, kenaikan counter dan mutasi terjadi dalam satu transaksi. `observe` opsional hanya menerima kode keputusan. Jangan merekam challenge, identitas, body, assertion, receipt atau token di log.
- SDK menyimpan ID kunci setelah konfirmasi di Keychain `WhenUnlockedThisDeviceOnly`. Bila Apple mengembalikan `serverUnavailable`, instance yang sama memakai kembali kunci pada percobaan registrasi berikutnya. Tidak ada loop retry. Setelah instalasi ulang, migrasi atau kehilangan kunci, periksa status kunci dengan server dan ikuti [siklus kunci Apple](https://developer.apple.com/documentation/devicecheck/establishing-your-app-s-integrity).
- Untuk produksi, validasi ulang sesi saat commit, batasi ukuran request sebelum decoding, terapkan rate limit, retensi dan pembersihan challenge, rekonsiliasi registrasi yang terputus, serta pantau salah blokir. Evaluasi risiko receipt Apple secara terpisah. Pilot tidak mengimplementasikan HTTP, integrasi penyedia identitas, atau pemrosesan receipt.

### Migrasi backend pilot.2 · sesi aktif

Daftarkan sesi tepat satu kali setelah autentikasi independen berhasil. Middleware memasok subjek dan referensi unik nonrahasia dari server pada setiap permintaan. Jangan memakai token mentah atau data body. Referensi yang lama tidak boleh dipakai ulang, termasuk setelah logout.

```python
# Dalam handler login yang tepercaya, setelah autentikasi berhasil.
session = Session(principal.user_id, principal.session_reference)
cart.sessions.start(session, expires_at=principal.expires_at_unix_seconds)

# Saat layanan identitas merotasi sesi, gunakan referensi baru dari server.
updated = cart.sessions.rotate(session, new_server_reference)

# Saat logout selesai, seluruh rotasi dari login ini harus sudah dicabut.
cart.sessions.logout(updated)
```

Ketiga pemanggilan merupakan peristiwa terpisah. Waktu kedaluwarsa absolut dalam detik Unix tidak bertambah saat rotasi. Setelah rotasi, minta operasi baru dengan referensi aktif. Logout mencabut seluruh rangkaian referensi yang berasal dari login itu, termasuk bila rotasi mendahului pencabutan. Login independen tetap aktif. Sesi yang belum terdaftar, kedaluwarsa atau dicabut tidak dapat memulai aksi, menyelesaikan operasi tertunda atau membaca hasilnya.

Verifikasi bukti berlangsung di luar transaksi tulis. Server mengecek kembali sesi di transaksi yang menyimpan perubahan. Jika logout selesai dulu, aksi ditolak. Jika mutasi sudah tersimpan, logout tidak membatalkannya. Rekonsiliasi melalui keadaan keranjang terkini setelah autentikasi ulang. Untuk produksi, kaitkan alur ini ke penyimpanan sesi otoritatif, termasuk kedaluwarsa idle dan pencabutan di seluruh layanan. Jangan mengandalkan notifikasi logout yang tertunda. Rujuk [OWASP Session Management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

Pencabutan sesi berbeda dari pencabutan kunci perangkat. Untuk menghapus akses kunci yang hilang, jalankan prosedur pencabutan kunci dengan sesi aktif yang sah.

## Verifikasi

Dari direktori paket pada Mac dengan Xcode dan SDK terkait, jalankan perintah berikut. Perintah ketiga mengompilasi target iOS tanpa menandatangani aplikasi.

```sh
sh Verification/check.sh
swift test
xcodebuild -scheme LibrarySecurity -destination 'generic/platform=iOS' CODE_SIGNING_ALLOWED=NO build
cd Backend
uv run --python 3.12 --with-requirements requirements.txt python -m unittest discover -v
```

`check.sh` mengompilasi library, memeriksa contoh konsumen melalui API publik, lalu menjalankan skenario Swift dengan layanan dan penyimpanan sintetis. Tes Python memakai CA sementara khusus tes dan tanda tangan P-256 lokal. Tes juga memastikan konfigurasi asli menolak CA sintetis. Jangan masukkan CA uji ke layanan.

Sebelum rilis, jalankan T06, T08 dan T11 pada aplikasi uji bertanda tangan. Gunakan dua akun, kirim ulang operasi yang sama, pindahkan kepemilikan item, lakukan logout ketika bukti sedang dibuat dan coba setelah instalasi ulang. Uji perangkat tanpa dukungan, gangguan layanan, versi build terlarang, kunci dicabut dan counter lama. Catat jumlah pengiriman serta mutasi dan cek log tersanitasi. Bukti sintetik tidak menutup pengujian Keychain, distribusi atau App Attest asli.
