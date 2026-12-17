import os
import unittest

from fritzbox import (Box, celsius_to_hkr, envelope, hkr_to_celsius, login_response, match_tracked, parse_aha,
                      parse_call, parse_hosts, soap_values)

HOSTS = b"""<List><Item><Index>1</Index><IPAddress>192.168.178.22</IPAddress><MACAddress>AA:BB:CC:00:11:22</MACAddress>
<Active>1</Active><HostName>TJs-iPhone</HostName><InterfaceType>802.11</InterfaceType></Item>
<Item><Index>2</Index><IPAddress></IPAddress><MACAddress>AA:BB:CC:00:11:33</MACAddress><Active>0</Active>
<HostName>Mias-iPhone</HostName><InterfaceType>802.11</InterfaceType></Item></List>"""

AHA = b"""<devicelist version="1"><device identifier="11657 0272633" id="16" functionbitmask="35712" fwversion="04.25"
productname="FRITZ!DECT 200"><present>1</present><name>Kettle</name><switch><state>1</state></switch>
<powermeter><power>1850000</power><energy>12345</energy></powermeter><temperature><celsius>215</celsius><offset>-5</offset></temperature></device>
<device identifier="09995 0123456" id="17" functionbitmask="320" fwversion="05.16" productname="FRITZ!DECT 301">
<present>1</present><name>Bedroom</name><temperature><celsius>190</celsius><offset>0</offset></temperature>
<hkr><tist>38</tist><tsoll>42</tsoll><battery>80</battery></hkr></device>
<group identifier="grp1" functionbitmask="512"><name>All</name></group></devicelist>"""


class Parsing(unittest.TestCase):
    def test_soap(self):
        self.assertIn(b"<NewEnable>1</NewEnable>", envelope("urn:x", "SetEnable", {"NewEnable": 1}))
        xml = b'<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><u:R xmlns:u="urn:x"><NewEnable>1</NewEnable><NewSSID>Gast</NewSSID></u:R></s:Body></s:Envelope>'
        self.assertEqual(soap_values(xml), {"Enable": "1", "SSID": "Gast"})

    def test_hosts_and_tracking(self):
        hosts = parse_hosts(HOSTS)
        self.assertEqual(hosts[0]["mac"], "aa:bb:cc:00:11:22")
        self.assertEqual(match_tracked(hosts, ["TJs-iPhone", "aa:bb:cc:00:11:33", "Nobody"]),
                         {"TJs-iPhone": True, "aa:bb:cc:00:11:33": False, "Nobody": False})

    def test_aha(self):
        plug, hkr = parse_aha(AHA)
        self.assertEqual(plug["ain"], "116570272633")
        self.assertEqual((plug["switch"], plug["power_w"], plug["energy_kwh"], plug["temperature"]), (True, 1850.0, 12.345, 21.0))
        self.assertEqual((hkr["current"], hkr["target"], hkr["mode"], hkr["battery"]), (19.0, 21.0, "heat", 80))
        self.assertEqual(hkr_to_celsius("253"), (None, "off"))
        self.assertEqual(celsius_to_hkr(21.5), 43)
        self.assertEqual(celsius_to_hkr(40), 56)

    def test_login(self):
        # Example from AVM's "Session-IDs im FRITZ!Box" document.
        self.assertEqual(login_response("1234567z", "äbc"), "1234567z-9e224a41eeefa284df7bb0f26c2913e2")
        r = login_response("2$10000$5A1711$2000$5A1722", "1example!")
        self.assertEqual(r, "5A1722$1798a1672bca7c6463d6b245f82b53703b0f50813401b03e4045a5861e689adb")

    def test_calls(self):
        self.assertEqual(parse_call("16.12.26 20:15:01;RING;0;01701234567;123456;SIP0;")["number"], "01701234567")
        self.assertEqual(parse_call("16.12.26 20:15:09;CONNECT;0;10;01701234567;")["event"], "connect")
        self.assertEqual(parse_call("16.12.26 20:17:09;DISCONNECT;0;120;")["seconds"], "120")
        self.assertIsNone(parse_call("garbage"))


@unittest.skipUnless(os.environ.get("FRITZ_LIVE"), "set FRITZ_LIVE=1 to read a real box")
class Live(unittest.TestCase):
    def test_internet(self):
        net = Box(os.environ.get("FRITZ_HOST", "fritz.box"), "", "").internet()
        self.assertIn("online", net)
        print("\nlive:", net)


if __name__ == "__main__":
    unittest.main()
