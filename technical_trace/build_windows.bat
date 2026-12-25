@echo off
setlocal
cd /d "%~dp0"

set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
set "PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem;%~dp0.venv\Scripts"

if not exist "%PYTHON_EXE%" (
    echo Virtual environment not found.
    echo Create .venv and install the project requirements first.
    pause
    exit /b 1
)

"%PYTHON_EXE%" -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo PyInstaller is not installed.
    echo When internet access is available, run:
    echo .venv\Scripts\python.exe -m pip install -r requirements-build.txt
    pause
    exit /b 1
)

"%PYTHON_EXE%" -m unittest discover -s tests
if errorlevel 1 (
    echo Tests failed. The executable was not built.
    pause
    exit /b 1
)

"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean TechnicalTrace.spec
if errorlevel 1 (
    echo Executable build failed.
    pause
    exit /b 1
)

echo.
"%~dp0dist\Technical Trace App v1.6.4\Technical Trace.exe" --smoke-test
if errorlevel 1 (
    echo Packaged application smoke test failed.
    pause
    exit /b 1
)

echo Build complete and smoke-tested:
echo dist\Technical Trace App v1.6.4\Technical Trace.exe
echo Keep the entire Technical Trace App v1.6.4 folder together when copying it.
pause
endlocal
