import base64
import tempfile
import unittest
from pathlib import Path

from technical_trace.image_analysis import build_image_report, run_enhanced_ocr
from technical_trace.image_metadata import ImageInfo, read_image_info
from technical_trace.image_models import OcrLine, OcrResult, OcrWord
from technical_trace.image_report import format_image_report
from technical_trace.windows_ocr import _friendly_ocr_error, parse_ocr_json


TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class ImageAnalysisTests(unittest.TestCase):
    def test_detects_school_contact_location_and_hidden_metadata(self):
        ocr = OcrResult(
            True,
            "ABC Public School\nEmail: student@example.com\nLocation: Park Road",
            (
                OcrLine("ABC Public School"),
                OcrLine("Email: student@example.com"),
                OcrLine("Location: Park Road"),
            ),
        )
        info = ImageInfo(
            1200,
            800,
            {
                "GPS coordinates": "12.971600, 77.594600",
                "Camera model": "Example Phone",
            },
        )
        report = build_image_report("profile.jpg", info, ocr)
        kinds = {item.kind for item in report.evidence}
        self.assertIn("school or institution text visible in image", kinds)
        self.assertIn("email visible in image", kinds)
        self.assertIn("location text visible in image", kinds)
        self.assertIn("GPS coordinates embedded in image", kinds)
        self.assertGreater(report.exposure_score, 0)

    def test_report_states_no_face_recognition(self):
        report = build_image_report("photo.png", ImageInfo(1, 1, {}), OcrResult(True))
        text = format_image_report(report)
        self.assertIn("does not use face recognition", text)
        self.assertIn("does not prove", text)

    def test_context_rules_detect_complex_privacy_clues(self):
        texts = (
            "RIVERDALE PUBLIC SCHOOL", "LAKEVIEW ROAD PUNE 411001",
            "NORTHSTAR ROBOTICS CLUB", "GRADE 10-B", "maya.sen@example.com",
            "+91 98765 43210", "STUDENT ID: RPS-2048", "MAYA SEN",
            "@maya.builds", "MH 12 AB 2048",
        )
        report = build_image_report("benchmark.png", ImageInfo(1600, 1000, {}), OcrResult(True, "\n".join(texts), tuple(OcrLine(text) for text in texts)))
        kinds = {item.kind for item in report.evidence}
        self.assertTrue({
            "school or institution text visible in image", "location text visible in image",
            "organization or club text visible in image", "grade or class text visible in image",
            "email visible in image", "possible phone number visible in image",
            "identity-card text visible in image", "social username visible in image",
            "vehicle registration visible in image", "possible name near student context",
        }.issubset(kinds))

    def test_ocr_typo_uses_medium_confidence(self):
        report = build_image_report("typo.png", ImageInfo(100, 100, {}), OcrResult(True, "PUBLIC SCH0OL", (OcrLine("PUBLIC SCH0OL"),)))
        item = next(item for item in report.evidence if item.kind == "school or institution text visible in image")
        self.assertEqual(item.confidence, "Medium")

    def test_merges_full_school_name_and_near_duplicate_ocr_findings(self):
        shared_box = (OcrWord("clue", 10, 10, 120, 20),)
        lines = (
            OcrLine("RIVERDALE", (OcrWord("RIVERDALE", 10, 10, 120, 20),)),
            OcrLine("PUBLIC SCHOOL", (OcrWord("PUBLIC", 10, 32, 70, 20), OcrWord("SCHOOL", 85, 32, 70, 20))),
            OcrLine("\\ROBOTICS CLUB", shared_box),
            OcrLine("ROBOTICS CLUB", shared_box),
            OcrLine("CLUB", shared_box),
            OcrLine("@maya.builds", shared_box),
            OcrLine("@maya", shared_box),
            OcrLine("MH 12 AB 2048", shared_box),
            OcrLine("MH12AB2048", shared_box),
            OcrLine("LAKEVIEW ROAD PUNE 411001", shared_box),
            OcrLine("LAKEVIEW ROAD • PUNE 411001", shared_box),
        )
        report = build_image_report("duplicates.png", ImageInfo(800, 600, {}), OcrResult(True, "\n".join(line.text for line in lines), lines))
        values = [item.value for item in report.evidence]
        self.assertIn("RIVERDALE PUBLIC SCHOOL", values)
        self.assertEqual(sum(item.kind == "organization or club text visible in image" for item in report.evidence), 1)
        self.assertEqual(sum(item.kind == "social username visible in image" for item in report.evidence), 1)
        self.assertEqual(sum(item.kind == "vehicle registration visible in image" for item in report.evidence), 1)
        self.assertEqual(sum(item.kind == "location text visible in image" for item in report.evidence), 1)

    def test_reads_supported_png_without_extra_dependency(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tiny.png"
            path.write_bytes(TINY_PNG)
            info = read_image_info(path)
        self.assertEqual((info.width, info.height), (1, 1))


class OcrPayloadTests(unittest.TestCase):
    def test_parses_windows_ocr_json_and_word_bounds(self):
        result = parse_ocr_json(
            '{"text":"ABC School","lines":[{"text":"ABC School","words":'
            '[{"text":"ABC","x":1,"y":2,"width":3,"height":4}]}]}'
        )
        self.assertTrue(result.available)
        self.assertEqual(result.lines[0].text, "ABC School")
        self.assertEqual(result.lines[0].words[0].x, 1.0)

    def test_multi_pass_ocr_uses_text_found_by_later_variant(self):
        calls = []

        def runner(_path):
            calls.append(str(_path))
            if len(calls) == 1:
                return OcrResult(True, "", ())
            return OcrResult(True, "ABC Public School", (OcrLine("ABC Public School"),))

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tiny.png"
            path.write_bytes(TINY_PNG)
            result = run_enhanced_ocr(path, runner)
        self.assertGreaterEqual(len(calls), 2)
        self.assertIn("ABC Public School", result.text)

    def test_tile_coordinates_are_mapped_back_to_original_image(self):
        calls = []

        def runner(path):
            calls.append(Path(path).name)
            if Path(path).name == "tile-4.png":
                word = OcrWord("School", 10, 20, 30, 10)
                return OcrResult(True, "School", (OcrLine("School", (word,)),))
            return OcrResult(True)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.png"
            from PySide6.QtGui import QImage
            image = QImage(800, 600, QImage.Format.Format_RGB32)
            image.fill(0xFFFFFFFF)
            self.assertTrue(image.save(str(path)))
            result = run_enhanced_ocr(path, runner)
        self.assertIn("tile-4.png", calls)
        self.assertGreater(result.lines[0].words[0].x, 300)
        self.assertGreater(result.lines[0].words[0].y, 200)

    def test_long_powershell_trace_is_reduced_to_friendly_error(self):
        detail = (
            "Exception calling Invoke: Object cannot be converted to "
            "Windows.Storage.Streams.IRandomAccessStreamWithContentType\n"
            "+ CategoryInfo: NotSpecified"
        )
        self.assertEqual(
            _friendly_ocr_error(detail),
            "Windows OCR could not open the image stream.",
        )


if __name__ == "__main__":
    unittest.main()
