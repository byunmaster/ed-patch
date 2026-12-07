"""실행파일 낱말 표의 구조 계약 — 원본 없이 도는 회귀.

밟은 함정 넷을 그대로 박는다(2026-09-03):

1. **표 자신을 문자열로 셌다** — 규격은 `N = 표[0] / 2` 인데 그걸 모르고 자리를 「그럴듯함」
   으로 넓혔다. ED4 인물 표의 0번이 「１ＢＪａあがざっねふめるェアヴィン」으로 읽혔는데
   그건 표 26바이트를 글자로 디코드한 것이었다.
2. **빈틈을 넘어 움직였다** — 표가 안 가리키는 문자열이 풀 안에 섞여 있다(계급 표의 「力」).
   붙여 싸면 그게 밀린다. 코드가 절대 주소로 가리킬 수 있으니 **빈틈은 닻**이다.
3. **되읽기를 코드표로 했다** — 미해독 한자가 낀 항목이 늘 「다르다」로 나왔다. 재삽입은
   코드표를 안 봐야 한다.
4. **읽힘 비율로 표를 걸렀다** — 0.85 로 뒀더니 ED4 지명 표(100항목, 67%)가 통째로 안 보였다.
"""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import exetext


def make(strings, terms=None, gap=None):
    """[코드열…] → `[표][풀]` 규격 바이트열. `gap` 은 i번 앞에 끼울 미참조 문자열."""
    n = len(strings)
    terms = terms or [0xFFFF] * n
    tbl, pool = [], bytearray()
    for i, codes in enumerate(strings):
        if gap and gap[0] == i:
            pool += struct.pack(f"<{len(gap[1])}H", *gap[1]) + struct.pack("<H", 0xFFFF)
        tbl.append(n * 2 + len(pool))
        pool += struct.pack(f"<{len(codes)}H", *codes) + struct.pack("<H", terms[i])
    return struct.pack(f"<{n}H", *tbl) + bytes(pool)


CM = {c: "가" for c in range(0x40, 0x900)}


