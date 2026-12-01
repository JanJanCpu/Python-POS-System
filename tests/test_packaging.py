import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pos_core import Store, default_database_path


class InstalledDataTests(unittest.TestCase):
    def test_frozen_app_keeps_sales_outside_the_executable_bundle(self):
        with TemporaryDirectory() as directory:
            with patch.dict(os.environ, {"LOCALAPPDATA": directory}):
                with patch.object(sys, "frozen", True, create=True):
                    expected = Path(directory) / "PLM Point of Sale" / "pos.sqlite3"
                    self.assertEqual(default_database_path(), expected)
                    store = Store()
                    try:
                        sale = store.checkout({"pencil": 1}, "None", "100")
                    finally:
                        store.close()
                    self.assertTrue(expected.is_file())
                    reopened = Store()
                    try:
                        self.assertEqual(reopened.receipt(), sale["receipt"])
                        pencil = next(p for p in reopened.products() if p["id"] == "pencil")
                        self.assertEqual(pencil["stock"], 69)
                    finally:
                        reopened.close()

    def test_source_mode_preserves_existing_database_location(self):
        import pos_core
        with patch.object(sys, "frozen", False, create=True):
            self.assertEqual(default_database_path(), Path(pos_core.__file__).with_name("pos.sqlite3"))


if __name__ == "__main__":
    unittest.main()
