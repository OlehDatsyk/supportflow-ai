@echo off
setlocal EnableExtensions
title SupportFlow AI - Startup

rem =====================================================================
rem  SupportFlow AI - Windows Startup Script (actual logic)
rem  Was made by Oleh Datsyk
rem
rem  Don't double-click this file directly - double-click "Start App.bat"
rem  instead. That file launches this one inside a window that always
rem  stays open, even if something below fails unexpectedly.
rem =====================================================================

cd /d "%~dp0"

echo.
echo ============================================================
echo   SupportFlow AI - AI Customer Support Workflow
echo   Was made by Oleh Datsyk
echo ============================================================
echo.

rem ---------------------------------------------------------------------
rem 1. Confirm the project was extracted correctly (app.py must exist)
rem ---------------------------------------------------------------------
if not exist "%~dp0app.py" (
    echo [ERROR] app.py was not found in this folder.
    echo         Make sure you fully extracted the SupportFlow AI .zip
    echo         file before running this script, and that this .bat
    echo         file is in the same folder as app.py.
    echo.
    pause
    exit /b 1
)

rem ---------------------------------------------------------------------
rem 2. Check that Python is installed and available on PATH.
rem     Some Windows installs only register the "py" launcher, others
rem     only register "python" - try both instead of assuming one.
rem ---------------------------------------------------------------------
echo [1/7] Checking for Python...
set "PYEXE="

py -3 --version >nul 2>nul
if not errorlevel 1 (
    set "PYEXE=py -3"
    goto :PYTHON_FOUND
)

python --version >nul 2>nul
if not errorlevel 1 (
    set "PYEXE=python"
    goto :PYTHON_FOUND
)

echo [ERROR] Python was not found on your PATH.
echo         Install Python 3.10 or later from https://www.python.org/downloads/
echo         and make sure to check "Add python.exe to PATH" during setup.
echo         After installing, close this window and double-click
echo         "Start App.bat" again.
echo.
pause
exit /b 1

:PYTHON_FOUND
echo       Found Python - using "%PYEXE%"

rem ---------------------------------------------------------------------
rem 3. Detect a missing or broken virtual environment and recreate it
rem ---------------------------------------------------------------------
echo [2/7] Checking virtual environment...
set "VENV_OK=1"
if not exist "%~dp0venv\Scripts\python.exe" set "VENV_OK=0"

if "%VENV_OK%"=="1" (
    "%~dp0venv\Scripts\python.exe" -c "import sys" >nul 2>nul
    if errorlevel 1 set "VENV_OK=0"
)

if "%VENV_OK%"=="0" (
    echo       Virtual environment missing or broken - recreating it...
    if exist "%~dp0venv" (
        rmdir /s /q "%~dp0venv" >nul 2>nul
    )
    %PYEXE% -m venv "%~dp0venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create the virtual environment.
        echo         Make sure Python's "venv" module is available and
        echo         that you have permission to write to this folder.
        echo.
        pause
        exit /b 1
    )
    echo       Virtual environment created.
) else (
    echo       Existing virtual environment looks OK.
)

rem ---------------------------------------------------------------------
rem 4. Activate the virtual environment
rem ---------------------------------------------------------------------
echo [3/7] Activating virtual environment...
call "%~dp0venv\Scripts\activate.bat"
if errorlevel 1 (
    echo [ERROR] Could not activate the virtual environment.
    echo.
    pause
    exit /b 1
)

rem ---------------------------------------------------------------------
rem 5. Install/update dependencies
rem ---------------------------------------------------------------------
echo [4/7] Installing dependencies from requirements.txt...
echo       This can take a few minutes the first time.
python -m pip install --upgrade pip >nul 2>nul
python -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies. Check your internet
    echo         connection and the error message above, then try again.
    echo.
    pause
    exit /b 1
)
echo       Dependencies installed.

