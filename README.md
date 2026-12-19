---
title: ELVIC Transcode Video Converter
sdk: docker
app_port: 7860
---

# TikTok Quality Lab

Aplikasi web lokal profesional untuk menganalisis, memverifikasi HDR & Dolby Vision, mengoptimalkan, dan menguji preservasi kualitas video sumber (iPhone 14 Pro, Drone DJI, CapCut) sebelum dan sesudah diunggah ke TikTok.

> **Status Pengembangan Saat Ini: Phase 1 (Project Setup, Dashboard & Video/HDR Analyzer)**

---

## Fitur Aktif (Phase 1)

1. **Dashboard Lokal Real-Time**:
   - Metrik aktual jumlah video yang dianalisis/diproses, total ukuran file, status engine (`ffmpeg`, `ffprobe`, `dovi_tool`, `hdr10plus_tool`), distribusi format HDR, dan riwayat.
   - Tidak ada statistik palsu: statistik keberhasilan metode optimasi menampilkan *Belum tersedia* hingga ada pengujian aktual pada TikTok Test Lab.
2. **Video Analyzer (MP4, MOV, M4V, MKV, WebM)**:
   - Drag-and-drop dengan **chunked upload** hemat RAM, plus analisis langsung dari **path lokal Windows** untuk file 4K berukuran besar.
   - **Web Worker** pre-check box `ftyp` di sisi klien.
   - Analisis lengkap Video Stream (resolusi, orientasi, 4K UHD, FPS vs Avg FPS, VFR/CFR, codec/profile/level, pixel format, chroma subsampling, bit depth, GOP structure, keyframe interval).
   - Analisis Color & Mastering Metadata (primaries, transfer, matrix, range, chroma location, MDCV, MaxCLL, MaxFALL, frame side data).
   - Analisis Audio Streams lengkap.
   - **Pure-Python ISO BMFF / MP4 Atom Parser** (`ftyp`, `moov`, `mdat`, Fast Start check, `trak`/`stsd`/`stts`/`stsc`/`stsz`/`stco`/`stss`, `tref`, QuickTime `meta/keys/ilst`, serta parsing `dvcC`/`dvvC`/`colr`).
3. **HDR & Dolby Vision Verification Engine**:
   - Klasifikasi ketat: `SDR Rec.709`, `HDR10`, `HDR10+`, `HLG`, `Dolby Vision`, atau `Unknown / Unverified` / `Metadata Anomaly`.
   - Tidak menyimpulkan Dolby Vision dari nama file; memverifikasi `dvcC`/`dvvC` + FFprobe DOVI side data + ekstraksi sampel bitstream RPU via `dovi_tool` (bila tersedia).
   - Ekspor laporan teknis dalam format `.md` dan `.json`.

---

## Roadmap Bertahap

- **Phase 1 (Selesai & Teruji)**: Project Setup, Dashboard, Video Analyzer, ISO-BMFF Container Parser, HDR & Dolby Vision Detection.
- **Phase 2**: Video Optimizer (Preset SDR/HDR, Drone Cinematic, Original Preservation, Dolby Vision Preservation, HDR-to-SDR Tone Mapping).
- **Phase 3**: MP4 Container Patcher (Fast Start, Metadata Normalization, Container Patching, Silent-Tail Experiment terisolasi).
- **Phase 4**: TikTok Test Lab A/B/C (SHA-256, Side-by-side player, Difference image, PSNR/SSIM/VMAF).
- **Phase 5**: Batch Processing & Final Optimization.

---

## Catatan Penting

- **100% Lokal**: Tidak ada video yang dikirim ke server eksternal atau API berbayar.
- **Keterbatasan Platform**: Aplikasi tidak mengklaim dapat menghilangkan kompresi TikTok secara permanen. Semua metode wajib diuji dan diverifikasi secara empiris.
