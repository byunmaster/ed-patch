"""책 쪽 다시 싸기(`book_layout`)와 어절 채움(`reinsert_book.greedy`) — 원본 없이 도는 회귀 테스트(12-03 책 재검사)."""

import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import book_layout as P
import reinsert_book as R

SP = "　"


def sj(t):
    return t.encode("shift_jis")


def make(pages):
    """머리(쪽 포인터 하나씩 든 12B 레코드) + 쪽 블록들 → 파일 bytes."""
    head = 12 * len(pages)
    body = bytearray()
    ats = []
    for lines in pages:
        while (head + len(body)) % 4:
            body += b"\x09"  # 원판처럼 정렬 자리에 쓰레기 바이트
        at = head + len(body)
        ats.append(at)
        o = at + 4 * (len(lines) + 1)
        tbl = b""
        strs = b""
        for t in lines:
            tbl += struct.pack(">I", o)
            strs += sj(t) + b"\0"
            o += len(sj(t)) + 1
        body += tbl + b"\0\0\0\0" + strs
    hdr = b"".join(struct.pack(">III", a, 0, 0) for a in ats)
    return bytes(hdr + body)


class Layout(unittest.TestCase):
    def test_pages_found_and_header_not_mistaken(self):
        b = make([["あい", SP, "うえお"], ["かき"]])
        pg = P.pages(b)
        self.assertEqual([len(g["ptrs"]) for g in pg], [3, 1])
        self.assertEqual(P.lines(b, pg[0])[2], sj("うえお"))

    def test_repack_changes_line_count_and_fixes_header(self):
        b = make([["あいうえお" + SP * 3, "かき"], ["さし"]])
        pg = P.pages(b)
        out = bytearray(b)
        raws = [[sj("あ"), sj("い"), sj("う")], [sj("さし")]]
        self.assertEqual(P.repack_all(out, b, pg, raws), 0)
        self.assertEqual(len(out), len(b))
        pg2 = P.pages(bytes(out))
        self.assertEqual([P.lines(bytes(out), g) for g in pg2], raws)
        #   머리의 쪽 포인터가 새 자리를 가리킨다
        self.assertEqual(
            [struct.unpack(">I", out[12 * k : 12 * k + 4])[0] for k in range(2)],
            [g["at"] for g in pg2],
        )

    def test_repack_refuses_overflow_without_writing(self):
        b = make([["あ"], ["い"]])
        pg = P.pages(b)
        out = bytearray(b)
        over = P.repack_all(out, b, pg, [[sj("あいうえおかきくけこ")], [sj("い")]])
        self.assertGreater(over, 0)
        self.assertEqual(bytes(out), b)


class Greedy(unittest.TestCase):
    def test_fills_from_the_front(self):
        g = R.greedy("가나다　라마바　사아자　차카타　파하가　나다라")
        self.assertEqual(g, ["가나다　라마바　사아자", "차카타　파하가　나다라"])

    def test_punctuation_may_hang_on_13th_cell(self):
        g = R.greedy("가나다라　마바사　자차카．")  # 12칸 + 끝 부호
        self.assertEqual(len(g), 1)
        g = R.greedy("가나다라　마바사　자차카타")  # 13칸 글자는 안 건다
        self.assertEqual(len(g), 2)

    def test_break_after_sentence_punctuation_without_space(self):
        g = R.greedy("가나다라마바사．아자차카타파하")
        self.assertEqual(g, ["가나다라마바사．", "아자차카타파하"])

    def test_hard_break_and_indent_kept(self):
        g = R.greedy("　　가나｣|다라")
        self.assertEqual(g, ["　　가나｣", "다라"])

    def test_half_quotes_count_half(self):
        g = R.greedy("｢가나다라마바사아자차카｣")  # 11자 + 반각 둘 = 12칸
        self.assertEqual(len(g), 1)

    def test_too_long_word_is_refused(self):
        self.assertIsNone(R.greedy("가" * 14))


if __name__ == "__main__":
    unittest.main()
