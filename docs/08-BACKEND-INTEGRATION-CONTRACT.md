# Kontrak Integrasi Backend Go dan AI PETENG

## Batas layanan

Kontrak ini mendefinisikan komunikasi internal:

```text
Backend Go → AI PETENG
```

Flutter dan Web Admin hanya berkomunikasi dengan Backend Go. Keduanya tidak memanggil layanan AI secara langsung.

## Alur laporan asinkron

1. Warga mengirim laporan beserta foto ke Backend Go.
2. Backend menyimpan laporan ke `public.laporan` dan progres awal ke `public.progres_laporan`.
3. Setelah laporan tersimpan, Backend mengirim respons sukses kepada Flutter. Respons ini berarti laporan berhasil disimpan; respons tersebut **bukan** tanda bahwa validasi AI selesai atau laporan sudah diterima/ditolak.
4. Setelah penyimpanan, Backend memulai validasi AI secara asinkron dan mengirim foto ke layanan AI.
5. Backend menerima dan memvalidasi response AI, menyimpan analisis AI dan hasil validasi backend, memperbarui status laporan, lalu menambahkan progres.
6. Flutter dan Web Admin membaca status serta hasil terbaru melalui endpoint Backend Go yang tersedia.

Implementasi asinkron Backend saat ini menggunakan goroutine tanpa antrean persisten. Jika proses Backend berhenti sebelum validasi selesai, tugas yang sedang berjalan dapat tertinggal atau hilang. Pemrosesan **tidak dijamin bertahan setelah restart**.

## Request Backend Go → AI PETENG

```http
POST /api/v1/ai/validate
Content-Type: multipart/form-data
Authorization: Bearer <service-token>   # jika service token dikonfigurasi
X-Request-ID: <request-id>
```

Field multipart wajib:

```text
image: binary image file
```

Format gambar dan batas ukuran mengikuti kontrak layanan AI yang berlaku. Nilai konfigurasi aktual perlu disamakan dengan kontrak layanan; jangan menganggap batas contoh sebagai batas operasional jika konfigurasi berbeda.

### Request ID

Satu request ID korelasi Backend harus stabil untuk satu operasi validasi, termasuk seluruh retry pada operasi tersebut. Request ID ini digunakan pada header `X-Request-ID`.

Layanan AI dapat mengembalikan `request_id` sendiri. Jika nilainya berbeda dari ID korelasi Backend, simpan keduanya secara terpisah dan gunakan untuk menautkan log Backend dengan log AI. Jangan menganggap ID dari response menggantikan ID korelasi yang dikirim Backend.

Status dukungan: klien Backend saat ini membuat ID baru per percobaan, sehingga kestabilan ID sepanjang retry **belum terpenuhi** dan merupakan pekerjaan implementasi.

**Pembaruan kesiapan layanan:** endpoint menegakkan `AI_SERVICE_TOKEN` jika dikonfigurasi; bila kosong, autentikasi tidak aktif dan mode tersebut hanya untuk pengembangan lokal. Batas upload keras 10 MB diterapkan saat membaca file, dan konfigurasi tidak dapat menaikkannya. Layanan juga menolak isi gambar yang format aktualnya tidak cocok dengan MIME type.

**Keputusan tahap 1:** kontrak field response dan arti setiap ID diselaraskan di `docs/01-API-CONTRACT.md` dan dokumen ini.

## Response layanan AI

Response analisis sukses mencakup field berikut:

```json
{
  "success": true,
  "request_id": "ai-request-id",
  "ai_status": "selesai",
  "photo_status": "layak_dinilai",
  "lighting_class": "redup",
  "confidence": 0.82,
  "model_version": "resnet18-peteng-v1",
  "message": "Foto berhasil dianalisis."
}
```

Field kontrak:

- `success`: menandakan request berhasil diproses oleh layanan AI.
- `request_id`: ID korelasi yang dikembalikan AI; dapat berbeda dari ID yang dikirim Backend.
- `ai_status`: status proses analisis AI, misalnya `selesai`.
- `photo_status`: kelayakan foto untuk dianalisis, saat ini `layak_dinilai` atau `tidak_layak`.
- `lighting_class`: klasifikasi pencahayaan jika foto layak dinilai; nilai yang digunakan adalah `terang`, `redup`, atau `gelap`, dan `null` untuk foto tidak layak.
- `confidence`: confidence analisis model, bukan keputusan bisnis laporan.
- `model_version`: versi model yang menghasilkan analisis.
- `message`: keterangan hasil analisis.

