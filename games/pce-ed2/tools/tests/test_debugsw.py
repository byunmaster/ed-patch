"""디버그 메뉴 「기타」 항목(`debugsw`) — 가짜 본 프로그램(원본 없이)에 심어 자리·바이트가 맞는지 본다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "shared"))
import debugsw
import dis6280
import layout


FAKE_ENC = lambda t: b"".join(bytes([0xF1, 0x10 + (ord(c) & 0x3F)]) if c != " " else b"\x60" for c in t)  # 시험용 가짜 인코더(공백 1B · 글자 2B)


def fake_prog() -> layout.Prog:
    orig = bytearray(b"\xff" * (layout.NBANKS * layout.BANK))
    for (b, o), data in (
        (debugsw.KEY, debugsw.KEY_ORIG),
        (debugsw.MENU_GATE, debugsw.MENU_GATE_ORIG),
        (debugsw.BATTLE_GATE, debugsw.BATTLE_GATE_ORIG),
        (debugsw.KITA_SITE, debugsw.KITA_SITE_ORIG),
        (debugsw.MENU_STR[:2], bytes.fromhex("188286" "8c8d05") + b"A" * 98 + b"\x00"),
        (debugsw.DRAW_SITE[:2], debugsw.DRAW_ORIG),
        (debugsw.WARP_CLOSE_SITE[:2], debugsw.WARP_CLOSE_ORIG),
        (debugsw.TOG_SITE[:2], debugsw.TOG_ORIG),
        (debugsw.ITEM_CANCEL_SITE, bytes.fromhex("3674")),
        (debugsw.ITEM_CB_SITE, debugsw.ITEM_CB_ORIG),
        ((0x69, debugsw.EXP_ST_OFF), debugsw.EXP_ST_ORIG),
        ((0x68, debugsw.ITEM_CB_OFF), b"\x00" * debugsw.ITEM_CB_LEN),
        *(((0x69, o), bytes.fromhex(h)) for o, _n, h in debugsw.DEAD_CODE),
        (debugsw.SEL_SITE[:2], debugsw.SEL_ORIG),
        (debugsw.SEL_MEM_SITE, b"\xff\x73"),
        (debugsw.DISP_SITE[:2], debugsw.DISP_ORIG),
        ((0x69, debugsw.GOLD_OFF), debugsw.GOLD_ORIG),
        (debugsw.SPEED_READ, debugsw.SPEED_READ_ORIG),
        (debugsw.SPEED_HELD, debugsw.SPEED_HELD_ORIG),
        (debugsw.WALL_HEAD, bytes.fromhex("0f86f8")),
        (debugsw.WALL_BNE, b"\x0a"),
        (debugsw.WALL_STUB_AT, b"\xea" * 7),
        ((0x68, debugsw.MSG_GATE_SITE), bytes.fromhex("5a48ba")),
        ((0x6F, 0x10C7), bytes.fromhex("20fa48")),
        ((0x6F, 0x10D5), bytes.fromhex("20e449")),
        ((0x6F, 0x10BA), bytes.fromhex("202d49")),
        ((0x69, debugsw.LVL_OFF), debugsw.LVL_ORIG),
        ((0x69, debugsw.LIST_ITEM_OFF), bytes.fromhex("202d49")),
        ((0x69, debugsw.LIST_MAGIC_OFF), bytes.fromhex("202d49")),
        *(((b, o - 1), bytes([0xAD, 0xEA, 0x31])) for b, o in debugsw.MON_SPEED_READS),
    ):
        s = (b - layout.BANK0) * layout.BANK + o
        orig[s : s + len(data)] = data
    for k in layout.ZERO_PADDING:
        b, o, n = k
        s = (b - layout.BANK0) * layout.BANK + o
        orig[s : s + n] = bytes(n)
    return layout.Prog(orig=bytes(orig))


class DebugSw(unittest.TestCase):
    def test_기타_선택_본체는_다섯째면_디버그_입구_아니면_원래_처리(self):
        code = debugsw.stub()
        self.assertEqual(len(code), 21)
        text = "\n".join(dis6280.disasm(code, debugsw.STUB_ADDR, 0, 11))
        self.assertIn(f"CMP #${debugsw.KITA_DEBUG_ITEM:02X}", text)
        self.assertNotIn("SMB0 $86", text)  # 🔴 PATH 는 안 켠다 — 켜면 벽통과를 켠 채 창을 다시 열 때 OFF 로 돌아간다(마스터 12-01 QA)
        self.assertIn("SMB5 $86", text)
        self.assertIn("SMB4 $80", text)  # 메뉴 열림(필드 정지) 플래그 — 원판 RUN 개발 루프·퀵메뉴와 같다(마스터 11-09)
        self.assertIn(f"JMP ${debugsw.OPEN:04X}", text)
        self.assertIn("CLC", text)  # 아니면 원래 `CLC; ADC #$06; JMP $6156`
        self.assertIn("ADC #$06", text)
        self.assertIn("JMP $6156", text)
        self.assertIn(f"BNE ${debugsw.STUB_ADDR + 15:04X}", text)  # 아니면 원래 처리(CLC)로

    def test_기타_문자열에_다섯째_줄과_창_높이(self):
        enc = lambda t: b"".join(bytes([0xF1, 0x10 + k]) for k, _c in enumerate(t))  # 시험용 가짜 인코더
        base = bytes.fromhex("188286878901") + b"A\x0d\x01B"
        out = debugsw.kita_with_debug(base, enc)
        self.assertEqual(out[4], 0x8B)
        self.assertTrue(out.startswith(bytes.fromhex("18828687") + b"\x8b\x01"))
        self.assertEqual(out[len(base) : len(base) + 2], b"\x0d\x01")  # 새 줄 머리
        self.assertEqual(len(out), len(base) + 2 + 6)
        with self.assertRaises(AssertionError):
            debugsw.kita_with_debug(b"\x18" + bytes(10), enc)

    def test_전투_설정_본체는_RUN을_쥐면_디버그_창으로_아니면_원래_창으로(self):
        code = debugsw.battle_stub()
        text = "\n".join(dis6280.disasm(code, debugsw.BATTLE_STUB_ADDR, 0, 5))
        self.assertIn("LDA $2228", text)
        self.assertIn("AND #$08", text)  # RUN
        self.assertIn(f"JMP ${debugsw.BATTLE_WINDOW:04X}", text)
        self.assertIn(f"JMP ${debugsw.BATTLE_NORMAL:04X}", text)

    def test_심은_자리와_길이(self):
        p = fake_prog()
        debugsw.reserve(p)
        debugsw.install(p, FAKE_ENC)
        w = {k: d for k, (d, _lab) in p.writes.items()}
        self.assertEqual(w[(debugsw.STUB_BANK, debugsw.STUB_OFF)], debugsw.stub())
        self.assertEqual(
            w[debugsw.KITA_SITE], bytes([0x4C, debugsw.STUB_ADDR & 0xFF, debugsw.STUB_ADDR >> 8, 0xEA, 0xEA])
        )
        self.assertNotIn((0x6A, 0x063), w)  # 필드 SELECT 는 원판대로(퀵메뉴)
        self.assertEqual(w[(debugsw.KEY[0], debugsw.KEY[1] + 1)], b"\x00")  # RUN 개발 루프의 SELECT 검사 무력화
        self.assertEqual(w[debugsw.MENU_GATE], b"\xea\xea\xea")
        self.assertEqual(w[(0x68, debugsw.ITEM_CB_OFF)], debugsw.item_cb_stub())  # 디버그 ITEM! 목록 — 지급하고 다시 그리지 않는 스텁
        self.assertEqual(w[debugsw.ITEM_CB_SITE], bytes([0x20, (0x4000 + debugsw.ITEM_CB_OFF) & 0xFF, (0x4000 + debugsw.ITEM_CB_OFF) >> 8]))
        self.assertEqual(
            w[debugsw.BATTLE_GATE],
            bytes([0x4C, debugsw.BATTLE_STUB_ADDR & 0xFF, debugsw.BATTLE_STUB_ADDR >> 8]),
        )
        self.assertEqual(w[debugsw.BATTLE_STUB[:2]], debugsw.battle_stub())
        bs = w[(0x69, debugsw.BASIC_STR_OFF)]
        self.assertTrue(bs.startswith(bytes([0x18, 0x82, 0x89, debugsw.WIN_W, debugsw.WIN_H, 0x05])))  # 기본 창 머리(원판 그대로 `05` — `15 84` 는 글자를 빨갛게 한다)
        self.assertTrue(bs.endswith(b"\x00"))
        self.assertEqual(bs.count(b"\x60\x01"), 7)  # 줄 머리 `60 01` — 글리프 빈칸(4px)이 커서 박스를 시스템 창처럼 틀에서 4px 떼어 놓는다(ASCII 빈칸 8px 아님)
        self.assertEqual(bs.count(b"\x01"), 7)  # 선택 칸 7(토글 셋 · 레벨 · 소지금 · 워프 · 아이템)
        self.assertEqual(bs.count(b"\x0d"), 6)
        self.assertNotIn(debugsw.MENU_STR[:2], w)  # 원판 창 문자열은 제자리 — 복사 없음
        self.assertGreaterEqual(debugsw.WIN_W, 125)  # 인자 < 125 면 화면 가득 파란 창
        self.assertEqual(w[(0x69, debugsw.TABS_OFF)], debugsw.BASIC_ROW_Y)
        self.assertEqual(w[(0x69, debugsw.TABS_OFF + 3)], debugsw.BASIC_ROW_BITS)
        self.assertEqual(w[(0x69, debugsw.TABS_OFF + 6)], debugsw.BASIC_ROW_INV)
        code = w[(0x69, debugsw.CODE[1])]
        self.assertLessEqual(len(code), debugsw.CODE_ROOM)
        for site in (debugsw.SEL_SITE,):
            self.assertEqual(w[site[:2]][0], 0x4C)
        self.assertEqual(w[debugsw.DISP_SITE[:2]][0], 0x4C)
        self.assertEqual(w[debugsw.TOG_SITE[:2]][0], 0x4C)
        self.assertEqual(w[debugsw.DRAW_SITE[:2]][0], 0x4C)
        self.assertEqual(w[(0x69, debugsw.TITLE_OFF)][:7], bytes.fromhex("18828687831582"))  # 제목 상자(시스템 창과 같은 꼴)
        text = "\n".join(dis6280.disasm(code, 0x6000 + debugsw.CODE[1], 0, 160))
        self.assertIn("JSR $49C1", text)
        self.assertNotIn("INC $284E,X", text)  # 박스 커서(「>」 모드 아님)
        self.assertIn(f"LDY #${debugsw.BASIC_KIND:02X}", text)
        self.assertIn("JSR $498D", text)
        self.assertIn("JMP $4A6A", text)  # 취소 = 디버그 나가기
        self.assertEqual(w[(0x69, debugsw.GOLD_OFF)], debugsw.gold_new())  # +10000(마스터 11-27)
        self.assertEqual(debugsw.gold_new()[:12], bytes.fromhex("a9108d2c33a9278d2d33a900"))
        self.assertEqual(w[debugsw.SPEED_READ], b"\x6f")  # BBR7 → BBR6
        self.assertEqual(w[debugsw.SPEED_HELD], b"\xea" * 6)
        self.assertEqual(w[debugsw.WALL_HEAD], b"\xea" * 3)  # 벽통과: 걷기 판정 머리 건너뛰기 제거(NPC 접촉 살림)
        self.assertEqual(w[debugsw.WALL_BNE], b"\x10")  # 타일 막힘 분기 → 죽은 NOP 칸 스텁
        tj = w[debugsw.WALL_STUB_AT]  # 죽은 NOP 칸 → 새 스텁으로 JMP
        self.assertEqual(tj[0], 0x4C)
        at = ((tj[2] & 0x1F) << 8) | tj[1]
        self.assertEqual(w[(0x6D, at)], debugsw.wall_stub(at))
        st = debugsw.wall_stub(at)  # 이벤트 진행 중($81 bit0)·PATH 켬이면 막힘(JMP $6A33 로), 둘 다 아니면 막힘 무시(JMP $6A29)
        self.assertEqual(st[0], 0x8F)
        self.assertEqual(st[1], debugsw.WALL_EVENT_FLAG)
        self.assertEqual(st[3:5], bytes([0x8F, 0x86]))
        self.assertEqual(st[6:], bytes([0x4C, 0x29, 0x6A, 0x4C, 0x33, 0x6A]))
        self.assertEqual(st[2], 6)  # 둘째 BBS 끝(+6)에서 JMP $6A33(+9)까지 — 이벤트면 막힘으로
        self.assertEqual(st[5], 3)

        def land(z81, z86):  # 스텁을 손으로 따라가 JMP 도착지를 본다(BBS0 = 비트 켜짐이면 분기)
            base, pc, zp = 0x6000 + at, 0x6000 + at, {0x81: z81, 0x86: z86}
            while True:
                o = st[pc - base]
                if o == 0x8F:
                    rel = st[pc - base + 2]
                    pc = pc + 3 + (rel - 256 if rel > 127 else rel) if zp[st[pc - base + 1]] & 1 else pc + 3
                elif o == 0x4C:
                    return st[pc - base + 1] | (st[pc - base + 2] << 8)
                else:
                    raise AssertionError(o)

        self.assertEqual(land(0, 0), 0x6A29)  # 평소 + 벽통과 켬(PATH 꺼짐) = 막힘 무시(원래 디버그 기능)
        self.assertEqual(land(0, 1), 0x6A33)  # 평소 + 벽통과 끔 = 원판대로 막힘
        self.assertEqual(land(1, 0), 0x6A33)  # 이벤트 중 + 벽통과 켬 = 막힘 유지(마스터 12-03)
        self.assertEqual(land(1, 1), 0x6A33)
        for mb, mo in debugsw.MON_SPEED_READS:  # 몬스터 속도 읽기는 주인공 현재 속도($31EA) 대신 기본 속도($31E9)
            self.assertEqual(w[(mb, mo)], b"\xe9")

    def test_ON_OFF_는_시스템_메뉴와_같은_전각(self):
        on, off = debugsw.onoff(FAKE_ENC)
        self.assertEqual((debugsw.ON_TEXT, debugsw.OFF_TEXT), ("ＯＮ", "ＯＦＦ"))
        self.assertTrue(on.startswith(b"\x05") and on.endswith(b"\x00") and off.startswith(b"\x05") and off.endswith(b"\x00"))
        self.assertTrue(on.endswith(b"\x81\x40\x00"))  # 글자 둘 + 이전 OFF 를 덮는 전각 빈칸

    def test_메뉴_글은_한글_이름_일곱_칸(self):
        new = debugsw.basic_string(FAKE_ENC)
        self.assertEqual(new.count(b"\x01"), 7)
        self.assertFalse(any("!" in r for r in debugsw.BASIC_ROWS))  # 「!」 안 붙인다(전 기종 같게, 마스터 11-30)
        self.assertFalse(any(c.isascii() and c.isalnum() for r in debugsw.BASIC_ROWS for c in r))  # 반각 글자는 창에서 위첨자처럼 뜬다 — 전각으로
        self.assertEqual(len(debugsw.BASIC_ROWS), 7)
        self.assertLessEqual(len(new), debugsw.BASIC_STR_ROOM)

    def test_자리_원본이_다르면_멈춘다(self):
        p = fake_prog()
        s = (debugsw.KEY[0] - layout.BANK0) * layout.BANK + debugsw.KEY[1]
        bad = bytearray(p.orig)
        bad[s] = 0
        p2 = layout.Prog(orig=bytes(bad))
        debugsw.reserve(p2)
        with self.assertRaises(AssertionError):
            debugsw.install(p2, FAKE_ENC)


if __name__ == "__main__":
    unittest.main()
