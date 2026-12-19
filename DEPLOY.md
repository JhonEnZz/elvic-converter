# Deploy Gratis — Hugging Face Spaces (Docker)

Hugging Face Spaces free tier: 2 vCPU, 16 GB RAM, gratis, mendukung Docker + FFmpeg.
(Render/Railway free tier hanya 512 MB RAM — tidak kuat encode video 4K.)

## Langkah

1. Buat akun di https://huggingface.co lalu klik **New Space**.
2. Isi nama, pilih **SDK: Docker** → **Blank**, hardware **CPU basic (free)**, visibility bebas.
3. Push project ini ke repo Space:

```powershell
cd "C:\UwAmp\www\TIKTOK QUALITY LAB"
git init
git remote add space https://huggingface.co/spaces/<USERNAME>/<NAMA_SPACE>
git add .
git commit -m "deploy"
git push space HEAD:main
```

(Saat diminta password, gunakan **Access Token** dari Settings → Access Tokens, role *write*.)

4. Tambahkan header berikut di **paling atas README.md** repo Space (wajib untuk HF):

```
---
title: TikTok Quality Convert
sdk: docker
app_port: 7860
---
```

5. Tunggu build selesai (±5 menit) → buka URL Space → upload 1 video → Download.

## Mode Publik (otomatis aktif di Docker)

`TQL_PUBLIC_MODE=1` hanya membuka endpoint `/api/convert/*`. Endpoint yang bisa membaca
file lokal server (analyze path, download by path, test lab) dimatikan demi keamanan.
File upload dihapus setelah diproses, file output dihapus otomatis setelah 1 jam.

## Catatan Kecepatan

CPU gratis lambat untuk encode: 1080p ≈ 0.5–1x realtime, 4K bisa 5–10x lebih lama.
Pilih **TikTok 1080p** untuk hasil tercepat.
