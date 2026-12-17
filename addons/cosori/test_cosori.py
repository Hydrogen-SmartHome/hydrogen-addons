import unittest
from types import SimpleNamespace as NS

from cosori import Fryer, chamber_view, minutes, online, status_name


class FakeHub:
    def __init__(self):
        self.announced, self.states, self.events = [], {}, []

    def announce(self, d, e):
        self.announced.append((d.name, [x.unique_id for x in e]))

    def set_state(self, uid, v, a=None):
        self.states[uid] = v

    def event(self, uid, ev, data=None):
        self.events.append((uid, ev, data))


def chamber(status, left=None, temp=None):
    return NS(cook_status=NS(value=status), total_time_remaining=left, current_temp=temp, cook_set_temp=200, cook_mode="AirFry")


class Tests(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(status_name(NS(value="cookEnd")), "done")
        self.assertEqual(status_name(None), "idle")
        self.assertEqual(status_name("hold"), "waiting for other basket")
        self.assertEqual(minutes(61), 2)
        self.assertEqual(minutes(0), 0)
        v = chamber_view(chamber("cooking", 600, 180))
        self.assertEqual((v["status"], v["running"], v["left_min"], v["temperature"]), ("cooking", True, 10, 180))
        self.assertEqual(chamber_view(chamber("cookEnd", 0))["left_min"], 0)
        self.assertFalse(online(NS(state=NS(connection_status=NS(value="offline")))))
        self.assertTrue(online(NS(state=NS(connection_status="online"))))
        self.assertTrue(online(NS()))

    def test_dual_fryer_and_done_event(self):
        try:
            import hydrogen_sdk  # noqa: F401
        except ImportError:
            self.skipTest("hydrogen_sdk not installed")
        dev = NS(cid="ABC 1", device_name="Dual Blaze", device_type="CAF-P583S",
                 state_chamber_1=chamber("cooking", 120, 190), state_chamber_2=chamber("standby"))
        hub = FakeHub()
        f = Fryer(hub, dev)
        self.assertTrue(f.dual)
        self.assertIn("abc_1_2_cooking", hub.announced[0][1])
        f.publish(True)
        self.assertEqual((hub.states["abc_1_1_status"], hub.states["abc_1_1_cooking"], hub.states["abc_1_2_status"]),
                         ("cooking", "on", "idle"))
        dev.state_chamber_1 = chamber("cookEnd", 0)
        f.publish(True)
        self.assertEqual(hub.events, [("abc_1_1_status", "done", {"basket": 1})])
        f.publish(True)
        self.assertEqual(len(hub.events), 1)  # only on the transition
        f.publish(False)
        self.assertEqual(hub.states["abc_1_2_temp"], "unavailable")

    def test_single_fryer(self):
        try:
            import hydrogen_sdk  # noqa: F401
        except ImportError:
            self.skipTest("hydrogen_sdk not installed")
        dev = NS(cid="x", device_name="Cosori", device_type="CS158-AF", state=chamber("standby"), state_chamber_1=None, state_chamber_2=None)
        hub = FakeHub()
        f = Fryer(hub, dev)
        self.assertEqual(f.chambers(), (1,))
        f.publish(True)
        self.assertEqual(hub.states["x_1_status"], "idle")


if __name__ == "__main__":
    unittest.main()
