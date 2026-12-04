"""전각 숫자 `０`~`９`(KANJI12)는 원판 도안 그대로다 — 번역 글꼴(갈무리)로 갈아 끼우지 않는다(규칙 1-8 · 마스터 10-27).
단 12-03 마스터 시안2(영문·숫자 가운데 정렬)로 **한 행 아래**에 놓는다 — 도안은 같고 위치만 +1행."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build_font as BF
import font as F


class DigitsOriginal(unittest.TestCase):
    def test_fullwidth_digit_slots_untouched(self):
        import numpy as np

        base, _ = F.load(1)
        out, _missing = BF.build(1)
        for idx in BF.digit_slots():
            g = F.unpack(bytes(base), idx)
            want = np.zeros_like(g)
            want[1:] = g[:-1]
            got = F.unpack(bytes(out), idx)
            self.assertTrue((got == want).all(), idx)


if __name__ == "__main__":
    unittest.main()
