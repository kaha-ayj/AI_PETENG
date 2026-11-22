# Tahap 1 — Kontrak API dan Validasi Berkas

## Tujuan

Menyediakan kontrak API yang stabil sebelum model CNN dihubungkan ke endpoint.

## Endpoint

### Health check

```http
GET /health
```

Endpoint ini hanya menunjukkan bahwa service dapat diakses. Kesiapan model sebaiknya dibedakan melalui endpoint readiness pada tahap integrasi.

### Analisis foto

```http
POST /api/v1/ai/validate
Content-Type: multipart/form-data
Authorization: Bearer <AI_SERVICE_TOKEN>  # diperlukan jika AI_SERVICE_TOKEN dikonfigurasi
```

Field upload yang digunakan: `image`.

Format yang diterima: JPEG, PNG, dan WebP; isi file harus cocok dengan MIME type. Batas keras: 10 MB (konfigurasi tidak dapat menaikkan batas ini).

## Response analisis sukses setelah model tersedia

Response aktual mencakup ID request yang dibuat oleh layanan AI. Backend juga mengirim `X-Request-ID` sebagai ID korelasi; keduanya dapat berbeda dan harus dapat ditautkan pada log.

```json
{
  "success": true,
  "request_id": "ai-request-id",
  "ai_status": "selesai",
  "photo_status": "layak_dinilai",
  "lighting_class": "redup",
  "confidence": 0.87,
  "model_version": "resnet18-peteng-v1",
  "message": "Foto berhasil dianalisis."
}
```

Response dapat memuat metadata tambahan seperti `filename` dan `size_bytes`. `success: true` dan `ai_status: selesai` hanya menyatakan analisis selesai; keputusan validasi serta status laporan tetap ditentukan Backend.

## Nilai status

`ai_status`:

- `selesai`
- `gagal`

`photo_status`:

- `layak_dinilai`
- `tidak_layak`

`lighting_class`:

- `terang`
- `redup`
- `gelap`
- `null`

Jika prediksi CNN adalah `bukan_jalan`, response memakai `ai_status: selesai`, `photo_status: tidak_layak`, dan `lighting_class: null`. Confidence yang tidak memadai untuk hasil yang konsisten menghasilkan HTTP 500 (`INFERENCE_FAILED`), bukan status tinjauan.

## Response error

Error menggunakan HTTP non-2xx dan dapat menyertakan ID request AI:

```json
{
  "success": false,
  "request_id": "ai-request-id",
  "ai_status": "gagal",
  "error_code": "INVALID_IMAGE",
  "message": "Isi file bukan gambar yang valid."
}
```

`request_id` adalah ID yang dibuat layanan AI dan tidak harus sama dengan header korelasi `X-Request-ID` dari Backend. Kegagalan teknis tidak menghasilkan `photo_status: tidak_layak`.

Kode awal yang perlu didukung:

- `UNSUPPORTED_MEDIA_TYPE`
- `EMPTY_FILE`
- `FILE_TOO_LARGE`
- `INVALID_IMAGE`
- `IMAGE_TOO_SMALL`
- `MODEL_UNAVAILABLE`
- `INFERENCE_FAILED`

## Aturan penting

- `success: true` berarti request berhasil diproses oleh service, bukan berarti laporan warga benar.
- Kegagalan teknis tidak boleh dikembalikan sebagai `photo_status: tidak_layak`.
- Foto yang tidak relevan tidak boleh dipaksa menjadi `gelap`.
- Nama file pengguna tidak boleh dijadikan path penyimpanan tepercaya.
- Validasi MIME type harus dilengkapi pemeriksaan format aktual dengan Pillow.

## Checklist tahap

- [x] Field upload `image` digunakan oleh layanan dan disepakati dengan backend Go.
- [x] Schema Pydantic tersedia.
- [x] Konfigurasi ukuran file dan model dipusatkan.
- [x] Validasi isi gambar ditambahkan.
- [x] Error response terstruktur tersedia.
- [ ] OpenAPI schema dan contoh request/response end-to-end selaras dengan implementasi, termasuk `request_id`.
- [x] Test endpoint dasar tersedia; cakupan seluruh kode error tetap perlu diverifikasi.
- [x] Autentikasi service-token ditegakkan pada endpoint AI jika `AI_SERVICE_TOKEN` dikonfigurasi; mode tanpa token hanya untuk pengembangan lokal.
- [x] Batas keras upload 10 MB diterapkan saat membaca file; konfigurasi tidak dapat menaikkan batas tersebut.
- [x] Format aktual gambar harus sesuai dengan MIME type yang dikirim.
