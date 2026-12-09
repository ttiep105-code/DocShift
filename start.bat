@echo off
chcp 65001 >nul
setlocal

echo ==================================================
echo   DocShift - Khoi dong Website Chuyen doi PDF/Word
echo ==================================================
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [LOI] Khong tim thay Python trong PATH.
    echo Vui long cai dat Python 3.9+ tu https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [1/3] Dang tao moi truong ao (.venv)...
    python -m venv .venv
    if %errorlevel% neq 0 (
        echo [LOI] Khong the tao moi truong ao.
        pause
        exit /b 1
    )
)

echo [2/3] Dang cai dat / kiem tra thu vien...
.venv\Scripts\python.exe -m pip install --upgrade pip >nul
.venv\Scripts\pip.exe install -r requirements.txt
if %errorlevel% neq 0 (
    echo [LOI] Cai dat thu vien that bai.
    pause
    exit /b 1
)

echo.
echo [3/3] Dang khoi dong may chu tai http://127.0.0.1:8000
echo Nhan Ctrl+C trong cua so nay de dung may chu.
echo.

start "" "http://127.0.0.1:8000"
.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000

endlocal
