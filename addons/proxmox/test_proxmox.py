import tempfile
import unittest
from pathlib import Path

from proxmox import TOKEN, Bridge, Client, guest_state, guest_uid, split_host


class FakeHub:
    def __init__(self):
        self.announced, self.states, self.removed = [], {}, []

    def announce(self, d, e):
        self.announced.append((d.unique_id, [x.unique_id for x in e]))

    def set_state(self, uid, v, a=None):
        self.states[uid] = (v, a)

    def remove_device(self, uid):
        self.removed.append(uid)


class FakeClient:
    def __init__(self, data):
        self.data, self.calls = data, []

    def request(self, method, path):
        self.calls.append((method, path))
        return self.data if method == "GET" else None


RES = [
    {"type": "node", "node": "pve2", "status": "online", "cpu": 0.12, "mem": 8 * 2**30, "maxmem": 32 * 2**30},
    {"type": "qemu", "vmid": 101, "name": "homeassistant", "node": "pve2", "status": "running",
     "cpu": 0.034, "mem": 2 * 2**30, "maxmem": 4 * 2**30, "uptime": 7200},
    {"type": "lxc", "vmid": 103, "name": "jellyfin", "node": "pve2", "status": "stopped", "maxmem": 2**30},
    {"type": "qemu", "vmid": 9000, "name": "template", "node": "pve2", "template": 1},
    {"type": "storage", "storage": "local", "node": "pve2"},
]


class Tests(unittest.TestCase):
    def test_helpers(self):
        self.assertEqual(split_host("pve:8007"), ("pve", 8007))
        self.assertEqual(split_host("192.168.1.2"), ("192.168.1.2", 8006))
        self.assertTrue(TOKEN.match("root@pam!hydrogen=0f3c9a1e-1111-2222-3333-444455556666"))
        self.assertFalse(TOKEN.match("root:password"))
        state, a = guest_state(RES[1])
        self.assertEqual((state, a["cpu_percent"], a["memory_percent"], a["uptime_h"]), ("on", 3.4, 50.0, 2.0))
        self.assertEqual(guest_state(RES[2])[0], "off")

    def test_poll_and_commands(self):
        hub, client = FakeHub(), FakeClient(RES)
        b = Bridge(hub, client)
        b.poll()
        self.assertEqual(sorted(b.guests), ["lxc_103", "qemu_101"])
        self.assertEqual(hub.states["node_pve2_cpu"][0], 12.0)
        self.assertEqual(hub.states["node_pve2_memory"][0], 25.0)

        class Cmd:
            unique_id, service, data = "lxc_103", "turn_on", {}
        b.command(Cmd)
        self.assertIn(("POST", "/nodes/pve2/lxc/103/status/start"), client.calls)
        client.data = RES[:2]
        b.poll()
        self.assertEqual(hub.removed, ["lxc_103"])

    def test_pinning(self):
        with tempfile.TemporaryDirectory() as d:
            c = Client("pve", "t", Path(d) / "pve.sha256")
            c.check_pin("aa")
            c.check_pin("aa")
            with self.assertRaises(Exception):
                c.check_pin("bb")


if __name__ == "__main__":
    unittest.main()
