"""음성 자동 진행 창 시간 맞춤 — 모델이 단조이고, 표에 있는 줄만 바뀌며, 멈춤 개수는 그대로다(`check_pauses` 계약)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voicetime


def jp(n):  # 일본어 두 바이트 글자 n 개
    return b"\x82\xa0" * n


class VoiceTime(unittest.TestCase):
    def test_more_glyphs_longer(self):
        a = b"\x10\x33" + jp(10)
        b = b"\x10\x33" + jp(20)
        self.assertLess(voicetime.duration(a, True), voicetime.duration(b, True))

    def test_faster_speed_shorter(self):
        a = b"\x10\x33" + jp(20)
        self.assertLess(voicetime.duration(a, True, 5), voicetime.duration(a, True, 3))

    def test_untabled_line_untouched(self):
        orig = b"\x10\x33" + jp(10)
        new = b"\x10\x33" + b"\xf0\x01" * 5
        self.assertEqual(voicetime.fit("999:1:1", orig, new), new)

    def test_pad_keeps_pause_count(self):
        voicetime.table()["999:1:2"] = 0.0
        try:
            orig = b"\x10\x33" + jp(30) + b"\x11\x32\x30"
            new = b"\x10\x33" + b"\xf0\x01" * 10 + b"\x11\x32\x30"
            out = voicetime.fit("999:1:2", orig, new)
            self.assertEqual(out.count(b"\x11"), new.count(b"\x11"))
            self.assertGreater(voicetime.duration(out, False), voicetime.duration(new, False))
        finally:
            del voicetime.table()["999:1:2"]


if __name__ == "__main__":
    unittest.main()
