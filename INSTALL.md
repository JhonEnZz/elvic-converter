# Panduan Instalasi — TikTok Quality Lab (Windows Tanpa Hak Administrator)

Aplikasi ini dirancang agar berjalan **100% lokal di Windows tanpa hak Administrator**, dan tidak mengirim video pengguna ke server eksternal mana pun.

---

## 1. Prasyarat Dasar

- **Windows 10 / 11 (64-bit)**
- **Python 3.11+** (installer per-user tidak membutuhkan Administrator)
- **Node.js 20+ / npm** (dibutuhkan jika ingin mengubah atau mem-build ulang kode frontend)

---

## 2. Dependency Engine Video & HDR (Portable, Non-Admin)

Semua binary ditempatkan di folder `tools/` di dalam direktori proyek:

1. **FFmpeg & FFprobe** (build GPL 64-bit, mis. BtbN `ffmpeg-master-latest-win64-gpl.zip`)
   - Lokasi: `tools/ffmpeg/.../bin/ffmpeg.exe` & `ffprobe.exe`
   - Fungsi: Analisis stream, frame side_data (Mastering Display, MaxCLL/MaxFALL, HDR10+, Dolby Vision RPU), GOP/VFR probing, dan encoding/remux (Phase 2+).
2. **dovi_tool** (v2.3.4 `x86_64-pc-windows-msvc.zip` dari `quietvoid/dovi_tool`)
   - Lokasi: `tools/dovi_tool/dovi_tool.exe`
   - Fungsi: Verifikasi bitstream RPU Dolby Vision secara nyata (ekstraksi RPU dari Annex-B HEVC & inspeksi profil/frame count). FFprobe saja tidak dapat memanipulasi/injeksi RPU Dolby Vision.
3. **hdr10plus_tool** (v1.7.2 `x86_64-pc-windows-msvc.zip` dari `quietvoid/hdr10plus_tool`)
   - Lokasi: `tools/hdr10plus_tool/hdr10plus_tool.exe`
   - Fungsi: Verifikasi dan ekstraksi metadata dinamis HDR10+ SMPTE ST 2094-40 (ITU-T T.35 SEI).

---

## 3. Instalasi Python Backend (`.venv`)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

---

## 4. Build Frontend (React + TypeScript + Vite + Tailwind)

```powershell
cd frontend
npm install
npm run build
```

---

## 5. Menjalankan & Menghentikan Aplikasi

- Double-click **`RUN.bat`** untuk menjalankan server lokal di `http://127.0.0.1:8000` dan membuka UI secara otomatis.
- Double-click **`STOP.bat`** untuk menghentikan proses server dengan aman.

### Mode Pengembangan (Hot Reload)

Terminal 1 (Backend):
```powershell
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 (Frontend Vite):
```powershell
cd frontend
npm run dev
```

---

## 6. Opsi Docker (Tambahan, Opsional)

```bash
docker build -t tiktok-quality-lab .
docker run --rm -p 8000:8000 -v "$(pwd)/storage:/app/storage" tiktok-quality-lab
```
