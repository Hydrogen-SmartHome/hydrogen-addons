import unittest

from hpprinter import humanise, parse_consumables, parse_pages, parse_status

NS = 'xmlns:dd="http://www.hp.com/schemas/imaging/con/dictionaries/1.0/" xmlns:c="urn:c"'
CONSUMABLES = f"""<c:ConsumableConfigDyn {NS}>
<c:ConsumableInfo><dd:ConsumableLabelCode>CMYK</dd:ConsumableLabelCode><dd:ConsumableTypeEnum>printhead</dd:ConsumableTypeEnum></c:ConsumableInfo>
<c:ConsumableInfo><dd:ConsumableLabelCode>C</dd:ConsumableLabelCode><dd:ConsumablePercentageLevelRemaining>80</dd:ConsumablePercentageLevelRemaining>
<dd:ConsumableTypeEnum>ink</dd:ConsumableTypeEnum><dd:ConsumableSelectibilityNumber>963</dd:ConsumableSelectibilityNumber></c:ConsumableInfo>
<c:ConsumableInfo><dd:ConsumableLabelCode>CMY</dd:ConsumableLabelCode><dd:ConsumablePercentageLevelRemaining>40</dd:ConsumablePercentageLevelRemaining>
<dd:ConsumableTypeEnum>ink</dd:ConsumableTypeEnum></c:ConsumableInfo>
<c:ConsumableInfo><dd:ConsumableLabelCode>K</dd:ConsumableLabelCode><dd:ConsumablePercentageLevelRemaining>9</dd:ConsumablePercentageLevelRemaining>
<dd:ConsumableTypeEnum>toner</dd:ConsumableTypeEnum></c:ConsumableInfo></c:ConsumableConfigDyn>""".encode()


def status(*cats):
    body = "".join(f"<p:Status><s:StatusCategory>{c}</s:StatusCategory></p:Status>" for c in cats)
    return f'<p:ProductStatusDyn xmlns:p="urn:p" xmlns:s="urn:s">{body}</p:ProductStatusDyn>'.encode()


class Parsing(unittest.TestCase):
    def test_consumables(self):
        inks = parse_consumables(CONSUMABLES)
        self.assertEqual([(i["code"], i["level"]) for i in inks], [("C", 80), ("C", 40), ("M", 40), ("Y", 40), ("K", 9)])
        self.assertEqual(inks[0]["cartridge"], "963")
        self.assertEqual(inks[-1]["kind"], "toner")

    def test_status(self):
        self.assertEqual(parse_status(status("genuineHP", "inPowerSave")), {"state": "sleeping", "problems": []})
        self.assertEqual(parse_status(status("processing"))["state"], "printing")
        s = parse_status(status("ready", "trayEmptyOrOpen"))
        self.assertEqual((s["state"], s["problems"]), ("attention", ["trayEmptyOrOpen"]))
        self.assertEqual(humanise("trayEmptyOrOpen"), "tray empty or open")

    def test_pages(self):
        xml = f"<u:U {NS} xmlns:u='urn:u'><u:P><dd:TotalImpressions>513</dd:TotalImpressions></u:P></u:U>".encode()
        self.assertEqual(parse_pages(xml), 513)


if __name__ == "__main__":
    unittest.main()