`success: true` dan `ai_status: selesai` menyatakan analisis selesai. Keduanya tidak berarti laporan otomatis benar, diterima, atau ditolak. Keputusan tersebut dibuat Backend berdasarkan aturan aplikasi.

Error HTTP, timeout, atau model tidak tersedia adalah kegagalan teknis validasi. Kegagalan teknis tidak boleh disamakan dengan `photo_status: tidak_layak`.

Layanan AI aktual juga dapat menyertakan metadata tambahan seperti `filename` dan `size_bytes`; field tersebut bukan hasil keputusan bisnis dan bukan bagian dari field analisis yang wajib disimpan oleh kontrak ini.

### Error layanan AI

| HTTP | Error code | Arti |
|---:|---|---|
| 400 | `UNSUPPORTED_MEDIA_TYPE` | Format file tidak didukung |
| 400 | `EMPTY_FILE` | File kosong |
| 400 | `INVALID_IMAGE` | Isi file bukan gambar valid |
| 400 | `IMAGE_TOO_SMALL` | Resolusi terlalu kecil |
| 400 | `INVALID_REQUEST` | Request tidak memenuhi struktur yang diperlukan |
| 413 | `FILE_TOO_LARGE` | File melebihi batas layanan |
| 500 | `INFERENCE_FAILED` | Inferensi gagal |
| 503 | `MODEL_UNAVAILABLE` | Model atau service belum siap |

Bentuk error yang dikirim AI dapat memuat `success: false`, `request_id`, `ai_status: gagal`, `error_code`, dan `message`. Backend memperlakukan status non-2xx, timeout, dan response sukses yang tidak valid sebagai kegagalan teknis validasi.

## Keputusan Backend dan pemetaan saat ini

Hanya Backend Go yang menerapkan aturan bisnis dan menentukan `validasi_ai.hasil_validasi` serta `laporan.status`. Hasil AI adalah analisis, bukan keputusan bisnis final.

| Hasil AI / pemrosesan | `validasi_ai.hasil_validasi` | `laporan.status` |
|---|---|---|
| `photo_status: layak_dinilai` dengan response valid | `valid` | `diterima` |
| `photo_status: tidak_layak` dengan response valid | `tidak_valid` | `ditolak` |
| Kegagalan teknis, timeout, atau response AI tidak valid | Tidak menghasilkan keputusan validasi final | `gagal_validasi` |

Pemetaan foto `tidak_layak` menjadi `tidak_valid` dan laporan `ditolak` adalah aturan aplikasi Backend saat ini, bukan keputusan bisnis yang diberikan AI. Kontrak ini tidak mendefinisikan status atau alur unggah ulang foto.

`photo_status: perlu_tinjauan` belum termasuk kontrak final yang disepakati. Nilai tersebut adalah response yang belum didukung: Backend tidak boleh diam-diam menganggapnya sebagai hasil final. Perlakukan sebagai response tidak valid, catat validasi sebagai gagal, dan gunakan `laporan.status = gagal_validasi` sampai pemetaan eksplisit disepakati.

## Penyimpanan dan struktur database Backend

Daftar kolom berikut mencerminkan struktur DDL yang dikonfirmasi untuk integrasi. Query repository Backend menggunakan kolom-kolom terkait. Constraint status pada DDL awal telah diperbarui untuk mengizinkan `gagal_validasi`; kesesuaian ini berlaku untuk database yang sudah berhasil menjalankan query perubahan tersebut.

### `public.laporan`

Menyimpan data laporan warga dan status bisnisnya:

- `id_laporan`
- `id_warga`
- `foto`
- `latitude`
- `longitude`
- `keterangan_lokasi`
- `kategori`
- `tingkat_kegelapan`
- `deskripsi`
- `status`
- `tanggal_laporan`
- `updated_at`

Status yang diizinkan oleh constraint database: `diajukan`, `diproses_ai`, `gagal_validasi`, `diterima`, `ditolak`, `diproses`, `selesai`.