class TestExeText(unittest.TestCase):
    def test_table_is_detected_by_its_own_length(self):
        mem = make([[0x40], [0x41, 0x42], [0x43]])
        self.assertEqual(exetext.table_at(mem, 0, CM, min_n=3), 3)

    def test_first_entry_must_be_the_table_size(self):
        """🔴 이 규칙을 모르면 **표 자신이 문자열 하나로 세어진다.**"""
        mem = bytearray(make([[0x40], [0x41]]))
        struct.pack_into("<H", mem, 0, 0x0002)  # 첫 항목을 흐트러뜨린다
        self.assertIsNone(exetext.table_at(bytes(mem), 0, CM, min_n=2))

    def test_identity_rebuild_is_byte_identical(self):
        mem = make([[0x40, 0x41], [0x42], [0x43, 0x44, 0x45]])
        n = exetext.table_at(mem, 0, CM, min_n=3)
        cur = [exetext.raw_string(mem, x)[0] for x in struct.unpack_from(f"<{n}H", mem, 0)]
        out, slack = exetext.rebuild(mem, 0, 0, n, cur)
        self.assertEqual(out, mem)
        self.assertEqual(slack, 0)

    def test_budget_is_pooled_not_per_string(self):
        """짧은 이름에서 빌려 긴 이름에 쓸 수 있다 — 총량만 지키면 된다."""
        mem = make([[0x40, 0x41, 0x42], [0x43, 0x44, 0x45]])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        out, slack = exetext.rebuild(mem, 0, 0, n, [[0x40], [0x43, 0x44, 0x45, 0x46, 0x47]])
        got = [exetext.raw_string(out, x)[0] for x in struct.unpack_from(f"<{n}H", out, 0)]
        self.assertEqual(got, [[0x40], [0x43, 0x44, 0x45, 0x46, 0x47]])
        self.assertEqual(slack, 0)

    def test_over_budget_is_refused(self):
        mem = make([[0x40], [0x41]])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        with self.assertRaises(exetext.ExeTextError):
            exetext.rebuild(mem, 0, 0, n, [[0x40] * 8, [0x41]])

    def test_gap_is_an_anchor(self):
        """🔴 표가 안 가리키는 문자열은 **제자리에 남고**, 아무것도 그걸 넘지 못한다."""
        mem = make([[0x40, 0x41], [0x42, 0x43]], gap=(1, [0x99, 0x98]))
        n = exetext.table_at(mem, 0, CM, min_n=2)
        ch = exetext.chunks(mem, 0, 0, n)
        self.assertEqual(len(ch), 2, "빈틈이 칸을 갈라야 한다")
        # 앞 칸에서 남긴 자리를 뒤 칸이 못 쓴다
        with self.assertRaises(exetext.ExeTextError):
            exetext.rebuild(mem, 0, 0, n, [[0x40], [0x42, 0x43, 0x44, 0x45]])
        out, _ = exetext.rebuild(mem, 0, 0, n, [[0x40, 0x41], [0x42, 0x43]])
        self.assertEqual(out, mem)

    def test_terminator_is_preserved(self):
        """🔴 종결은 표마다 다르다(`0x8002`·`0xFFFF`) — 바꾸면 화면에 안 붙는다."""
        mem = make([[0x40], [0x41]], terms=[0x8002, 0xFFFF])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        out, _ = exetext.rebuild(mem, 0, 0, n, [[0x50], [0x51]])
        self.assertEqual(exetext.raw_string(out, struct.unpack_from("<H", out, 0)[0])[1], 0x8002)

    def test_continuation_string_at_chunk_end_stays_adjacent(self):
        """줄바꿈(0x8000)으로 끝나는 문자열이 칸 끝이고 원판에서 그 바로 뒤가 이어 읽을 문자열(미참조 빈틈)이면, 채움은 앞으로 옮겨 붙음을 지킨다 — 뒤가 0xFFFF 면 설명창이 멈춘다(주문 「소생」, 12-07)."""
        mem = make([[0x40, 0x41, 0x42], [0x43, 0x44, 0x45], [0x46]], terms=[0xFFFF, 0x8000, 0xFFFF], gap=(2, [0x50]))
        out, _ = exetext.rebuild(mem, 0, 0, 3, [[0x40], [0x43], [0x46]])
        w = struct.unpack(f"<{len(out) // 2}H", out)
        i = w.index(0x8000)
        self.assertEqual(w[i + 1], 0x50)

    def test_rebuild_does_not_need_the_charmap(self):
        """미해독 한자가 낀 항목도 그대로 옮겨진다 — 코드표를 보면 그 자리를 빠뜨린다."""
        mem = make([[0x40], [0x7FF, 0x7FE]])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        cur = [exetext.raw_string(mem, x)[0] for x in struct.unpack_from(f"<{n}H", mem, 0)]
        out, _ = exetext.rebuild(mem, 0, 0, n, cur)
        self.assertEqual(out, mem)

    def test_shrink_without_pad_leaves_empty_string_in_slack(self):
        """🔴 실측 사고(ED3, 2026-09-26): 칸이 줄면 남는 슬랙이 `TERM_FFFF` 두 개(=빈
        문자열)로 채워진다. 표를 안 보고 종결마다 이어 읽는 순차 스캔 UI 목록은 그 빈
        문자열을 「목록 끝」으로 읽어 뒤 항목이 안 보인다."""
        mem = make([[0x50, 0x51], [0x40, 0x41, 0x42]], terms=[0x8000, 0x8000])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        out, slack = exetext.rebuild(mem, 0, 0, n, [[0x50, 0x51], [0x40]])
        self.assertEqual(slack, 4)
        second = struct.unpack_from(f"<{n}H", out, 0)[1]
        codes, term = exetext.raw_string(out, second)
        self.assertEqual((codes, term), ([0x40], 0x8000))
        # 그 뒤에 남는 슬랙이 빈 문자열(종결부터 바로 또 종결)이다
        after = struct.unpack_from("<H", out, second + 2 * 2)[0]
        self.assertTrue(exetext.is_term(after))

    def test_pad_code_extends_last_chunk_entry_instead_of_faking_a_list_end(self):
        """`pad_code` 를 주면 슬랙이 **마지막 조각의 글자열**로 늘어나고(종결 앞), 화면엔 안
        보이는 채움 글자만 늘 뿐 슬랙 자리에 새 빈 문자열이 생기지 않는다(위 함정의 수정)."""
        mem = make([[0x50, 0x51], [0x40, 0x41, 0x42]], terms=[0x8000, 0x8000])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        out, slack = exetext.rebuild(mem, 0, 0, n, [[0x50, 0x51], [0x40]], pad_code=0x99)
        self.assertEqual(slack, 0, "채움 글자로 다 썼으니 슬랙은 안 남는다")
        second = struct.unpack_from(f"<{n}H", out, 0)[1]
        codes, term = exetext.raw_string(out, second)
        self.assertEqual((codes, term), ([0x40, 0x99, 0x99], 0x8000))
        # 종결이 칸의 원래 끝자리 그대로다 — 뒤에 다른 문자열이 있었다면 그 시작이 안 밀린다
        self.assertEqual(len(out), len(mem))

    def test_pad_code_does_not_touch_untouched_chunks(self):
        """짧아지지 않은 칸은 `pad_code` 를 줘도 그대로다."""
        mem = make([[0x40, 0x41], [0x42, 0x43]])
        n = exetext.table_at(mem, 0, CM, min_n=2)
        cur = [exetext.raw_string(mem, x)[0] for x in struct.unpack_from(f"<{n}H", mem, 0)]
        out, slack = exetext.rebuild(mem, 0, 0, n, cur, pad_code=0x99)
        self.assertEqual(out, mem)
        self.assertEqual(slack, 0)


