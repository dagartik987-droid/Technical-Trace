from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from technical_trace.image_models import OcrLine, OcrResult, OcrWord


def _resource_path() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS"))
        return base / "technical_trace" / "resources" / "windows_ocr.ps1"
    return Path(__file__).resolve().parent / "resources" / "windows_ocr.ps1"


def parse_ocr_json(payload: str) -> OcrResult:
    decoded = json.loads(payload)
    lines: list[OcrLine] = []
    for line in decoded.get("lines", []):
        words = tuple(
            OcrWord(
                text=str(word.get("text", "")),
                x=float(word.get("x", 0)),
                y=float(word.get("y", 0)),
                width=float(word.get("width", 0)),
                height=float(word.get("height", 0)),
            )
            for word in line.get("words", [])
        )
        lines.append(OcrLine(text=str(line.get("text", "")), words=words))
    return OcrResult(True, str(decoded.get("text", "")), tuple(lines))


def run_windows_ocr(image_path: str | Path, timeout: int = 40) -> OcrResult:
    if sys.platform != "win32":
        return OcrResult(False, error="Local Windows OCR is available only on Windows.")
    script = _resource_path()
    if not script.exists():
        return OcrResult(False, error="The packaged OCR helper is missing.")

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
                "-ImagePath",
                str(Path(image_path).resolve()),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=creation_flags,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return OcrResult(False, error=f"Local OCR could not start: {error}")

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout).strip()
        return OcrResult(False, error=_friendly_ocr_error(detail))
    try:
        return parse_ocr_json(completed.stdout.strip())
    except (json.JSONDecodeError, TypeError, ValueError) as error:
        return OcrResult(False, error=f"Windows OCR returned an unreadable result: {error}")


def _friendly_ocr_error(detail: str) -> str:
    lowered = detail.casefold()
    if "access is denied" in lowered:
        return "Windows denied OCR access to the selected image file."
    if "no installed recognition language" in lowered:
        return "Windows OCR has no installed recognition language."
    if "cannot be converted" in lowered and "randomaccessstream" in lowered:
        return "Windows OCR could not open the image stream."
    first_line = next((line.strip() for line in detail.splitlines() if line.strip()), "")
    if not first_line:
        return "Windows OCR could not read this image."
    return first_line[:180]