rem ---------------------------------------------------------------------
rem 6. Check for .env and create it from .env.example if missing
rem ---------------------------------------------------------------------
echo [5/7] Checking .env configuration file...
if not exist "%~dp0.env" (
    if exist "%~dp0.env.example" (
        copy "%~dp0.env.example" "%~dp0.env" >nul
        echo       Created .env from .env.example.
    ) else (
        echo       No .env.example found - skipping .env creation.
    )
    echo.
    echo       -----------------------------------------------------------
    echo       IMPORTANT: Open the .env file in this folder and add your
    echo       OpenAI, Anthropic Claude, and/or Google Gemini API keys.
    echo       SupportFlow AI will still start without them, but every
    echo       ticket will be routed straight to Human Review until at
    echo       least one AI provider is configured.
    echo       -----------------------------------------------------------
    echo.
) else (
    echo       Found existing .env file.
)

rem ---------------------------------------------------------------------
rem 7. Start the FastAPI server in its own window so logs stay visible.
rem     A small launcher file is written to %TEMP% and started directly
rem     (instead of a quoted "cmd /k ..." one-liner) so this still works
rem     correctly even when the project path contains spaces.
rem ---------------------------------------------------------------------
echo [6/7] Starting the SupportFlow AI server...

set "LAUNCHER=%TEMP%\supportflow_ai_run_server.bat"
(
    echo @echo off
    echo title SupportFlow AI Server
    echo cd /d "%~dp0"
    echo call "%~dp0venv\Scripts\activate.bat"
    echo echo Starting SupportFlow AI - press CTRL+C to stop the server.
    echo echo.
    echo python -m uvicorn app:app --host 127.0.0.1 --port 8000 --reload
    echo echo.
    echo echo The server has stopped. You can close this window now.
    echo pause
) > "%LAUNCHER%"

start "SupportFlow AI Server" "%LAUNCHER%"

rem ---------------------------------------------------------------------
rem 8. Wait for /api/health to respond before opening the browser
rem ---------------------------------------------------------------------
echo [7/7] Waiting for the server to become healthy...
set "HEALTH_URL=http://127.0.0.1:8000/api/health"
set /a TRIES=0

set "USE_CURL=0"
where curl >nul 2>nul
if not errorlevel 1 set "USE_CURL=1"

:HEALTHCHECK
set /a TRIES+=1

if "%USE_CURL%"=="1" goto :CHECK_CURL
goto :CHECK_POWERSHELL

:CHECK_CURL
del "%TEMP%\supportflow_health.txt" >nul 2>nul
curl -s -o nul -w "%%{http_code}" "%HEALTH_URL%" > "%TEMP%\supportflow_health.txt" 2>nul
set "HEALTH_CODE="
set /p HEALTH_CODE=<"%TEMP%\supportflow_health.txt"
if "%HEALTH_CODE%"=="200" goto :HEALTHY
goto :HEALTHCHECK_CONTINUE

:CHECK_POWERSHELL
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri '%HEALTH_URL%' -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 goto :HEALTHY
goto :HEALTHCHECK_CONTINUE

:HEALTHCHECK_CONTINUE
if %TRIES% GEQ 45 (
    echo [ERROR] The server did not become healthy in time.
    echo         Check the "SupportFlow AI Server" window for error details.
    echo         If that window closed immediately, open a Command Prompt,
    echo         "cd" into this folder, and run:
    echo             venv\Scripts\activate
    echo             python -m uvicorn app:app --host 127.0.0.1 --port 8000
    echo         to see the full error message.
    echo.
    pause
    exit /b 1
)
timeout /t 1 /nobreak >nul
goto :HEALTHCHECK

:HEALTHY
echo       Server is healthy!
echo.
echo ============================================================
echo   SupportFlow AI is running at: http://localhost:8000
echo ============================================================
echo.

rem ---------------------------------------------------------------------
rem 9. Open Google Chrome automatically, falling back to the default browser
rem ---------------------------------------------------------------------
set "CHROME_PATH="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set "CHROME_PATH=%LocalAppData%\Google\Chrome\Application\chrome.exe"

if not "%CHROME_PATH%"=="" (
    start "" "%CHROME_PATH%" "http://localhost:8000"
) else (
    echo       Google Chrome was not found - opening your default browser instead.
    start "" "http://localhost:8000"
)

echo The server is running in the "SupportFlow AI Server" window.
echo Close that window, or press CTRL+C inside it, to stop the server.
echo.
pause
exit /b 0
