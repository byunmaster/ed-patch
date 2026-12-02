"""sheet_inject — 구역 파일에 빠진 인물 시트 덧붙이기(계획·상한·되읽기)."""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import sheet_inject as si


def _pack(names_sizes):
    """TOC 128칸(0x1000) + 멤버들 — SC*.DAT 꼴."""
    toc = bytearray(0x1000)
    body = bytearray()
    off = 0x1000
    for i, (n, sz) in enumerate(names_sizes):
        toc[i * 32 : i * 32 + 20] = n.encode().ljust(20, b"\0")
        toc[i * 32 + 20 : i * 32 + 32] = struct.pack("<III", off // 4, sz, 0)
        body += bytes([i + 1]) * sz
        pad = (-sz) % 4
        body += b"\0" * pad
        off += sz + pad
    return bytes(toc + body)


def _donors(ids, size=40000):
    d = {}
    for i in ids:
        d[rf"..\TIM\C_{i:03d}.TI3"] = bytes([i]) * size
        d[rf"..\ANM\P_{i:03d}.ANM"] = bytes([i + 100]) * 1800
    return d


class TestPlan(unittest.TestCase):
    def test_priority_and_skip_present(self):
        pack = _pack([(r"..\TIM\C_000.TI3", 1000), (r"..\TIM\C_001.TI3", 1000)])
        add, size = si.plan(pack, _donors(range(14)))
        self.assertNotIn(r"..\TIM\C_000.TI3", add)
        order = [n for n in add if n.endswith(".TI3")]
        self.assertEqual(order[:4], [rf"..\TIM\C_{i:03d}.TI3" for i in si.PRIORITY])
        self.assertLessEqual(size, si.LIMIT - si.RESERVE)

    def test_limit_blocks_extra(self):
        big = si.LIMIT - si.RESERVE - 30000  # 시트 하나(40KB)도 못 담는다
        pack = _pack([(r"..\DATA\X.BIN", big)])
        add, _ = si.plan(pack, _donors(range(14)))
        self.assertEqual(add, {})

    def test_build_roundtrip(self):
        pack = _pack([(r"..\TIM\C_000.TI3", 1001)])
        add, size = si.plan(pack, _donors([8, 10]))
        out = si.build_pack(pack, add)
        self.assertEqual(len(out) % 2048, 0)
        self.assertGreaterEqual(len(out), size)
        self.assertEqual(out[0x1000 : 0x1000 + 1001], pack[0x1000 : 0x1000 + 1001])


if __name__ == "__main__":
    unittest.main()
