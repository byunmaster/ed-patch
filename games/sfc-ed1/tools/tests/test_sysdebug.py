"""sysdebug — 디버그 창 코드가 조립되고(분기 거리 · 라벨) 쪽·기록 상수가 맞다. 롬 없이 돈다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import battle_ui  # noqa: E402
import sysdebug as S  # noqa: E402

EXT = {"LMAP": 0x3FF000, "TABLE": 0x3FE000, "S2": 0x02FF7B, "S3": 0x02FF7F, "S4": 0x02FF83, "S6": 0x02FFA0, "S13": 0x02FFB0, "RF": 0x3FDF00}


class Asm(unittest.TestCase):
    def test_queue_addrs_match_hook(self):
        import hook

        self.assertEqual((S.Q_HEAD, S.Q_TAIL, S.NEXT_ADDR), (hook.V_HEAD, hook.V_TAIL, hook.V_NEXT))


    def test_code_assembles_and_length_is_value_independent(self):
        a = S._main(EXT, 0xE800, 0xE900, 0xEA00, 0xEB00, 0xEC00)
        b = S._main({k: 0 for k in EXT}, 0, 0, 0, 0, 0)
        self.assertEqual(len(a), len(b))
        self.assertEqual(a[0], 0x08)  # php
        self.assertEqual(a[-1], 0x6B)  # rtl

    def test_pages_fit_screen(self):
        self.assertLessEqual(S.DBG_ROW + S.H1, 28)
        self.assertLessEqual(S.DBG_COL + S.DBG_W, 32)
        self.assertEqual(len([S._row_parts(r) for r in range(S.PAGE1_N)]), S.PAGE1_N)

    def test_labels_fit_cells(self):
        for r, n in [(0, 2), (1, 3), (2, 1), (3, 1), (4, 1), (5, 1)]:
            for v in range(n):
                self.assertLessEqual(S.LABEL_COL + len(S._compose(S._row_parts(r, v)).rstrip(" ")), S.DBG_W - 1, (r, v))

    def test_value_column_starts_at_valx(self):
        """값(안 함·함·1·10·100배)이 모두 같은 칸에서 시작 — VALX 칸 앞은 비고 그 칸은 안 빔."""
        for r, n in [(0, 2), (1, 3)]:
            for v in range(n):
                s = S._compose(S._row_parts(r, v))
                self.assertEqual(s[S.VALX // 8 :][:1] != " ", True, (r, v, s))
                self.assertEqual(s[len(S._row_parts(r, v)[0]) : S.VALX // 8].strip(), "", (r, v, s))

    def test_window_clears_hud(self):
        self.assertLessEqual(S.DBG_COL + S.DBG_W, 20)  # 오른쪽 HUD 경계(20열)까지 — HUD 를 안 가린다(실화면 확인)


if __name__ == "__main__":
    unittest.main()
