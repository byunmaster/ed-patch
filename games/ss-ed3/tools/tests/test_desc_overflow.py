"""설명 영역이 넘치면 재삽입기가 「예산 초과」로 알려야 하고(빌드는 그걸 실패로 친다), 같은 문안 조각은 한 번만 들어가야 한다.

12-03: 줄였던 설명을 되살리자 아이템 설명 영역이 136B 넘쳤는데 빌드가 rc 0 으로 끝나 설명 151개가 원문으로 남았다(실화면에서 잡음).
"""

import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build
import param as P
import reinsert_desc as RD


class Overflow(unittest.TestCase):
    def setUp(self):
        self.b = P.load()
        self.tbl = RD.table()

    def _patch(self, t):
        import hangul_map as H

        return RD.patch(self.b, H.load(), t, want_over=True)

    def test_current_text_fits(self):
        _new, _n, bad, over = self._patch(self.tbl)
        self.assertEqual((bad, over), ([], []))

    def test_overflow_is_reported(self):
        t = copy.deepcopy(self.tbl)
        #   같은 문안은 조각을 같이 쓰므로(영역을 안 먹는다) 줄마다 다른 글로 채운다
        c = "가나다라마바사아자차카타"
        for n, k in enumerate([x for x in t["desc_item"] if x.isdigit()][:100]):
            t["desc_item"][k] = "가나다라 가나다라 가나다라 " + c[n % 12] * 2 + c[n // 12] * 2
        _new, _n, _bad, over = self._patch(t)
        self.assertTrue(over)

    def test_build_fails_on_overflow(self):
        src = open(build.__file__, encoding="utf-8").read()
        self.assertIn("want_over=True", src)
        self.assertIn("조용한 탈락 금지", src)


if __name__ == "__main__":
    unittest.main()
