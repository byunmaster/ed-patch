"""디버그 「S」(이동 속도) — 자리 안 넘침 · 고리·분기 바이트 검산 · 원판 기대 바이트(원본이 있을 때). 꺼진 상태(제품)의 불변은 게이트(롬 sha1)가 본다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import debug_speed as d


class DebugSpeed(unittest.TestCase):
    def test_sizes(self):
        self.assertLessEqual(len(d.stub()), 56)  # 뱅크 0x70 +0x1E88 FF 56B
        self.assertLessEqual(len(d.tog_code()), 56)  # 뱅크 0x69 +0x1FC8 FF 56B
        self.assertEqual(len(d.rows_code()), len(d.ROWS_OLD))  # 52B 안 — 남는 칸은 NOP
        self.assertEqual(len(d.labels7()), 21)

    def test_stub_branches_land(self):
        s = d.stub()
        self.assertEqual(s[:3], bytes([0xAD, 0x39, 0xCF]))  # LDA $CF39
        tgt = 5 + s[4]  # BNE scr → `LDY #2`(A0 02)
        self.assertEqual(s[tgt : tgt + 2], bytes([0xA0, 0x02]))
        # `$7C/$7D` 는 늘 표 값(STA $7C · STA $7D · STA $D5), S 켬일 때만 `$D5` 를 두 배(ASL · STA $D5)
        self.assertIn(bytes([0x85, 0x7C]), s)
        self.assertIn(bytes([0x85, 0x7D, 0x85, d.PLAYER_HI]), s)
        self.assertIn(bytes([0x0A, 0x85, d.PLAYER_HI]), s)
        self.assertNotIn(bytes([0x64, 0x7C]), s)  # 옛 STZ $7C(전역 0400) 없음
        # 표는 원판 `[0200, 01AB, 0100]`
        self.assertEqual(s[-6:], bytes.fromhex("0002ab010001"))

    def test_player_hi_sites(self):
        import common

        sec = common.track_data(34 + (d.PLAYER_HI_BANK - 0x68) * 4, 4)
        if not sec:
            self.skipTest("원본 없음")
        for off in d.PLAYER_HI_SITES:
            self.assertEqual(sec[off], 0x7D, hex(off))  # SBC/ADC $7D 의 피연산자
            self.assertIn(sec[off - 1], (0xE5, 0x65), hex(off))

    def test_toggle_returns_carry(self):
        t = d.tog_code()
        self.assertEqual(t[0:3], bytes([0xAC, 0xA5, 0x37]))  # LDY $37A5 — 커서 색인(0 = S)으로 분기
        self.assertEqual(t[-2:], bytes([0x18, 0x60]))  # CLC / RTS

    def test_original_bytes(self):
        import common

        if not common.ORIG_ISO.exists():
            self.skipTest("원본 없음")
        rel = lambda bank, off: 34 + (bank - 0x68) * 4 + off // common.USER
        for bank, off, old in (
            (d.SITE_BANK, d.SITE_OFF, d.SITE_OLD),
            (0x6E, d.TOG_SITE_OFF, d.TOG_OLD),
            (0x6E, d.ROWS_OFF, d.ROWS_OLD),
            (0x6E, d.COUNT_OFF, bytes([6])),
            (0x6E, d.CURPTR_OFF, bytes([0xB0])),
        ):
            sec = common.user_sector(rel(bank, off))
            o = off % common.USER
            self.assertEqual(sec[o : o + len(old)], old, hex(off))
        self.assertEqual(len(d.labels7()), 21)  # 원판 라벨 줄 검산은 labels7() 안 assert

    def test_site_no_hide(self):
        # M 은 원판대로 접촉 검사만 막는다 — 호출 자리는 먼 호출 뒤 NOP 넷(몬스터 숨김 JSR 없음)
        self.assertEqual(len(d.site_new()), 10)
        self.assertEqual(d.site_new()[6:], b"\xea" * 4)

    def test_e_fill(self):
        em = d.e_main()
        self.assertEqual(len(em), len(d.E_FILL_OLD))
        self.assertEqual(len(d.E_WRITE), 17)
        # 레벨(+3) → 먼 호출(뱅크 0x6D `$859F`) → 문턱 − EP → 문턱이 작으면 건너뜀(BCC) → 쓰기 호출
        self.assertEqual(em[:6], bytes([0xA0, 0x03, 0xB1, 0x10, 0x85, 0xF8]))
        self.assertEqual(em[6:12], bytes([0x20, 0xD8, 0x4F, 0x04, 0x9F, 0x85]))
        bcc = em.index(0x90, 12)
        self.assertEqual(
            bcc + 2 + em[bcc + 1], len(em)
        )  # 건너뛰면 영역 끝(다음 파티원 처리)으로 간다
        self.assertEqual(em[bcc + 2], 0x20)


if __name__ == "__main__":
    unittest.main()
