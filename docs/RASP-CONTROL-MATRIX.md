# Matriks kontrol RASP

Status mengacu pada [pilot dan pengujian lokal](IMPLEMENTATION-PLAN.md#kemajuan-lokal). Nomor R1–R4 mengacu ke [MASVS-RESILIENCE-1 sampai 4](https://mas.owasp.org/MASVS/11-MASVS-RESILIENCE/). ID T merujuk [prosedur uji proyek](SECURITY-VERIFICATION.md). [Pilot lokal](pilot-integrity.md) menggunakan data sintetis.

| ID | Kemampuan dan temuan | Status SDK | Target, pemilik dan batas klaim | Acuan | Uji |
|---|---|---|---|---|---|
| C01 | Integritas aplikasi dan anti-tampering #4/N5 | Sebagian | Android memeriksa paket dan penandatangan aktif. Validasi rotasi dan kanal distribusi. Belum memverifikasi seluruh isi proses. | R2 | T01 |
| C02 | Debug dan respons runtime #24/N5 | Sebagian | Android menahan callback saat ada flag atau debugger terdeteksi. Uji perangkat dan UI pemulihan. | R4 | T02 |
| C03 | Root, emulator dan integritas perangkat #24 | Simulasi verdict | Mode OBSERVE dan REQUIRE untuk App Access Risk diuji dengan data sintetis. Ukur cakupan dan salah blokir perangkat nyata. Hasil tersebut tidak membuktikan deteksi root atau emulator spesifik. | R1 | T07, T09 |
| C04 | Anti-hooking dan perubahan runtime #4/#24 | Belum | Security mengevaluasi kontrol distribusi dan bukti independen terkait manipulasi runtime. Catat celah tanpa mengklaim semua hook terdeteksi. | R2, R4 | T09 |
| C05 | Obfuscation | Konsumen R8 diuji lokal | Release meninjau optimasi dan penyamaran kode di build akhir aplikasi serta kompatibilitas API publik. | R3 | T05 |
| C06 | Attestasi Android | Sebagian | Adapter dikompilasi. Hash dan keputusan server diuji lokal. Uji kanal Play asli tertunda. | R1, R2 | T07 |
| C07 | Proteksi UI dan sesi web N1/N2 | Tersedia lokal | Mobile menguji seluruh jalur masuk, callback, lifecycle dan perpindahan akun pada aplikasi. | MASVS-PLATFORM | T03, T04 |
| C08 | Jaringan dan komponen #16/#27/#31/N4 | Sebagian | Release memeriksa manifest gabungan dan konfigurasi efektif, termasuk komponen transitif. | MASVS-NETWORK, PLATFORM | T05 |
| C09 | Otorisasi dan respons transaksi N8 dan #10 | Diuji di SQLite referensi | Kedua pilot memeriksa pemilik objek dan sesi aktif saat commit, menolak rotasi dan pencabutan sesi lama serta mencegah mutasi ganda. Perlu integrasi layanan identitas. | OWASP API1 | T06 |
| C10 | Kunci dan kriptografi #5/#14/#22/N6 | Belum | Security dan pemilik layanan menginventarisasi kunci, kebutuhan Android Keystore atau Keychain, rotasi dan migrasi protokol lama. | MASVS-CRYPTO | T10 |
| C11 | Pemantauan ancaman | Sebagian | `RaspMonitor` lokal, observer keputusan dan kategori risiko backend opsional. Operasional dan Privacy menilai pengiriman sinyal minimal, retensi dan respons insiden. | ATT&CK Mobile | T08 |
| C12 | Secure SDLC | Sebagian | `tools/verify_sdk.py --bundle` mengotomasi tes, lint, inspeksi AAR, inventaris runtime dan paket checksum. Integrasi CI aplikasi dan review dependensi masih diperlukan. | SAMM, ISO 27034 | T05, T10 |
| C13 | iOS, jailbreak dan App Attest | Sebagian | [Swift Package dan server pilot](../ios/README.md) mengikat bukti per instalasi dan aksi. Perlu uji perangkat, versi build dan kanal asli. Indikator jailbreak belum diimplementasikan. | R1, R2, Apple | T06, T08, T11 |

Pindahkan status hanya bila bukti memenuhi [standar proyek](SECURITY-STANDARDS.md). Catat kanal distribusi, OS dan versi SDK untuk menghindari generalisasi hasil satu emulator ke seluruh populasi.