class TestDetachedAndFixed(unittest.TestCase):
    """2026-09-27 — 표 규격 밖이라 **빌드가 통째로 건너뛰던** 두 자리(아이템·인물 이름).

    스캐너가 「표 없음」이라 하면 빌드는 조용히 넘어가고 화면엔 일본어가 남는다 — 실패가 아니라
    누락이라 게이트도 초록이었다. 여기서 박는 계약은 둘: 떨어진 표도 `rebuild` 로 싸진다 ·
    고정 칸은 모양(글자·0 채움·마지막 0xFFFF)을 지키고 넘치면 운다.
    """

    def test_rebuild_works_when_table_is_away_from_base(self):
        """아이템 표처럼 표 주소 ≠ base 여도 `rebuild` 가 풀을 싸고 표를 고친다."""
        pool = bytearray(b"\x00\x00")  # base 자리(빈 이름) — 실물처럼 풀 앞에 한 워드
        offs = []
        for codes in ([0x40, 0x41], [0x42, 0x43, 0x44]):
            offs.append(len(pool))
            pool += struct.pack(f"<{len(codes)}H", *codes) + struct.pack("<H", 0xFFFF)
        tbl = struct.pack("<2H", *offs)
        mem = bytearray(tbl + bytes(pool))
        base = len(tbl)
        out, _ = exetext.rebuild(bytes(mem), 0, base, 2, [[0x50], [0x51, 0x52]])
        got = [exetext.raw_string(out, base + x)[0] for x in struct.unpack_from("<2H", out, 0)]
        self.assertEqual(got, [[0x50], [0x51, 0x52]])

    def test_fixed_slot_keeps_shape(self):
        """넷 글자 → 셋 글자: 뒤는 0, 마지막 워드는 0xFFFF 그대로, 칸 크기 불변."""
        slot = bytearray(struct.pack("<7H", 0xA6, 0xD2, 0xD7, 0x98, 0, 0, 0xFFFF))
        exetext.write_fixed_slot(slot, 0, 7, [0x100, 0x101, 0x102])
        self.assertEqual(struct.unpack("<7H", slot), (0x100, 0x101, 0x102, 0, 0, 0, 0xFFFF))

    def test_fixed_slot_refuses_overflow(self):
        """칸(6글자)을 넘으면 운다 — 다음 사람의 이름을 덮지 않는다."""
        slot = bytearray(struct.pack("<7H", 0x40, 0, 0, 0, 0, 0, 0xFFFF))
        with self.assertRaises(exetext.ExeTextError):
            exetext.write_fixed_slot(slot, 0, 7, list(range(0x40, 0x47)))


