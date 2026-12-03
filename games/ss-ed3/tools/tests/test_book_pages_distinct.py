"""책 33·34 「순례자 명부」 3쪽 그림은 서로 달라야 한다 — 34 는 주인공 둘이 서명한 뒤 판이다.

12-03 qa C1: 마스터 그림을 넣을 때 34 의 3쪽에 33 것이 그대로 들어가(바이트 동일) 서명 두 줄이 화면에서 사라졌다.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book_pages as BP


class Distinct(unittest.TestCase):
    def test_book34_page3_is_not_book33_page3(self):
        a = open(os.path.join(BP.PAGES_DIR, "BOOK33-p3.png"), "rb").read()
        b = open(os.path.join(BP.PAGES_DIR, "BOOK34-p3.png"), "rb").read()
        self.assertNotEqual(a, b)

    def test_pages_pass_format_check(self):
        from PIL import Image

        for name in ("BOOK33-p3.png", "BOOK34-p3.png"):
            im = Image.open(os.path.join(BP.PAGES_DIR, name))
            self.assertEqual(im.size, (BP.W, BP.H), name)


if __name__ == "__main__":
    unittest.main()
