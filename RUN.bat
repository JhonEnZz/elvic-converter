@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ==================================================
echo   TIKTOK QUALITY LAB - Local Launcher (No Admin)
echo ==================================================
echo.

if not exist "storage\temp" mkdir "storage\temp"
if not exist "storage\uploads" mkdir "storage\uploads"
if not exist "storage\outputs" mkdir "storage\outputs"
if not exist "storage\db" mkdir "storage\db"

if exist ".venv\Scripts\python.exe" goto :venv_ready
echo [1/4] Membuat Python virtual environment .venv ...
python -m venv .venv
if errorlevel 1 (
    echo [ERROR] Python 3.11+ tidak ditemukan di PATH. Silakan baca INSTALL.md.
    pause
    exit /b 1
)
echo [2/4] Memasang dependency Python backend...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal memasang dependency backend.
    pause
    exit /b 1
)
goto :check_frontend

:venv_ready
echo [1/4] Python .venv terdeteksi.

:check_frontend
if exist "frontend\dist\index.html" goto :frontend_ready
echo [2/4] Build frontend React/Vite belum ditemukan, membangun frontend...
where npm >nul 2>&1
if errorlevel 1 (
    echo [WARNING] npm tidak ditemukan. Server backend tetap berjalan di http://127.0.0.1:8000/docs
    goto :check_port
)
pushd frontend
if not exist "node_modules" call npm install
call npm run build
popd
goto :check_port

:frontend_ready
echo [2/4] Frontend production build terdeteksi di frontend\dist.

:check_port
netstat -ano | findstr "127.0.0.1:8000" | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo [3/4] Server sudah berjalan di http://127.0.0.1:8000.
    goto :open_browser
)

echo [3/4] Menyalakan FastAPI Engine di http://127.0.0.1:8000 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$p = Start-Process -FilePath '%~dp0.venv\Scripts\python.exe' -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000' -WorkingDirectory '%~dp0backend' -WindowStyle Hidden -RedirectStandardOutput '%~dp0storage\temp\backend.stdout.log' -RedirectStandardError '%~dp0storage\temp\backend.stderr.log' -PassThru; Set-Content -Path '%~dp0storage\temp\server.pid' -Value $p.Id"

set READY=0
for /L %%i in (1,1,10) do (
    if !READY!==0 (
        timeout /t 1 /nobreak >nul
        powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
        if not errorlevel 1 set READY=1
    )
)

if !READY!==0 (
    echo.
    echo [ERROR] Server gagal merespons di http://127.0.0.1:8000.
    if exist "storage\temp\backend.stderr.log" (
        echo --- Log Error Backend ---
        type "storage\temp\backend.stderr.log"
    )
    echo.
    pause
    exit /b 1
)

:open_browser
echo [4/4] Membuka browser ke http://127.0.0.1:8000 ...
start "" "http://127.0.0.1:8000"

echo.
echo ==================================================
echo   TikTok Quality Lab AKTIF di http://127.0.0.1:8000
echo   Log stdout : storage\temp\backend.stdout.log
echo   Log stderr : storage\temp\backend.stderr.log
echo   Untuk mematikan server, jalankan STOP.bat
echo ==================================================
echo.
pause