class TestGapStrings(unittest.TestCase):
    """🔴 표가 안 가리키는 문자열(빈틈의 닻)을 **제자리에서만** 바꾼다 — 월드맵 장소 패널(마스터 실기 10-08)."""

    def _mem(self):
        mem = make([[0x40], [0x41, 0x42]], terms=[0x8002, 0x8000], gap=(1, [0x50, 0x51, 0x52, 0x53]))
        t = {"table": 0, "base": 0, "n": 2}
        return bytearray(mem), t

    def test_gap_is_found_and_table_targets_are_not(self):
        mem, t = self._mem()
        gaps = exetext.gap_strings(bytes(mem), [t], 4, len(mem))
        self.assertEqual([g[1] for g in gaps], [[0x50, 0x51, 0x52, 0x53]])

    def test_write_in_place_keeps_length_and_term(self):
        mem, t = self._mem()
        off, codes, term = exetext.gap_strings(bytes(mem), [t], 4, len(mem))[0]
        before = len(mem)
        exetext.write_in_place(mem, off, codes, term, [0x60, 0x61])
        self.assertEqual(len(mem), before)
        self.assertEqual(exetext.raw_string(bytes(mem), off), ([0x60, 0x61], term))
        # 남는 칸은 0 — 뒤 문자열의 시작은 안 움직인다
        self.assertEqual(struct.unpack_from("<2H", mem, off + 6), (0, 0))

    def test_longer_text_is_refused_and_nothing_is_written(self):
        mem, t = self._mem()
        off, codes, term = exetext.gap_strings(bytes(mem), [t], 4, len(mem))[0]
        snap = bytes(mem)
        with self.assertRaises(exetext.ExeTextError):
            exetext.write_in_place(mem, off, codes, term, [1, 2, 3, 4, 5])
        self.assertEqual(bytes(mem), snap)

    def test_changed_original_is_refused(self):
        mem, t = self._mem()
        off, codes, term = exetext.gap_strings(bytes(mem), [t], 4, len(mem))[0]
        mem[off] ^= 1
        with self.assertRaises(exetext.ExeTextError):
            exetext.write_in_place(mem, off, codes, term, [1])


