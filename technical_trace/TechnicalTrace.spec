# Build with: .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean TechnicalTrace.spec

from PyInstaller.utils.hooks import collect_data_files


datas = collect_data_files("bs4") + [
    ("technical_trace/resources/windows_ocr.ps1", "technical_trace/resources"),
]

analysis = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# Qt 6 on current Windows uses the operating system's ICU exports. Some host
# tool environments add a version-suffixed ICU build to PATH; bundling that
# unrelated DLL causes QtCore to fail with "procedure could not be found".
analysis.binaries = [
    entry
    for entry in analysis.binaries
    if not (
        entry[0].lower() == "icuuc.dll"
        or entry[0].lower().startswith("icudt")
    )
]
pyz = PYZ(analysis.pure)

executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="Technical Trace",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

bundle = COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Technical Trace App v1.6.4",
)
