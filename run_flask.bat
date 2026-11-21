@echo off
setlocal
cd /d "%~dp0"

echo ========================================================
echo   Water Meter OCR — Flask Web UI (White Theme)
echo ========================================================
echo.

where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] 'uv' was not found in PATH.
    echo Please install uv from https://astral.sh/uv or add it to PATH.
    pause
    exit /b 1
)

echo [*] Starting Flask Test Bench Web UI on http://localhost:5000
echo [*] Press Ctrl+C to stop the server.
echo.

call uv run python -m src.water_meter_ocr.api_flask

if %errorlevel% neq 0 (
    echo.
    echo [!] Server exited with an error.
    pause
)
