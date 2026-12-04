"""승리 문구 조사 스텁(`patch_victory_josa`) — 코드 예약 칸에 들어가고 풀 리터럴 자리가 맞는다."""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import codearea as CA
import patch_victory_josa as V


class VictoryJosa(unittest.TestCase):
    def test_stub_fits_room_and_pool_layout(self):
        V.J.bit_table()
        blob = V.stub(0x2D5000)
        self.assertEqual(len(blob), V.LIT + 44)
        self.assertLessEqual(V.LIT + 44 + 8, CA.VICT_ROOM)
        pool = struct.unpack(">11I", blob[V.LIT :])
        self.assertEqual(pool[3], V.CNT)  # lit+12
        self.assertEqual(pool[4], V.CAT)  # lit+16
        self.assertEqual(pool[5], V.NAME)  # lit+20
        self.assertEqual(pool[9], 0x2D5000)  # lit+36 = 「는」 문자열
        self.assertEqual(pool[10], V.RET)  # lit+40

    def test_room_inside_reserved_run(self):
        self.assertLessEqual(CA.VICT + CA.VICT_ROOM, CA.run_end(CA.RUN_B))


if __name__ == "__main__":
    unittest.main()