- `diajukan`: laporan tersimpan, validasi AI belum dimulai.
- `diproses_ai`: validasi AI sedang berjalan.
- `gagal_validasi`: proses teknis validasi gagal; bukan hasil AI yang menyatakan foto tidak layak.
- `diterima`: hasil validasi Backend menerima laporan untuk tindak lanjut.
- `ditolak`: hasil validasi Backend menolak laporan sesuai pemetaan saat ini.
- `diproses` dan `selesai`: tahap tindak lanjut Dishub.

### `public.riwayat_hasil_ai`

Menyimpan response analisis AI:

- `id_riwayat_ai`
- `id_laporan`
- `request_id`
- `ai_status`
- `photo_status`
- `lighting_class`
- `confidence`
- `model_version`
- `pesan`
- `response_json`
- `tanggal_proses`

Backend tidak mengisi `tanggal_proses` secara eksplisit; kolom ini memakai default `now()` pada DDL.

### `public.validasi_ai`

Menyimpan hasil validasi yang dinormalisasi Backend:

- `id_validasi`
- `id_laporan`
- `hasil_validasi`
- `tingkat_kegelapan_ai`
- `cnn_confidence`
- `objek_terdeteksi`
- `catatan`
- `model_version`
- `tanggal_validasi`

Nilai `hasil_validasi` yang diizinkan database: `valid`, `tidak_valid`.

Constraint mengharuskan `tingkat_kegelapan_ai` bernilai 1–3 jika hasil `valid`, dan `NULL` jika hasil `tidak_valid`.

### `public.progres_laporan`

Menyimpan riwayat progres:

- `id_progres`
- `id_laporan`
- `id_dinas_perhubungan`
- `judul`
- `deskripsi`
- `foto_url`
- `tanggal_progres`

Backend menambahkan progres untuk laporan dibuat, AI mulai memvalidasi, hasil AI diterima/ditolak, atau proses validasi gagal.

### Hubungan data

- Response AI mentah/analisis disimpan di `public.riwayat_hasil_ai`.
- Keputusan validasi Backend disimpan di `public.validasi_ai`.
- Status bisnis terkini ada di `public.laporan.status`.
- Riwayat perubahan yang terlihat pengguna dicatat di `public.progres_laporan`.
- Skema saat ini tidak menyimpan `error_code` khusus; kegagalan teknis direpresentasikan oleh `laporan.status = gagal_validasi` dan progres kegagalan.

## API pembacaan Flutter dan Web Admin

Flutter dan Web Admin membaca hasil melalui Backend Go. Endpoint yang tersedia:

**Warga**

```http
GET /api/warga/laporan
GET /api/warga/laporan/{id_laporan}
```

**Dishub**

```http
GET /api/dinas/laporan
```

Semua endpoint memerlukan autentikasi dan role yang sesuai. Response dapat menyertakan `hasil_validasi_ai` jika hasil validasi sudah tersedia. Jika AI masih berjalan atau gagal sebelum menghasilkan validasi, field hasil tersebut dapat tidak tersedia; klien harus menggunakan `laporan.status` dan progres untuk menampilkan kondisi yang benar.

## Retry dan endpoint operasi validasi

Endpoint retry yang tersedia:

```http
POST /api/dinas/laporan/{id_laporan}/validasi-ai/retry
```

Retry hanya berlaku untuk laporan berstatus `gagal_validasi`. Respons retry berjalan sinkron terhadap percobaan tersebut, walaupun validasi yang dimulai setelah submit laporan berjalan asinkron.

Endpoint berikut juga tersedia untuk operasi/pengembangan Dishub dan bukan alur normal warga:

```http
POST /api/dinas/laporan/{id_laporan}/validasi-ai/mulai
POST /api/dinas/laporan/{id_laporan}/validasi-ai/proses
POST /api/dinas/laporan/{id_laporan}/validasi-ai/mock
GET  /api/dinas/laporan/{id_laporan}/validasi-ai
```

Endpoint mock bukan hasil AI nyata dan tidak boleh dianggap sebagai hasil validasi produksi.

## Acceptance criteria dan status verifikasi

Label status berikut membedakan implementasi yang teramati dari ketentuan kontrak:

- **Terimplementasi menurut audit kode**: perilaku ditemukan pada implementasi yang diperiksa; bukan pengganti pengujian runtime.
- **Didefinisikan kontrak**: perilaku wajib menurut dokumen ini, tetapi implementasi belum terbukti.
- **Belum diverifikasi / pekerjaan**: bukti implementasi atau pengujian belum tersedia, atau ditemukan ketidaksesuaian.