class TestPanel(unittest.TestCase):
    """🔴 월드맵 장소 패널 — `0x8002` 로 끝나는 문자열 안의 제어 열은 원판 그대로, 글자만 줄마다 가운데(마스터 실기 10-08)."""

    def _mem(self, words):
        return bytearray(struct.pack(f"<{len(words)}H", *words))

    def test_units_and_lines(self):
        # 「AAAAA ⏎ ··B」 (5자 · 들여 2 + 1자) + 끝, 그리고 단독 「CCC」
        mem = self._mem([1, 2, 3, 4, 5, 0x8000, 0, 0, 6, 0x8002, 7, 8, 9, 0x8002])
        units = exetext.panel_units(bytes(mem), 0, len(mem))
        self.assertEqual(units, [[(0, 5), (12, 3)], [(20, 3)]])
        self.assertEqual(exetext.panel_line_text(bytes(mem), 12, 3), (2, [6], 0))

    def test_put_line_keeps_controls_and_indent(self):
        mem = self._mem([1, 2, 3, 4, 5, 0x8000, 0, 0, 6, 0x8002])
        orig = bytes(mem)
        exetext.put_panel_line(mem, 0, 5, [9, 9, 9], 1)
        exetext.put_panel_line(mem, 12, 3, [8], 2)
        self.assertEqual(list(struct.unpack_from("<5H", mem, 0)), [0, 9, 9, 9, 0])
        self.assertEqual(list(struct.unpack_from("<3H", mem, 12)), [0, 0, 8])
        self.assertEqual(exetext.panel_structure_problems(orig, bytes(mem), 0, len(mem)), [])

    def test_line_longer_than_its_span_is_refused(self):
        mem = self._mem([1, 2, 3, 0x8002])
        with self.assertRaises(exetext.ExeTextError):
            exetext.put_panel_line(mem, 0, 3, [1, 2, 3, 4], 3)

    def test_match_panel_key_uses_wildcards_for_codes_missing_from_the_charmap(self):
        """코드표에 없는 한자(`冬至の路` 의 至)가 낀 줄도 사전 열쇠로 찾는다 — 못 찾으면 그 줄이 일본어로 남는다."""
        import textenc

        cm = {c: ch for c, ch in textenc.charmap("ed3").items()}
        inv = {ch: c for c, ch in cm.items()}
        codes = [inv["冬"], 0x7FF, inv["の"], inv["路"]]  # 0x7FF = 코드표에 없는 자리
        self.assertEqual(exetext.match_panel_key(codes, "ed3", {"冬至の路": "동지의 길", "冬雪の路": "x"}), "冬至の路" if False else None)
        self.assertEqual(exetext.match_panel_key(codes, "ed3", {"冬至の路": "동지의 길"}), "冬至の路")
        self.assertEqual(exetext.match_panel_key([inv["冬"], inv["の"]], "ed3", {"冬の": "x"}), "冬の")

    def test_changing_a_control_word_is_caught(self):
        mem = self._mem([1, 2, 0x8000, 3, 0x8002])
        orig = bytes(mem)
        struct.pack_into("<H", mem, 4, 0xFFFF)  # 칸 채움 `0xFFFF` 가 줄바꿈 자리에 — 목록이 끊기던 사고
        self.assertTrue(exetext.panel_structure_problems(orig, bytes(mem), 0, len(mem)))


if __name__ == "__main__":
    unittest.main()


class TestTailSharing(unittest.TestCase):
    def _data(self, strs, total):
        """표(u16 N개) + 풀(칸 하나, 종결 0x8002) — 풀 총량이 `total` 바이트인 가짜 실행파일."""
        n = len(strs)
        base = 2 * n
        raw, ents = b"", []
        for codes in strs:
            ents.append(len(raw))  # 풀 상대 오프셋(표 바로 뒤가 base)
            raw += struct.pack(f"<{len(codes)}H", *codes) + struct.pack("<H", 0x8002)
        assert len(raw) == total
        return struct.pack(f"<{n}H", *ents) + raw, n, base

    def test_tail_is_shared_only_when_over_budget(self):
        # 철열쇠(3) 강열쇠 대신 강철열쇠(4) 를 넣으면 한 칸이 넘친다 — 철열쇠 ⊂ 강철열쇠 라 겹친다.
        data, n, base = self._data([[1, 2, 3], [4, 5, 3], [6, 7, 3]], 24)
        want_all = [[5, 2, 3], [9, 5, 2, 3], [6, 7, 3]]  # 13 단어 = 26B > 24B
        new, _slack = exetext.rebuild(data, 0, base, n, want_all)
        ents = struct.unpack_from(f"<{n}H", new, 0)
        for i, want in enumerate(want_all):
            codes, term = exetext.raw_string(new, base + ents[i])
            self.assertEqual((codes, term), (want, 0x8002))
        self.assertEqual(ents[0], ents[1] + 2)  # 꼬리를 공유한다

    def test_fitting_chunk_layout_is_unchanged(self):
        data, n, base = self._data([[1, 2, 3], [4, 5, 3], [6, 7, 3]], 24)
        new, _ = exetext.rebuild(data, 0, base, n, [[1, 2, 3], [4, 5, 3], [6, 7, 3]])
        self.assertEqual(new, data)


