# Sistem Deteksi Kekerasan (Violence Detection)

Aplikasi pemantauan dan deteksi kekerasan berbasis **Computer Vision (V-JEPA 2)** dengan arsitektur client-server:

* **Backend**: REST API, streaming MJPEG, Server-Sent Events (SSE), perekaman klip otomatis, manajemen pengguna (RBAC), dan notifikasi Telegram menggunakan **FastAPI** + **SQLModel (SQLite)**.
* **Frontend**: Aplikasi desktop menggunakan **CustomTkinter** dengan grafik probabilitas real-time, histogram distribusi probabilitas puncak, pemutar rekaman, uji video, serta manajemen kamera dan pengguna.

---

## Fitur Utama

* **Deteksi Langsung & Grafik Real-Time**: Streaming kamera multi-kolom dengan grafik garis probabilitas model per detik, garis ambang (`0.40`), indikator alarm visual, dan status koneksi kamera (*Aktif*, *Standby*, *Menghubungkan*, *Gagal terhubung*).
* **Riwayat, Statistik & Rekaman**:
  * Daftar kejadian kekerasan lengkap dengan thumbnail, durasi, dan pemutar klip video.
  * Histogram sebaran probabilitas puncak per kamera dengan filter rentang hari.
  * Pemutar rekaman berbasis rentang tanggal dan jam yang tersedia.
* **Uji Video (Playground)**: Simulasi analisis file video lokal dengan timeline segmen.
* **Manajemen Kamera**: Tambah dan hapus kamera RTSP dengan pilihan mode koneksi (*Saat ditonton* / *Selalu aktif*) serta kamera lokal.
* **Manajemen Pengguna & Hak Akses (RBAC)**: Tiga tingkat peran (`super_admin`, `admin`, `user`) dengan penugasan akses kamera per pengguna.
* **Notifikasi Telegram**: Mengirim snapshot dan ringkasan kejadian secara otomatis saat alarm aktif (opsional via konfigurasi environment).

---

## Struktur Proyek

```text
Tugas_OOP-main/
├── backend/
│   ├── app/
│   │   ├── main.py                  # Entry point FastAPI & lifespan
│   │   ├── core/                    # config, database, security, timeutil
│   │   ├── auth/                    # auth, access, roles, policy, seed
│   │   ├── detection/               # detection, alarm_state, violence_model,
│   │   │                            # violence_preprocess, event_store, state_stream
│   │   ├── media/                   # camera_stream, camera_url, clip_buffer,
│   │   │                            # recorder, segment_recorder
│   │   ├── notifications/           # notifier, telegram_api, telegram_messages
│   │   ├── models/                  # user, camera, detection (SQLModel & Pydantic)
│   │   └── routers/                 # auth, users, cameras, detection
│   ├── tests/                       # Unit & API tests (pytest)
│   ├── weights/vjepa2_config/       # Konfigurasi model V-JEPA 2
│   └── requirements.txt
└── frontend/
    └── app/
        ├── main.py                  # Entry point & App shell (routing + sidebar)
        ├── assets/                  # Logo aplikasi
        ├── config/                  # settings & theme
        ├── services/                # client, auth_api, users_api, cameras_api,
        │                            # detection_api, streams, async_runner
        ├── components/              # common, video, formatters, charts/
        └── pages/                   # login, playground, live/, history/,
                                     # users/, cameras/
```

---

## Prasyarat & Instalasi

Pastikan **Python 3.11+** sudah terpasang.

### 1. Instalasi Backend

```powershell
cd backend
pip install -r requirements.txt
```

> **Catatan:** Jika menggunakan GPU NVIDIA, sesuaikan instalasi `torch` di `requirements.txt` dengan versi CUDA Anda; jika hanya menggunakan CPU, gunakan wheel CPU.

### 2. Instalasi Frontend

```powershell
pip install customtkinter pillow requests opencv-python
```

---

## Cara Menjalankan

Jalankan **backend** dan **frontend** di dua terminal terpisah.

### 1. Jalankan Backend (Port 8001)

```powershell
cd backend
uvicorn app.main:app --reload --port 8001
```

Untuk menonaktifkan inferensi model sementara (misalnya saat pengujian UI di perangkat tanpa GPU):

```powershell
$env:DETECTION_ENABLED="0"
uvicorn app.main:app --reload --port 8001
```

### 2. Jalankan Frontend

```powershell
cd frontend/app
$env:API_BASE_URL="http://localhost:8001"
python main.py
```

*(Secara default `API_BASE_URL` mengarah ke `http://localhost:8000` jika tidak disetel.)*

---

## Akun Default (Seed)

Saat database pertama kali dijalankan, sistem otomatis membuat satu akun **Super Admin**:

* **Email**: `superadmin@example.com`
* **Password**: `ganti-password-ini`

Segera ubah password setelah berhasil login pertama kali.

---

## Variabel Environment Opsional

| Variabel | Default | Keterangan |
| --- | --- | --- |
| `API_BASE_URL` | `http://localhost:8000` | Alamat backend yang diakses frontend |
| `DETECTION_ENABLED` | `1` | `1` aktifkan model deteksi, `0` nonaktif |
| `RECORD_ENABLED` | `1` | `1` aktifkan perekaman segmen kamera |
| `VIOLENCE_THR_ON` | `0.4` | Ambang probabilitas pemicu alarm |
| `VIOLENCE_FP16` | `0` | `1` aktifkan half-precision (FP16) di GPU |
| `TELEGRAM_ENABLED` | `1` | `1` aktifkan notifikasi Telegram |
| `TELEGRAM_BOT_TOKEN` | \- | Token bot Telegram |
| `TELEGRAM_CHAT_ID` | \- | ID chat tujuan notifikasi |
| `SUPERADMIN_EMAIL` | `superadmin@example.com` | Email akun seed awal |
| `SUPERADMIN_PASSWORD` | `ganti-password-ini` | Password akun seed awal |

---

## Menjalankan Pengujian Backend

```powershell
cd backend
pytest
```

---

## Tim & Kontribusi

| No | Nama Anggota | NIM / GitHub | Peran | Kontribusi Utama |
| --- | --- | --- | --- | --- |
| 1 | *Gustavolta Khizqi Ismail* | *25032014025 / @tapolz* | Backend, Model AI & Media | Pipeline inferensi V-JEPA 2, streaming RTSP/lokal, perekaman klip/segmen, API FastAPI, autentikasi/RBAC, notifikasi Telegram, dan pengujian |
| 2 | *Christofarel Rumana Putra* | *25032014007 / @Mechanisto* | Frontend Desktop & UI/UX | Antarmuka CustomTkinter, halaman Deteksi Langsung, grafik probabilitas real-time, histogram statistik, manajemen kamera & pengguna, serta modularisasi |