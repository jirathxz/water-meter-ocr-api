@echo off
setlocal
cd /d "%~dp0"

echo ========================================================
echo   Water Meter OCR Service (SigLIP 2 + YOLO26)
echo ========================================================
echo.

where uv >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] 'uv' was not found in PATH.
    echo Please install uv from https://astral.sh/uv or add it to PATH.
    pause
    exit /b 1
)

echo [*] Synchronizing environment with uv...
call uv sync
if %errorlevel% neq 0 (
    echo [ERROR] Failed to synchronize environment.
    pause
    exit /b 1
)

echo.
echo [*] Starting FastAPI server on http://localhost:8000
echo [*] OpenAPI Swagger documentation: http://localhost:8000/docs
echo [*] Press Ctrl+C to stop the server.
echo.

call uv run uvicorn src.water_meter_ocr.api_fastapi:app --host 0.0.0.0 --port 8000 --reload

if %errorlevel% neq 0 (
    echo.
    echo [!] Server exited with an error.
    pause
)
