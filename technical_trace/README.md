# Technical Trace

Technical Trace is a PySide6 desktop application with two tools:

- **Website & Link Check** checks a user-supplied URL for supported warning signs before it is opened.
- **Image Privacy Scanner** examines a selected or pasted image locally for readable clues and supported metadata.

## Link verdicts

The link checker returns one straightforward result:

- **Likely safe to open** — the public destination responded and no supported warning sign was found.
- **Use caution** — one or more warning signs need attention.
- **Avoid opening** — multiple or strong warning signs were detected.
- **Could not verify** — the destination could not be checked; this never means safe.

Checks include HTTPS use, hostname structure, suspicious URL terms, unusual encoding, cross-site redirects, and reachability. The result is local guidance, not a guarantee. The app does not use a live malware or reputation database, and an apparently normal site can still be malicious or compromised.

## Run

```powershell
.\.venv\Scripts\python.exe main.py
```

Run tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The fictional suspicious-link demo makes no network request and is not stored in history. Real requests use address, redirect, port, content-type, timeout, and download-size controls. SQLite stores summary-only local history; a detailed report is written only when the user explicitly exports it.

The image scanner uses local Windows OCR and supported image metadata. It does not upload images, use face recognition, identify people, or infer a school or location from appearance alone.

Windows packaging is defined by `TechnicalTrace.spec` and `build_windows.bat`.