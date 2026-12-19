@echo off
setlocal
cd /d "%~dp0"

echo Menghentikan TikTok Quality Lab server...

set FOUND=0
if exist "storage\temp\server.pid" (
    set /p PID=<"storage\temp\server.pid"
    if not "%PID%"=="" (
        taskkill /PID %PID% /T /F >nul 2>&1
        if not errorlevel 1 set FOUND=1
    )
    del /q "storage\temp\server.pid" >nul 2>&1
)

for /f "tokens=5" %%a in ('netstat -ano ^| findstr "127.0.0.1:8000" ^| findstr "LISTENING"') do (
    taskkill /PID %%a /T /F >nul 2>&1
    set FOUND=1
)

if %FOUND%==1 (
    echo Server di port 8000 berhasil dihentikan.
) else (
    echo Tidak ada proses server TikTok Quality Lab yang aktif di port 8000.
)
pause
