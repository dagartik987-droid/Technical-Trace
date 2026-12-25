import os
import unittest
from pathlib import Path
from unittest.mock import patch

from technical_trace.database import default_database_path


class PackagingTests(unittest.TestCase):
    def test_source_mode_database_stays_in_project(self):
        path = default_database_path()
        self.assertEqual(path.name, "technical_trace.db")
        self.assertEqual(path.parent.name, "Technical Trace")

    def test_packaged_mode_uses_local_app_data(self):
        expected_root = Path("C:/ExampleLocalData")
        with patch("technical_trace.database.sys.frozen", True, create=True):
            with patch.dict(os.environ, {"LOCALAPPDATA": str(expected_root)}):
                path = default_database_path()
        self.assertEqual(path, expected_root / "Technical Trace" / "technical_trace.db")

    def test_windows_ocr_resource_is_present(self):
        resource = (
            Path(__file__).resolve().parent.parent
            / "technical_trace"
            / "resources"
            / "windows_ocr.ps1"
        )
        self.assertTrue(resource.is_file())


if __name__ == "__main__":
    unittest.main()
