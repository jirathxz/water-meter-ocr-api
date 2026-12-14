@echo off
setlocal enabledelayedexpansion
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
echo Select Service to Run:
echo   [1] Dashboard + FastAPI Service (http://localhost:5000) [Default]
echo   [2] FastAPI High-Performance Service (http://localhost:8000/docs)
echo   [3] Legacy Flask Test Bench (http://localhost:5000)
echo   [4] Run Automated Test Suite (pytest)
echo.

set "CHOICE=1"
set /p "CHOICE=Enter choice [1-4] (Press Enter for 1): "

if "%CHOICE%"=="1" goto run_dashboard
if "%CHOICE%"=="2" goto run_fastapi
if "%CHOICE%"=="3" goto run_flask
if "%CHOICE%"=="4" goto run_tests

echo Invalid selection, defaulting to [1] Dashboard + FastAPI...
goto run_dashboard

:run_dashboard
echo.
echo [*] Starting Dashboard + FastAPI on http://localhost:5000
echo [*] Swagger UI: http://localhost:5000/docs
echo [*] Press Ctrl+C to stop.
echo.
call uv run uvicorn src.water_meter_ocr.api_fastapi:app --host 0.0.0.0 --port 5000 --reload
goto end

:run_flask
echo.
echo [*] Starting Legacy Flask Test Bench on http://localhost:5000
echo [*] Press Ctrl+C to stop.
echo.
call uv run python -m src.water_meter_ocr.api_flask
goto end

:run_fastapi
echo.
echo [*] Starting FastAPI server on http://localhost:8000
echo [*] Swagger UI: http://localhost:8000/docs
echo [*] Press Ctrl+C to stop.
echo.
call uv run uvicorn src.water_meter_ocr.api_fastapi:app --host 0.0.0.0 --port 8000 --reload
goto end

:run_both
echo.
echo [*] Launching FastAPI in background on http://localhost:8000 (Swagger: /docs)...
start "FastAPI Server (Port 8000)" cmd /k "cd /d %~dp0 && uv run uvicorn src.water_meter_ocr.api_fastapi:app --host 0.0.0.0 --port 8000 --reload"
echo [*] Launching Flask Web UI on http://localhost:5000...
call uv run python -m src.water_meter_ocr.api_flask
goto end

:run_tests
echo.
echo [*] Running pytest test suite...
call uv run pytest tests/ -v
goto end

:end
if %errorlevel% neq 0 (
    echo.
    echo [!] Process exited with an error.
    pause
)