### Backend Go

- [x] **Terimplementasi menurut audit kode** — laporan disimpan sebelum pemrosesan AI; status awal dan progres awal dibuat.
- [x] **Terimplementasi menurut audit kode** — validasi otomatis setelah submit dijalankan secara asinkron menggunakan goroutine tanpa antrean persisten.
- [x] **Terimplementasi menurut audit kode** — Backend memetakan `layak_dinilai` menjadi `valid`/`diterima` dan `tidak_layak` menjadi `tidak_valid`/`ditolak`.
- [x] **Terimplementasi menurut audit kode** — data analisis AI dan keputusan validasi ditulis ke tabel masing-masing yang dijelaskan di atas.
- [ ] **Didefinisikan kontrak; belum diverifikasi sepenuhnya** — validasi field dan konsistensi response dilakukan sebelum keputusan bisnis ditetapkan. Response yang tidak didukung, termasuk `perlu_tinjauan`, gagal sebagai validasi dan tidak menghasilkan keputusan final.
- [ ] **Belum diverifikasi / pekerjaan** — kegagalan teknis dan timeout selalu menghasilkan `laporan.status = gagal_validasi` serta progres kegagalan pada seluruh jalur pemrosesan.
- [ ] **Belum terpenuhi menurut audit kode** — request ID korelasi stabil untuk seluruh retry pada satu operasi validasi. Implementasi yang diperiksa membuat ID baru per percobaan.
- [ ] **Didefinisikan kontrak; belum diverifikasi** — retry dibatasi pada laporan berstatus `gagal_validasi`.

### Layanan AI

- [x] **Terimplementasi menurut audit kode** — endpoint menerima multipart field `image` dan response analisis memiliki field utama yang didokumentasikan.
- [x] **Terimplementasi menurut audit kode** — error file, inferensi, dan ketersediaan model dibedakan dengan kode/status HTTP.
- [x] Endpoint memvalidasi service-token jika `AI_SERVICE_TOKEN` dikonfigurasi; tanpa token, autentikasi nonaktif dan mode itu hanya untuk pengembangan lokal. **Belum diverifikasi melalui test runtime.**
- [x] Batas keras 10 MB diterapkan dengan pembacaan paling banyak 10 MB + 1 byte; **belum diverifikasi melalui test runtime**.
- [x] Isi gambar harus cocok dengan MIME type; **belum diverifikasi melalui test runtime**.

### Flutter

- [x] **Terimplementasi menurut audit kode** — submit laporan dilakukan ke Backend, bukan langsung ke layanan AI.
- [ ] **Belum sesuai kontrak alur** — respons sukses submit harus ditampilkan sebagai laporan tersimpan/menunggu hasil, bukan otomatis sebagai laporan diterima. Audit menemukan Flutter mengartikan respons 2xx sebagai diterima.
- [ ] **Didefinisikan kontrak; belum diverifikasi** — status dan hasil terbaru dibaca dari endpoint Backend yang memerlukan autentikasi warga.

### Web Admin

- [x] **Terimplementasi menurut audit kode** — dashboard menggunakan Backend sebagai sumber data laporan.
- [ ] **Belum diverifikasi** — UI benar-benar menampilkan hasil AI terbaru dan progres dari endpoint yang tersedia; audit menemukan service terkait, tetapi tidak membuktikan seluruh alur UI.

### Observabilitas dan kegagalan

- [ ] **Didefinisikan kontrak; belum diverifikasi** — kedua request ID (korelasi Backend dan ID response AI bila berbeda) dapat ditautkan pada penyimpanan/log.
- [ ] **Belum terpenuhi menurut audit kode** — ID korelasi Backend stabil lintas retry.
- [x] **Didefinisikan kontrak dan sesuai prinsip implementasi** — kegagalan teknis tidak dipetakan menjadi `photo_status: tidak_layak`; kegagalan dicatat melalui status laporan dan progres, karena skema tidak memiliki kolom `error_code`.
- [x] **Didefinisikan kontrak** — tidak ada sistem atau alur unggah ulang foto dalam ruang lingkup kontrak ini.
- [ ] **Belum diverifikasi melalui pengujian end-to-end** — seluruh kombinasi sukses, foto tidak layak, file invalid, timeout, service/model tidak tersedia, retry, dan pemulihan status.
