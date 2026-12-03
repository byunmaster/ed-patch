"""디버그 창(`debug_menu`, 마스터 11-30 시스템 창 꼴) — 자리·분기·글자 모음을 원본 없이 확인한다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import debug_menu as M
import debug_warp as W


class DebugMenu(unittest.TestCase):
    def test_코드는_옛_창_자리_안에_든다(self):
        ba, bb = M.build(0x74D0, 0x9F87, 0x7890)
        self.assertLessEqual(len(ba), M.END - M.ORG)
        self.assertLessEqual(0x7890 + len(bb), 0x790A)  # 임시 적재 빌리기(`transient_fallback`) 앞

    def test_전체_그리기_주소가_목록_엔진이_부르는_값과_같다(self):
        a = M.code(0x74D0, 0x9F87, 0x7890, [0] * M.ROWS, (0, 0))
        self.assertEqual(a.labels["full"], M.full_addr())
        self.assertEqual(W.DBG_DRAW, M.full_addr())
        self.assertGreater(M.full_addr(), M.ORG)

    def test_진입은_옛_창_입구_자리(self):
        a = M.code(0x74D0, 0x9F87, 0x7890, [0] * M.ROWS, (0, 0))
        self.assertEqual(a.labels["entry"], M.ORG)  # 부 메뉴 표·`JSR $64CB` 가 그대로 닿는다

    def test_글자_모음_코드에_00이_없다(self):
        import font, json

        order = json.loads((Path(__file__).resolve().parents[2] / "script" / "glyph_order.json").read_text())["order"]
        table, _bank = font.build_table(set(order))
        title, names = M.encode_all(table)
        for b in [title] + names:
            self.assertEqual(b.count(0), 1)  # 끝 표지 하나뿐

    def test_이름_일곱_줄_순서(self):
        self.assertEqual(
            M.ROW_NAMES, ("고속이동", "벽통과", "전투없음", "경험치 증가", "소지금 1만 증가", "워프", "아이템")
        )


if __name__ == "__main__":
    unittest.main()
