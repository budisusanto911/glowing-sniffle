# LibrarySecurity Android · Pilot internal

Paket uji untuk Android API 24 ke atas. Build referensi memakai Kotlin 1.9.22, compileSdk 34 dan JDK 17. Lihat `release.json` untuk versi, checksum AAR, dependensi runtime inti yang di-resolve Gradle dan jenis pemeriksaan yang dijalankan. Uji lokal menggunakan bukti Play sintetis. Belum ada klaim deteksi root, hook atau sertifikasi.

**Migrasi pilot.2** · Daftarkan sesi dengan backend sesuai bagian migrasi di `docs/pilot-integrity.md` sebelum menerbitkan operasi. Sesi lama tanpa registrasi ditolak. API AAR tetap sama.

## Instalasi

Di folder hasil ekstraksi, periksa `shasum -a 256 -c SHA256SUMS`. Cocokkan checksum ZIP dengan catatan tepercaya tim rilis. Checksum tanpa sumber tepercaya tidak membuktikan asal file.

1. Salin `LibrarySecurity.aar` ke `app/libs/` aplikasi Kotlin. Di blok `dependencies` tambahkan `implementation(files("libs/LibrarySecurity.aar"))`. Pastikan Kotlin stdlib tersedia.
2. Siapkan application ID dan fingerprint SHA-256 sertifikat app signing dari konfigurasi rilis tepercaya. Isi semua signer simultan. Jangan memakai sertifikat yang dihitung dari aplikasi saat runtime sebagai nilai harapan.
3. Panggil guard pada worker thread tepat sebelum transaksi. Build debug ditahan. Tangani penolakan di UI tanpa menjalankan ulang aksi otomatis.

```kotlin
import dev.librarysecurity.AndroidRasp
import dev.librarysecurity.RaspMonitor

val metrics = RaspMonitor()
val guard = AndroidRasp(applicationContext, expectedAppId, setOf(releaseSha256))
    .monitoredBy(metrics)

worker.execute {
    val result = guard.runIfAllowed { submitOrder() }
    if (!result.allowed) runOnUiThread { showBlockedState() }
}
```

Otorisasi dan verifikasi akhir tetap berada di backend. Untuk integrasi Play, lihat `docs/pilot-integrity.md` dan source `integrations/play/PlayTokenProvider.kt`. Backend Python/SQLite hanya contoh. Seluruh source backend, pengujian dan kredensial layanan harus tetap di sisi server.

## Perubahan API dan pengukuran

- Konstruktor publik lama `AndroidRasp` tetap tersedia. `monitoredBy` mengembalikan guard baru yang memakai kebijakan sama. Guard asal tidak terpengaruh.
- `metrics.snapshot()` mengembalikan `checks`, `denied`, jumlah per `findings`, `latencySamples` dan `p95Micros`. Satu pemeriksaan bisa menghasilkan beberapa temuan. `IntegrityAction` yang sukses menjalankan dua pemeriksaan. Jangan mengartikan jumlah pemeriksaan sebagai jumlah transaksi.
- p95 menghitung durasi pemeriksaan lokal untuk maksimal 256 sampel terbaru dengan metode nearest rank. Tanpa sampel, hasilnya null. Durasi jaringan dan decoding Play tidak masuk angka ini.
- `metrics.drain()` mengambil snapshot lalu mengosongkan penghitung secara atomik. Gunakan pada akhir periode pengukuran. SDK tidak menyimpan identitas, token atau payload dalam monitor dan tidak melakukan ekspor otomatis.

## Sinyal aplikasi lain pada backend Play