class TestPanelRelayout(unittest.TestCase):
    """칸이 모자란 패널 줄을 늘리고 뒤·표를 민다 — 제어 코드 순서열 불변, 표는 같은 줄을 가리킨다."""

    def _exe(self):
        # 영역 [0x100, 0x120): 줄 A(3칸) 8000 줄 B(2칸) 8002 / 꼬리 0 — 표 [0x20]: A, B, 끝(8002 자리)
        exe = bytearray(0x200)
        words = [0x11, 0x12, 0x13, 0x8000, 0x21, 0x22, 0x8002] + [0] * 9
        struct.pack_into(f"<{len(words)}H", exe, 0x100, *words)
        # 표: 시작 0x20 기준 오프셋 — A=0xE0, B=0xE8, 8002=0xEE
        struct.pack_into("<3H", exe, 0x20, 0xE0, 0xE8, 0xEE)
        return exe

    def test_grow_shifts_tail_and_table(self):
        old = exetext.PANEL.get("ed3"), exetext.PANEL_TABLE.get("ed3")
        exetext.PANEL["ed3"], exetext.PANEL_TABLE["ed3"] = (0x100, 0x120), (0x20, 3)
        try:
            exe = self._exe()
            orig = bytes(exe)
            ins = [(0x100 + 2 * 3, 1)]  # 줄 A 뒤에 한 칸
            self.assertEqual(exetext.panel_relayout(exe, "ed3", ins), 1)
            w = struct.unpack_from("<8H", exe, 0x100)
            self.assertEqual(w, (0x11, 0x12, 0x13, 0, 0x8000, 0x21, 0x22, 0x8002))
            self.assertEqual(struct.unpack_from("<3H", exe, 0x20), (0xE0, 0xEA, 0xF0))  # A 는 그대로, 뒤는 2B 밀림
            self.assertEqual(exetext.panel_structure_problems(orig, bytes(exe), 0x100, 0x120), [])
        finally:
            exetext.PANEL["ed3"], exetext.PANEL_TABLE["ed3"] = old[0], old[1]

    def test_strip_leads_frees_tail_and_remaps_table(self):
        old = exetext.PANEL.get("ed3"), exetext.PANEL_TABLE.get("ed3")
        exetext.PANEL["ed3"], exetext.PANEL_TABLE["ed3"] = (0x100, 0x120), (0x20, 3)
        try:
            exe = bytearray(0x200)
            words = [0, 0, 0x11, 0x12, 0x8000, 0, 0x21, 0x8002] + [0] * 8
            struct.pack_into(f"<{len(words)}H", exe, 0x100, *words)
            struct.pack_into("<3H", exe, 0x20, 0xE0, 0xEA, 0xEE)  # A=줄 시작, B=0x8000 뒤 줄, 8002 자리
            orig = bytes(exe)
            self.assertEqual(exetext.panel_strip_leads(exe, "ed3"), 3)  # 앞 0 둘 + 하나
            self.assertEqual(struct.unpack_from("<8H", exe, 0x100), (0x11, 0x12, 0x8000, 0x21, 0x8002, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)[:8])
            self.assertEqual(struct.unpack_from("<3H", exe, 0x20), (0xE0, 0xE6, 0xE8))
            self.assertEqual(exetext.panel_structure_problems(orig, bytes(exe), 0x100, 0x120), [])
        finally:
            exetext.PANEL["ed3"], exetext.PANEL_TABLE["ed3"] = old[0], old[1]

    def test_refuses_when_tail_too_short(self):
        old = exetext.PANEL.get("ed3"), exetext.PANEL_TABLE.get("ed3")
        exetext.PANEL["ed3"], exetext.PANEL_TABLE["ed3"] = (0x100, 0x120), (0x20, 3)
        try:
            with self.assertRaises(exetext.ExeTextError):
                exetext.panel_relayout(self._exe(), "ed3", [(0x106, 20)])
        finally:
            exetext.PANEL["ed3"], exetext.PANEL_TABLE["ed3"] = old[0], old[1]
