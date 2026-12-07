"""디버그 이름 목록(워프·아이템) — 코드가 어셈블·검산을 통과하고, 지명→맵 자료가 규격(방향 번호·입구 인자·번호 빠짐 없음)을 지키는지 본다(원본 없이 돈다)."""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import qa_debug as Q
import qa_list as L


def _load_places():
    with open(os.path.join(HERE, "..", "qa_warp_places.json")) as f:
        return json.load(f)


class TestQaList(unittest.TestCase):
    def test_코드가_검산을_통과한다(self):
        d = 0x80050000
        for t in L.lst_source(d, d, d, d, 99, d, 200, d, d, d, 8, d, d):
            w, _ = Q.asm(t, d)
            Q.verify(w, d)

    def test_지명_자료_규격(self):
        places = _load_places()
        keys = sorted(int(k) for k in places)
        self.assertEqual(keys, [p for p in range(100) if p != L.PLACE_SKIP])
        for name, d, a in places.values():
            self.assertRegex(name, r"^[A-Z]{2}\d{5}$")
            self.assertIn(d, L.DIRS)
            self.assertEqual(len(bytes.fromhex(a)), 3)

    def test_훅이_목록_모드를_부른다(self):
        src = Q.hook_source(0x8005D5A8, 7, [], 0x8005C790, (0x800236C8, 0x8005D748, 0x8005D800))
        self.assertIn("jal 0x800236c8", src)
        self.assertIn("jal 0x8005d800", src)  # 방향키 자동 반복(REPFN) — 원판 메뉴와 같은 24 프레임 뒤 4프레임 간격
        self.assertIn("DOCLOSEV", src)


if __name__ == "__main__":
    unittest.main()
