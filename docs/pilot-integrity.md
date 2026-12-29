# Pilot integritas transaksi Android

Gunakan [AAR inti](../README.md) untuk keputusan lokal dan pengikatan aksi. Adapter Google Play merupakan source opsional untuk aplikasi konsumen. Backend referensi Python/SQLite menunjukkan batas transaksi N8 dengan data sintetis. Tidak ada server yang otomatis dijalankan atau kredensial yang tertanam.

## Persiapan kanal Play

1. Hubungkan aplikasi dan proyek Cloud yang disetujui tim rilis sesuai [panduan Play Integrity Standard](https://developer.android.com/google/play/integrity/standard). Gunakan application ID, sertifikat app signing aktif dan batas versi yang benar untuk kanal itu. Simpan kredensial layanan hanya pada server.
2. Salin [PlayTokenProvider.kt](../integrations/play/PlayTokenProvider.kt) ke source set aplikasi yang memakai Play. Tambahkan `implementation("com.google.android.play:integrity:1.7.0")` di samping AAR. Versi ini sudah dikompilasi pada fixture minSdk 24. AAR inti tidak membawa Google Play.
3. Siapkan `PlayTokenProvider.prepare(applicationContext, cloudProjectNumber)` satu kali di worker thread. Simpan provider pada lingkup aplikasi. Persiapan dan permintaan memakai batas tunggu masing-masing 60 dan 15 detik. Bila persiapan gagal, tahan operasi wajib bukti dan tampilkan pemulihan. Bila provider kedaluwarsa, siapkan ulang secara terkendali tanpa mengulang mutasi otomatis.
4. Untuk kanal yang tidak memakai Play, sepakati kontrol alternatif bersama pemilik risiko. Contoh backend ini memakai kebijakan khusus Play dan menolak aplikasi tanpa pengakuan dan lisensi Play.

## Kontrak pilot

| Langkah | Perilaku |
|---|---|
| Konteks operasi | Middleware mengautentikasi sesi. Server memeriksa kepemilikan item, menerbitkan ID acak sekali pakai dan menyimpan kaitannya dengan subjek, referensi sesi dan item selama 120 detik. |
| Payload | Aksi tetap `cart.remove`. Body berisi byte ASCII ID item sintetis 1–128 karakter dari alfabet `A-Z a-z 0-9 _ -`. Jangan menambah newline, JSON atau ID pemilik. |
| Ikatan bukti | Hash SHA-256 heksadesimal huruf kecil atas UTF-8 `librarysecurity-v1`, LF, nama aksi, LF, ID operasi, LF, lalu body persis. Hash dihitung ulang di server. |
| Pengiriman | Gunakan TLS. Kirim ID operasi dan token sebagai metadata terpisah dari body. Redaksi keduanya pada log dan tracing. Jangan gunakan query string untuk token. |
| Hasil | Hanya `ALLOW` dari server setelah commit menandakan mutasi berhasil. `DENY` menolak, `STEP_UP` menahan untuk verifikasi tambahan, `RETRY_LATER` menahan saat layanan tidak tersedia. |

### Pemakaian SDK

Contoh fungsi berikut dipanggil di worker thread dengan provider yang telah dipersiapkan. `stillCurrent` harus membaca status sesi dan lifecycle yang aman diakses lintas thread. Gunakan satu instance operasi untuk semua pemicu dari konfirmasi yang sama.

```kotlin
import dev.librarysecurity.ActionOutcome
import dev.librarysecurity.AndroidRasp
import dev.librarysecurity.IntegrityAction
import dev.librarysecurity.IntegrityTokenProvider

fun submitRemoval(
    guard: AndroidRasp,
    provider: IntegrityTokenProvider,
    attempt: IntegrityAction,
    stillCurrent: () -> Boolean,
    transport: (String, ByteArray, String) -> Unit,
): ActionOutcome = attempt.submit(guard, provider, stillCurrent, transport)

// Buat setelah menerima operationId dari server.
// val attempt = IntegrityAction(operationId, "cart.remove", itemId.toByteArray())
```

- `IntegrityAction` menyalin body, membatasi satu percobaan per instance, memeriksa RASP sebelum meminta bukti dan memeriksa ulang sebelum penyerahan ke transport.
- `LOCAL_DENIAL`, `PROOF_UNAVAILABLE`, `CANCELLED` dan `ALREADY_ATTEMPTED` tidak menjalankan transport pada pemanggilan tersebut. `SUBMITTED` hanya menandai callback selesai. Periksa hasil server sebelum menampilkan sukses.
- Bila transport melempar exception, exception diteruskan. Cek status operasi dengan sesi yang sama sebelum mencoba kembali. Backend tetap bertanggung jawab atas idempotensi lintas instance, proses dan perangkat.

## Backend referensi

Setelah verifikasi dasar, server dapat menilai sinyal App Access Risk tambahan. Lihat [panduan paket](../README.md) untuk kontrol tahap 4. Mode bawaan hanya mengamati sinyal tambahan. Jika diwajibkan, sinyal berisiko atau tidak tersedia menghasilkan `STEP_UP`.

Di folder `integrations/backend/`, [cart.py](../integrations/backend/cart.py) memegang transaksi dan [play.py](../integrations/backend/play.py) memeriksa bukti. Contoh komposisi memakai konfigurasi server tepercaya dan penyedia access token Google yang dikelola backend.

```python
from cart import CartService, Session, initialize
from play import PlayVerifier, google_decode

def configure(db_path, package, signing_sha256, minimum_version, access_token):
    initialize(db_path)
    policy = PlayVerifier(
        package, frozenset(signing_sha256), minimum_version,
        lambda app, token: google_decode(app, token, access_token()),
    )
    return CartService(db_path, policy)
```

`signing_sha256` adalah kumpulan fingerprint aktif dalam format heksadesimal tanpa pemisah. `access_token()` memasok kredensial layanan berumur pendek. Implementasi memakai HTTPS ke endpoint resmi Google. Verifikator memeriksa paket dan hash, umur bukti, pengakuan aplikasi, versi, seluruh sertifikat aktif, lisensi dan verdict perangkat. Lihat [format verdict resmi](https://developer.android.com/google/play/integrity/verdicts).

Gunakan instance hasil `configure` sebagai `cart`. Hubungkan `issue(session, body)`, `submit(session, operation, body, token)` dan `applied(session, operation)` ke handler aplikasi yang sesuai. Status negatif tidak membuktikan permintaan sebelumnya sudah berhenti diproses. Hindari menerbitkan ID baru saat hasil lama belum diketahui.

`CartService` mengecek pemilik saat penerbitan dan saat mutasi. Decoding terjadi di luar lock database. Klaim ID dan penghapusan item dilakukan di transaksi yang sama. Kegagalan otorisasi membatalkan klaim. Observer opsional menerima satu enum keputusan per hasil. Gunakan antrean nonblocking tanpa data pengguna. Gangguan observer tidak mengubah hasil operasi.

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

### Batas sebelum produksi

- Backend contoh hanya menghapus item sintetis. Integrasikan ke handler dan database sebenarnya. Gunakan ID objek yang tidak didaur ulang, validasi sesi aktif termasuk pencabutan saat commit, serta pembatasan laju, retensi dan pembersihan operasi sesuai kebijakan layanan.
- Tetapkan kebijakan versi, rotasi sertifikat, batas waktu, penanganan perangkat yang tidak didukung, fallback verifikasi, serta prosedur saat Google tidak tersedia. Nilai ambang di contoh adalah asumsi pilot.
- Uji token nyata pada kanal Play dengan backend berizin dan perangkat fisik. SDK tidak menyimpulkan status root, emulator atau hook spesifik dari verdict umum.
- Tes lokal menggunakan penyedia bukti sintetis dan respons Google tiruan. Jangan menghubungkan fixture atau decoder tiruan ke jalur distribusi.

## Verifikasi yang bisa diulang

Perintah build berikut berlaku untuk checkout source lengkap. Untuk menguji backend saja dari ZIP, jalankan `python3 -m unittest discover -s integrations/backend` di direktori hasil ekstraksi.

Set `ANDROID_HOME`, gunakan JDK 17 dan Python 3.10+. Dari root jalankan salah satu perintah berikut.

```sh
python3.15 tools/verify_sdk.py
python3.15 tools/verify_sdk.py --consumer
python3.15 tools/verify_sdk.py --play --emulator emulator-5554
```

Ganti serial dengan emulator uji khusus. `--consumer` membangun aplikasi sementara memakai AAR lokal dan R8. `--play` ikut mengompilasi adapter. Hanya `--emulator` memasang dan menjalankan fixture. Skrip membuat sertifikat uji sementara, memeriksa XML, memverifikasi APK, lalu menghapus fixture setelah eksekusi. Gunakan `--offline` jika dependensi telah tersedia. Untuk tes instrumentasi terpisah, ikuti [prosedur uji](SECURITY-VERIFICATION.md).

Bukti checksum tersimpan di `dist/LibrarySecurity.aar.sha256` setelah verifikasi berhasil. Jalankan ulang verifikasi setiap kali AAR dibuat ulang. Checksum lokal hanya membandingkan isi berkas dengan hasil pemeriksaan tersebut.
