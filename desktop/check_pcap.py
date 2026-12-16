"""Synthetic minimal headers only. Run with the staged or installed interpreter."""
import json
from struct import pack
import unittest

from src.app.pcap_review import audit, InvalidCapture, LIMIT

HEADER = bytes(24)


def pcap(*frames, link=105, order="<", nano=False, extra=0):
    magic = 0xa1b23c4d if nano else 0xa1b2c3d4
    return pack(order+"IHHIIII", magic, 2, 4, 0, 0, 65535, link) + b"".join(
        pack(order+"IIII", 0, 0, len(f), len(f)+extra) + f for f in frames)


def ng(frame, order="<", link=105, simple=False, idx=0):
    def block(kind, body):
        length = len(body)+12
        return pack(order+"II", kind, length)+body+pack(order+"I", length)
    section = block(0x0a0d0d0a, pack(order+"IHHq", 0x1a2b3c4d, 1, 0, -1))
    interface = block(1, pack(order+"HHI", link, 0, 65535))
    n = len(frame)
    meta = pack(order+"I", n) if simple else pack(order+"IIIII", idx, 0, 0, n, n)
    return section+interface+block(3 if simple else 6, meta+frame+bytes(-n % 4))


class TestOffline(unittest.TestCase):
    def test_endian(self):
        for order in "<>":
            for nano in (True, False):
                self.assertEqual(audit(pcap(HEADER, order=order, nano=nano), ".PCAP")["HOLD"], 1)

    def test_sections(self):
        result = audit(ng(HEADER)+ng(HEADER+b"x", ">", simple=True)+ng(HEADER, link=1), ".pcapng")
        self.assertEqual((result["ACCEPT"], result["HOLD"], result["REJECT"]), (0, 2, 1))
        self.assertFalse(result["ai_prediction"])
        self.assertEqual(len(result["fields"]), 9)

    def test_rejections(self):
        for data in (pcap(HEADER, link=1), pcap(HEADER, link=147), pcap(HEADER, extra=2),
                     pcap(b""), pcap(b"xx"), pcap(b"\xa4"+bytes(23)), pcap(b"\x00\x00\x00\x80"+bytes(20)),
                     pcap(b"\x88"+bytes(23)), pcap(b"\x08\x03"+bytes(22)), pcap(b"\x0c"+bytes(23))):
            self.assertEqual(audit(data, ".pcap")["REJECT"], 1)

    def test_radiotap(self):
        def radio(flags, frame=HEADER):
            return pack("<BBHIB", 0, 0, 9, 2, flags)+frame
        data = pcap(radio(0), radio(0x10, HEADER+bytes(4)), radio(0x40), radio(0x20),
                    radio(0x10), bytes(8), pack("<BBHI",0,0,8,0)+HEADER, link=127)
        r = audit(data, ".pcap")
        self.assertEqual((r["HOLD"], r["REJECT"]), (2, 5))

    def test_malformed(self):
        for bad in (b"", b"fake", pcap(), pcap(HEADER)[:-1], pcap(HEADER)+b"x",
                    bytes(33), bytes(LIMIT+1)):
            self.assertRaises(InvalidCapture, audit, bad, ".pcap")
        for bad in (ng(HEADER, idx=1), ng(HEADER)[:-1], ng(HEADER)+bytes(12),
                    ng(HEADER)[:-4]+bytes(4), pcap(HEADER)):
            self.assertRaises(InvalidCapture, audit, bad, ".pcapng")

    def test_limit(self):
        self.assertRaises(InvalidCapture, audit, pcap(*([HEADER]*100001)), ".pcap")

    def test_no_payload(self):
        r = audit(pcap(HEADER+b"private-sentinel"), ".pcap")
        self.assertNotIn("private-sentinel", json.dumps(r))
        self.assertTrue(all(f["mapping"] in ("UNKNOWN", "CONDITIONAL") for f in r["fields"]))


if __name__ == "__main__":
    unittest.main()
