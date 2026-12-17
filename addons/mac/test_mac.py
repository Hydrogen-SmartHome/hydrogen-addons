import plistlib
import unittest

from mac import parse_battery, parse_idle, parse_locked, slug


class Parsing(unittest.TestCase):
    def test_battery(self):
        out = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t80%; AC attached; not charging present: true\n"
        self.assertEqual(parse_battery(out), {"percent": 80, "charging": False, "on_power": True, "state": "AC attached"})
        out = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t41%; discharging; 3:12 remaining present: true\n"
        self.assertEqual(parse_battery(out)["on_power"], False)
        out = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t55%; charging; 0:50 remaining present: true\n"
        self.assertTrue(parse_battery(out)["charging"])
        self.assertIsNone(parse_battery("Now drawing from 'AC Power'\n"))

    def test_idle(self):
        self.assertEqual(parse_idle('    | |     "HIDIdleTime" = 7713505500'), 7.7135055)
        self.assertIsNone(parse_idle(""))

    def test_locked(self):
        doc = lambda users: plistlib.dumps({"IOConsoleUsers": users})
        self.assertFalse(parse_locked(doc([{"kCGSSessionOnConsoleKey": True}])))
        self.assertTrue(parse_locked(doc([{"kCGSSessionOnConsoleKey": True, "CGSSessionScreenIsLocked": True}])))
        self.assertTrue(parse_locked(doc([])))
        self.assertIsNone(parse_locked(b"not a plist"))

    def test_slug(self):
        self.assertEqual(slug("TJ’s MacBook Pro"), "tjs-macbook-pro")


if __name__ == "__main__":
    unittest.main()
