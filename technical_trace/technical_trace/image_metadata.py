from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct

from PySide6.QtGui import QImageReader


MAX_IMAGE_BYTES = 25_000_000


@dataclass(frozen=True)
class ImageInfo:
    width: int
    height: int
    metadata: dict[str, str]


def read_image_info(path: str | Path) -> ImageInfo:
    image_path = Path(path)
    if not image_path.is_file():
        raise ValueError("The selected image file does not exist.")
    if image_path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("The selected image is larger than the 25 MB analysis limit.")

    reader = QImageReader(str(image_path))
    if not reader.canRead():
        raise ValueError("The selected file is not a supported readable image.")
    size = reader.size()
    metadata = {
        str(key): reader.text(key)
        for key in reader.textKeys()
        if reader.text(key).strip()
    }
    if image_path.suffix.casefold() in {".jpg", ".jpeg"}:
        try:
            metadata.update(_read_jpeg_exif(image_path.read_bytes()))
        except (OSError, ValueError, struct.error, IndexError):
            pass
    return ImageInfo(size.width(), size.height(), metadata)


def _read_jpeg_exif(data: bytes) -> dict[str, str]:
    if not data.startswith(b"\xff\xd8"):
        return {}
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            position += 1
            continue
        marker = data[position + 1]
        position += 2
        if marker in {0xD8, 0xD9}:
            continue
        if position + 2 > len(data):
            break
        segment_length = struct.unpack(">H", data[position : position + 2])[0]
        if segment_length < 2 or position + segment_length > len(data):
            break
        payload = data[position + 2 : position + segment_length]
        if marker == 0xE1 and payload.startswith(b"Exif\x00\x00"):
            return _parse_tiff(payload[6:])
        position += segment_length
    return {}


def _parse_tiff(data: bytes) -> dict[str, str]:
    if len(data) < 8:
        return {}
    byte_order = data[:2]
    endian = "<" if byte_order == b"II" else ">" if byte_order == b"MM" else None
    if endian is None or _u16(data, 2, endian) != 42:
        return {}
    first_ifd = _u32(data, 4, endian)
    main = _read_ifd(data, first_ifd, endian)
    result: dict[str, str] = {}
    names = {
        0x010F: "Camera make",
        0x0110: "Camera model",
        0x0131: "Editing software",
        0x0132: "File date/time",
    }
    for tag, name in names.items():
        value = _first_text(main.get(tag))
        if value:
            result[name] = value

    exif_pointer = _first_number(main.get(0x8769))
    if exif_pointer is not None:
        exif = _read_ifd(data, exif_pointer, endian)
        captured = _first_text(exif.get(0x9003)) or _first_text(exif.get(0x9004))
        if captured:
            result["Captured date/time"] = captured

    gps_pointer = _first_number(main.get(0x8825))
    if gps_pointer is not None:
        gps = _read_ifd(data, gps_pointer, endian)
        latitude = _gps_coordinate(gps.get(2), _first_text(gps.get(1)))
        longitude = _gps_coordinate(gps.get(4), _first_text(gps.get(3)))
        if latitude is not None and longitude is not None:
            result["GPS coordinates"] = f"{latitude:.6f}, {longitude:.6f}"
    return result


def _read_ifd(data: bytes, offset: int, endian: str) -> dict[int, object]:
    if offset < 0 or offset + 2 > len(data):
        return {}
    count = _u16(data, offset, endian)
    values: dict[int, object] = {}
    for index in range(min(count, 256)):
        entry = offset + 2 + index * 12
        if entry + 12 > len(data):
            break
        tag = _u16(data, entry, endian)
        value_type = _u16(data, entry + 2, endian)
        item_count = _u32(data, entry + 4, endian)
        values[tag] = _decode_value(data, entry + 8, value_type, item_count, endian)
    return values


def _decode_value(data: bytes, value_field: int, value_type: int, count: int, endian: str):
    sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}
    size = sizes.get(value_type)
    if size is None or count > 4096:
        return None
    total = size * count
    start = value_field if total <= 4 else _u32(data, value_field, endian)
    if start < 0 or start + total > len(data):
        return None
    raw = data[start : start + total]
    if value_type == 2:
        return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
    if value_type in {1, 7}:
        return tuple(raw)
    if value_type == 3:
        return tuple(struct.unpack(f"{endian}{count}H", raw))
    if value_type == 4:
        return tuple(struct.unpack(f"{endian}{count}I", raw))
    if value_type == 9:
        return tuple(struct.unpack(f"{endian}{count}i", raw))
    if value_type in {5, 10}:
        signed = "i" if value_type == 10 else "I"
        values = []
        for index in range(count):
            numerator, denominator = struct.unpack(
                f"{endian}{signed}{signed}", raw[index * 8 : index * 8 + 8]
            )
            values.append(0.0 if denominator == 0 else numerator / denominator)
        return tuple(values)
    return None


def _u16(data: bytes, offset: int, endian: str) -> int:
    return struct.unpack(f"{endian}H", data[offset : offset + 2])[0]


def _u32(data: bytes, offset: int, endian: str) -> int:
    return struct.unpack(f"{endian}I", data[offset : offset + 4])[0]


def _first_text(value) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _first_number(value) -> int | None:
    if isinstance(value, tuple) and value and isinstance(value[0], (int, float)):
        return int(value[0])
    return None


def _gps_coordinate(value, reference: str | None) -> float | None:
    if not isinstance(value, tuple) or len(value) < 3:
        return None
    coordinate = float(value[0]) + float(value[1]) / 60 + float(value[2]) / 3600
    if reference and reference.upper() in {"S", "W"}:
        coordinate *= -1
    return coordinate
