import tempfile
import unittest
from pathlib import Path

from appletv import load_credentials, media_state, save_credentials, slug


class Mapping(unittest.TestCase):
    def test_states(self):
        self.assertEqual(media_state(False, "Playing"), "playing")
        self.assertEqual(media_state(False, "Seeking"), "playing")
        self.assertEqual(media_state(False, "Loading"), "buffering")
        self.assertEqual(media_state(False, "Stopped"), "idle")
        self.assertEqual(media_state(False, None), "idle")
        self.assertEqual(media_state(True, "Playing"), "off")

    def test_slug(self):
        self.assertEqual(slug("AA:BB:CC:DD:EE:FF"), "aa_bb_cc_dd_ee_ff")

    def test_credentials_round_trip_and_private(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "credentials.json"
            self.assertEqual(load_credentials(path), {})
            save_credentials("id1", "Companion", "secret-a", path)
            save_credentials("id1", "AirPlay", "secret-b", path)
            self.assertEqual(load_credentials(path), {"id1": {"Companion": "secret-a", "AirPlay": "secret-b"}})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
