"""디버그 메뉴 확장(`patch_debug_menu`) — 원판 배열을 새 자리로 옮겨 3줄을 더하고, 풀 리터럴 셋만 바꾼다."""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import codearea as CA
import patch_debug_menu as P


def fake_bin():
    b = bytearray(0x76000)

    def w32(a, v):
        b[a - P.BASE : a - P.BASE + 4] = struct.pack(">I", v)

    w32(P.LIT_LAB, P.LAB_ORIG)
    w32(P.LIT_HND, P.HND_ORIG)
    w32(P.ATTR_LIT, P.ATTR_FN)
    w32(P.LIT_PICK, P.WIDGET_PICK)
    for lit in P.FRAME_LITS:
        w32(lit, P.FRAME_SE)
    w32(P.SPD_X, P.SPD_X_ORIG)
    w32(P.SPD_Y, P.SPD_Y_ORIG)
    b[P.ENC_SITE - P.BASE : P.ENC_SITE - P.BASE + 2] = struct.pack(">H", P.ENC_ORIG)
    for i in range(P.N_ORIG):
        w32(P.LAB_ORIG + 4 * i, 0x06016000 + 16 * i)
        w32(P.HND_ORIG + 4 * i, 0x06016500 + 16 * i)
    #   뺄 줄 `맵 설정` 의 라벨 문자열 · 하위 메뉴 배열과 그 네 이름
    lab4 = 0x06016000 + 16 * P.DROP_TOP
    enc = P._enc("맵 설정").rstrip(b"\x00")
    b[lab4 - P.BASE : lab4 - P.BASE + len(enc)] = enc
    for idx, txt in (
        (P.DROP_SEL, P._enc("맵 선택").rstrip(b"\x00")),
        (P.DROP_END, P._enc("엔딩").rstrip(b"\x00")),
        (P.DROP_DBG, b"debug"),
    ):
        la = 0x06016000 + 16 * idx
        b[la - P.BASE : la - P.BASE + len(txt)] = txt
    #   목록 위젯 사본이 기대하는 원판 명령(← 첫 열) — 가짜 이미지에도 심는다
    def w16(a, v):
        b[a - P.BASE : a - P.BASE + 2] = struct.pack(">H", v)

    w16(0x601BDFE, 0x6193)
    w16(0x601BE00, 0x7108)
    w16(0x601BE42, 0x8D00 | (((0x601BD78 - 0x601BE46) // 2) & 0xFF))  # 마지막 칸이면 「제자리」(`bt/s BD78`)
    w16(0x601BE5C, 0xE100)
    w16(0x601BE60, 0x2C11)
    w16(0x601BE5E, 0xA000 | (((0x601BD76 - 0x601BE62) // 2) & 0xFFF))  # → 끝 열 밖 `bra BD76`
    w16(0x601BE7A, 0xA000 | (((0x601BD78 - 0x601BE7E) // 2) & 0xFFF))  # ↑ 맨 윗줄 「제자리」(`bra BD78`)
    w16(0x601BEB0, 0xA000 | (((0x601BD78 - 0x601BEB4) // 2) & 0xFFF))  # ↓ 맨 아랫줄 「제자리」
    #   움직인 갈래 넷(이동음 스텁으로 돌린다) · 글자 그리기 도우미 리터럴 · 원판 메뉴 코드의 즉치값(`P.imms`)
    for site in (0x601BE20, 0x601BE82, 0x601BEB8):
        w16(site, 0xA000 | (((0x601BD76 - (site + 4)) // 2) & 0xFFF))
    w16(0x601BE58, 0x8F00 | (((0x601BD78 - 0x601BE5C) // 2) & 0xFF))
    w32(0x601BEF4, 0x0601BF0C)
    for a, orig, _new in P.imms():
        w16(a, orig)
    return bytes(b)


class DebugMenu(unittest.TestCase):
    def test_stop_widget_copy(self):
        """워프 목록 전용 사본 — ← 첫 열에서 제자리(`bra BD78`), 나머지는 원판과 같다, 원판 위젯 자리는 안 건드린다(마스터 11-30 루프 없음)."""
        b0 = fake_bin()
        blks, _ = P.blocks(b0)
        w = dict(blks)[P.WGT_AT]
        self.assertEqual(len(w), P.WGT_LEN)
        at = lambda a: a - P.WGT_SRC  # noqa: E731
        self.assertEqual(w[at(0x601BE00) : at(0x601BE00) + 2], bytes.fromhex("6193"))
        self.assertEqual(w[at(0x601BE5C) : at(0x601BE5C) + 2], bytes.fromhex("72ff"))
        self.assertEqual(w[at(0x601BE60) : at(0x601BE60) + 2], bytes.fromhex("2c21"))
        #   스크롤 반환: ↑·↓ 의 「제자리」 분기가 복사본 끝 스텁(−3 / −2 를 돌려줌)으로 바뀐다
        self.assertEqual(len(w), P.WGT_COPY + 32 + P.MV_LEN)
        self.assertEqual(w[P.WGT_COPY : P.WGT_COPY + 2], bytes.fromhex("e0fd"))
        self.assertEqual(w[P.WGT_COPY + 8 : P.WGT_COPY + 10], bytes.fromhex("e0fe"))
        self.assertEqual(w[P.WGT_COPY + 16 : P.WGT_COPY + 18], bytes.fromhex("e0fc"))  # ← 쪽 넘김 −4
        self.assertEqual(w[P.WGT_COPY + 24 : P.WGT_COPY + 26], bytes.fromhex("e0fb"))  # → 쪽 넘김 −5
        #   BE02~BE5C 에서 원판과 다른 곳은 셋 — BE20(← 이동음) · BE42(마지막 칸 → 쪽 넘김) · BE58(→ 이동음)
        want = bytearray(b0[0x601BE02 - P.BASE : 0x601BE5C - P.BASE])
        mv = 0x601BF2C
        for a, v in (
            (0x601BE20, 0xA000 | (((mv - 0x601BE24) // 2) & 0xFFF)),
            (0x601BE42, 0x8D00 | (((0x601BF24 - 0x601BE46) // 2) & 0xFF)),
            (0x601BE58, 0x8F00 | (((mv - 0x601BE5C) // 2) & 0xFF)),
        ):
            want[a - 0x601BE02 : a - 0x601BE02 + 2] = v.to_bytes(2, "big")
        self.assertEqual(bytes(w[at(0x601BE02) : at(0x601BE5C)]), bytes(want))
        self.assertEqual(w[-4:], P.SE_FN.to_bytes(4, "big"))
        self.assertTrue(all(a != P.WGT_SRC for a, _ in blks))

    def test_arrays_extended_and_terminated(self):
        blks, _lits = P.blocks(fake_bin())
        got = {a: bl for a, bl in blks}
        keep = [i for i in range(15) if i not in P.DROPS]
        n = P.N_NEW + P.N_EXEC + len(keep)  # 새 줄 + 원판에서 남긴 줄
        lab = struct.unpack(f">{n + 1}I", got[P.LAB_AT][: 4 * (n + 1)])
        hnd = struct.unpack(f">{n + 1}I", got[P.HND_AT][: 4 * (n + 1)])
        rest = [x for i, x in enumerate(lab[:n]) if i not in P.ALL_POS]
        self.assertEqual(rest, [0x06016000 + 16 * i for i in keep])
        #   원판 처리기는 감싸개(칸 E)를 거친다 — 감싸개 첫 리터럴이 원 처리기
        rest_h = [x for i, x in enumerate(hnd[:n]) if i not in P.ALL_POS]
        self.assertEqual([struct.unpack(">I", got[x][12:16])[0] for x in rest_h], [0x06016500 + 16 * i for i in keep])
        self.assertEqual((lab[n], hnd[n]), (0, 0))  # 0 으로 끝난다 — 메뉴가 개수를 그렇게 센다
        # 켜고 끄는 줄 셋은 왼쪽 열 맨 위(마스터 11-27) — 줄 단위로 채우므로 배열 0·2·4 번
        for k, i in enumerate(P.ALL_POS):
            self.assertTrue(CA.DBGM <= lab[i] < CA.DBGM + CA.DBGM_ROOM, k)
            in_d = CA.VDATA <= hnd[i] < CA.VDATA + CA.VDATA_ROOM  # 「VOICE TEST」 처리기는 코드 예약 칸 D
            in_e = CA.DBG2 <= hnd[i] < CA.DBG2 + CA.DBG2_ROOM  # 화면을 여는 줄은 감싸개(칸 E)를 거친다
            self.assertTrue(CA.DBGM <= hnd[i] < CA.DBGM + CA.DBGM_ROOM or in_d or in_e, k)

    def test_literals_only_three(self):
        _, lits = P.blocks(fake_bin())
        self.assertEqual(
            {a for a, _ in lits},
            {P.LIT_LAB, P.LIT_HND, P.ATTR_LIT, P.LIT_PICK, P.BOOK_PICK_LIT, *P.PRINT_LITS, *P.FRAME_LITS},
        )

    def test_everything_inside_room(self):
        blks, _ = P.blocks(fake_bin())
        #   자리는 둘 — 칸 B 의 디버그 구역과, 칸 A 끝의 소지품 추가 목록 자료(`CA.ITEMD`)
        for a, bl in blks:
            in_b = CA.DBGM <= a and a + len(bl) <= CA.DBGM + CA.DBGM_ROOM
            in_a = CA.ITEMD <= a and a + len(bl) <= CA.ITEMD + CA.ITEMD_ROOM
            in_d = CA.VDATA <= a and a + len(bl) <= CA.VDATA + CA.VDATA_ROOM
            in_e = CA.DBG2 <= a and a + len(bl) <= CA.DBG2 + CA.DBG2_ROOM
            self.assertTrue(in_a or in_b or in_d or in_e, (hex(a), len(bl)))

    def test_labels_distinct_and_terminated(self):
        blks, _ = P.blocks(fake_bin())
        strs = next(bl for a, bl in blks if a == P.STR_AT)
        parts = [strs[i : i + P.STR_LEN] for i in range(0, len(strs), P.STR_LEN)]
        self.assertEqual(len(parts), 2 * P.N_NEW + P.N_EXEC)
        self.assertEqual(len({p for p in parts}), 2 * P.N_NEW + P.N_EXEC)
        self.assertTrue(all(p[-1] == 0 for p in parts))

    def test_cursor_top_switch(self):
        """`ED_DEBUG_CURSOR_TOP=1` 일 때만 메뉴 열 때 커서를 맨 위로 — 읽는 명령 둘이 `mov #0,r1` 로 바뀐다."""
        import os

        src = bytearray(fake_bin())
        for addr, orig, _ in P.CURSOR_TOP:
            src[addr - P.BASE : addr - P.BASE + 2] = orig.to_bytes(2, "big")
        old = os.environ.get("ED_DEBUG_CURSOR_TOP")
        try:
            os.environ.pop("ED_DEBUG_CURSOR_TOP", None)
            CA.reset()
            off = P.patch(bytes(src))
            os.environ["ED_DEBUG_CURSOR_TOP"] = "1"
            CA.reset()
            on = P.patch(bytes(src))
            CA.reset()
        finally:
            if old is None:
                os.environ.pop("ED_DEBUG_CURSOR_TOP", None)
            else:
                os.environ["ED_DEBUG_CURSOR_TOP"] = old
        for addr, orig, new in P.CURSOR_TOP:
            self.assertEqual(off[addr - P.BASE : addr - P.BASE + 2], orig.to_bytes(2, "big"))
            self.assertEqual(on[addr - P.BASE : addr - P.BASE + 2], new.to_bytes(2, "big"))

    def test_patch_keeps_size_and_changes_literals(self):
        import os

        os.environ.pop("ED_DEBUG_CURSOR_TOP", None)  # 시험 스위치와 무관하게 기본 동작을 본다
        src = fake_bin()
        CA.reset()
        out = P.patch(src)
        CA.reset()
        self.assertEqual(len(out), len(src))
        lit = struct.unpack(">I", out[P.LIT_LAB - P.BASE : P.LIT_LAB - P.BASE + 4])[0]
        self.assertEqual(lit, P.LAB_AT)
        diff = [i for i in range(len(src)) if src[i] != out[i]]
        ok = set()
        for a in (P.LIT_LAB, P.LIT_HND, P.ATTR_LIT, P.LIT_PICK, P.BOOK_PICK_LIT, *P.PRINT_LITS, *P.FRAME_LITS):
            ok |= set(range(a - P.BASE, a - P.BASE + 4))
        for a, _o, _n in P.imms():
            ok |= set(range(a - P.BASE, a - P.BASE + 2))
        self.assertTrue(set(diff) <= ok)

    def test_wrong_original_stops(self):
        with self.assertRaises(AssertionError):
            P.blocks(bytes(0x76000))


if __name__ == "__main__":
    unittest.main()
