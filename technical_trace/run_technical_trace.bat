@echo off
setlocal
set "PROJECT_DIR=%~dp0"
set "PYTHON_EXE=%PROJECT_DIR%.venv\Scripts\python.exe"

if not exist "%PYTHON_EXE%" (
    echo Technical Trace could not find its virtual environment.
    echo Expected: %PYTHON_EXE%
    echo.
    echo Create the environment and install requirements before trying again.
    pause
    exit /b 1
)

"%PYTHON_EXE%" "%PROJECT_DIR%main.py"

if errorlevel 1 (
    echo.
    echo Technical Trace closed with an error.
    pause
)

endlocal
