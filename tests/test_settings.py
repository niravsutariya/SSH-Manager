import tempfile
import unittest
from pathlib import Path

from app.services.settings_service import DEFAULT_SETTINGS, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def test_settings_lifecycle(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config" / "settings.json"
            self.assertEqual(load_settings(path), DEFAULT_SETTINGS)
            save_settings(path, {"theme": "dark", "custom": "preserved"})
            settings = load_settings(path)
            self.assertEqual(settings["theme"], "dark")
            self.assertEqual(settings["custom"], "preserved")
            self.assertEqual(settings["terminal"], "external")

            for invalid in ('{broken', '[]', '{"theme": null}'):
                with self.subTest(invalid=invalid):
                    path.write_text(invalid, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_settings(path)
                    self.assertEqual(path.read_text(encoding="utf-8"), invalid)


if __name__ == "__main__":
    unittest.main()
