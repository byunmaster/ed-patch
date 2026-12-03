"""디버그 메뉴 코드 — 조립이 되고(분기 범위 안), 줄 종류·창 높이·트램펄린 자리가 맞는지."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import debug_menu
import debug_patch


class DebugMenu(unittest.TestCase):
    def test_code_assembles_and_is_stable(self):
        ip = (0xD91000, 5 + debug_menu.ITEM_PER_PAGE * 12, debug_menu.ITEM_N - debug_menu.ITEM_PER_PAGE + 1)  # 아이템 창 스크롤: 창 수 = ITEM_N−6+1
        wp = (0xD92000, 5 + debug_menu.ITEM_PER_PAGE * 12, len(debug_menu.WARP_DEST) - debug_menu.ITEM_PER_PAGE + 1, 0xD93000)  # 워프 이동 창
        a = debug_menu.code(0xD90000, 0xD90100, 24, ip, wp)
        self.assertEqual(a, debug_menu.code(0xD90000, 0xD90100, 24, ip, wp))
        self.assertTrue(100 < len(a) < 3200)

    def test_rows(self):
        self.assertEqual({r[2] for r in debug_menu.ROWS}, {"wr", "flag", "act"})
        self.assertLessEqual(len(debug_menu.ROWS), 9)  # 10줄부터는 창 아랫줄이 잘린다(11-27 실화면)

    def test_tramp_and_table_fit(self):
        # 제품 스텁(`$C0:FD60~`)이 끝난 뒤, 사운드 옵션 문자열(`$C0:FF00`) 앞
        self.assertLessEqual(debug_patch.CMD_STUB + len(debug_patch.stub()), debug_menu.TRAMP)
        self.assertLessEqual(debug_menu.TABLE + 12, 0xC0FF00)


if __name__ == "__main__":
    unittest.main()
