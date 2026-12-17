import json
import unittest
from unittest.mock import patch

import build


class CatalogTests(unittest.TestCase):
    def test_release(self):
        data = build.build()
        self.assertEqual((build.ROOT / "catalog.json").read_bytes(), data)
        for key, package in json.loads(data).items():
            with self.subTest(key=key):
                files = package["files"]
                manifest = json.loads(files["addon.json"])
                self.assertIn(manifest["args"][0], files)
                for name, source in files.items():
                    self.assertNotIn("/", name)
                    if name.endswith(".py"):
                        compile(source, name, "exec")

    def test_invalid_filename(self):
        with patch.dict(build.PACKAGES, {"uptime": ("1", ["../private.py"])}):
            with self.assertRaises(ValueError):
                build.build()

    def test_size_limit(self):
        with patch.object(build, "LIMIT", 100):
            with self.assertRaises(ValueError):
                build.build()