Aktifkan verdict App Access Risk untuk aplikasi uji yang sesuai sebelum mempertimbangkan kebijakan wajib. Periksa [panduan verdict Google](https://developer.android.com/google/play/integrity/verdicts). Ketersediaan dan arti sinyal bergantung perangkat, profil dan aksesibilitas. Uji latensi dan dampak pada pengguna sah.

Di backend referensi, pilih mode dari konfigurasi layanan tepercaya. Jangan membaca pilihan mode dari klien. Contoh memakai instance `PlayVerifier` bernama `policy` yang telah dikonfigurasi sesuai panduan pilot.

```python
from dataclasses import replace
from play import AccessMode

observing = replace(policy, access_mode=AccessMode.OBSERVE)
enforcing = replace(policy, access_mode=AccessMode.REQUIRE)
```

| Data Google setelah pemeriksaan dasar lolos | Status observasi | OBSERVE | REQUIRE |
|---|---|---|---|
| Hanya label instalasi | NO_ACTIVE_SIGNAL | Lanjut | Lanjut |
| Kemampuan menangkap layar, mengendalikan atau membuat overlay | ACTIVE_SIGNAL | Lanjut | STEP_UP |
| Verdict tambahan kosong, belum dievaluasi atau tidak dikenali | UNAVAILABLE | Lanjut | STEP_UP |

OBSERVE merupakan default kompatibel dengan pilot awal. Mode ini hanya mengamati sinyal tambahan. Kedua mode tetap mewajibkan integritas perangkat, pengakuan aplikasi, lisensi, ikatan permintaan, otorisasi objek dan pencegahan mutasi ganda. `STEP_UP` menahan transaksi sampai pemulihan yang disetujui tersedia. Sinyal aktif belum membuktikan penyalahgunaan.

`observe_access` opsional hanya menerima enum `AccessRisk` setelah pemeriksaan dasar lolos. Gunakan penghitung atau antrean nonblocking. Kegagalan callback tidak mengubah keputusan. Angka ini bukan hitungan keseluruhan permintaan karena penolakan dasar tidak melewati callback. Gunakan observer keputusan `CartService` untuk hasil akhir.

## Evaluasi kandidat

`python3 tools/evaluate_pilot.py hasil.csv --aar LibrarySecurity.aar` membaca CSV berlabel independen dan hanya mencetak agregat. Python 3.10+ diperlukan. Header persisnya adalah `aar_sha256,control,expected,result,latency_ms`.

Gunakan checksum heksadesimal AAR yang diuji. Pilih kontrol `app_identity`, `device_integrity`, `app_access`, `runtime`, `root` atau `hook`. Masukkan `ALLOW` atau `HOLD` sebagai keputusan yang seharusnya terjadi menurut penilai. Catat hasil aktual `ALLOW`, `DENY` atau `STEP_UP`. Bila keputusan tidak bisa diukur, gunakan `UNAVAILABLE`. Catat waktu respons dalam milidetik bulat nonnegatif. Pisahkan data per kanal, versi aplikasi dan periode. Hindari kolom pengenal tambahan.

Hasil membedakan salah blokir, aksi berisiko yang lolos, penahanan tepat dan observasi tidak tersedia. p95 per kontrol memakai seluruh durasi pada CSV. Tanpa bukti independen untuk root atau hook, biarkan kategori itu tidak terukur. Dilarang menyimpulkan keduanya dari hilangnya verdict Play. Ringkasan ini bukan persetujuan rilis otomatis.

## Peluncuran dan rollback

1. Simpan AAR sebelumnya beserta checksum dan konfigurasi kebijakan aman terakhir. Uji lebih dulu di kanal internal dengan token asli. Sepakati minimum sampel, ambang salah blokir, toleransi gangguan serta latensi dengan pemilik produk. Jangan memperluas distribusi selama ambang belum disepakati.
2. Gunakan OBSERVE untuk menilai sinyal tambahan. Bandingkan keputusan dengan kelompok pengguna sah. Aktifkan REQUIRE bertahap hanya untuk alur dan perangkat yang sudah divalidasi.
3. Hentikan perluasan jika volume bukti turun, salah blokir meningkat, atau latensi melampaui ambang. Jika masalah berasal dari kebijakan tambahan, kembalikan konfigurasi backend ke OBSERVE jika itu baseline aman yang disetujui. Ulangi tes otorisasi lintas akun dan bukti salah. Jangan mematikan otorisasi dasar.
4. Jika masalah ada pada SDK, pulihkan AAR serta pemanggilan API versi sebelumnya, bangun ulang aplikasi, dan uji paket sebelum distribusi ulang. AAR terpasang tidak berganti dari jarak jauh. Jika ada mutasi tanpa izin atau ganda, tahan operasi terdampak sampai akar masalah diperbaiki.
