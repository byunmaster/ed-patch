"""대사 창 경계를 원판 창 내용에 맞추는 `pagesplit`(마스터 11-29) — 가짜 문장(원문 인용 없음)으로 본다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "shared"))
import pagesplit


class PageSplit(unittest.TestCase):
    def test_원판_창_끝이_문장_끝이면_한글_문장_끝에서_가른다(self):
        jp = "あいうえお。かきくけこ。{13}さしすせそ。"
        out = pagesplit.propose("가나다라마. 바사아자차. 카타파 하거너.", jp)
        self.assertEqual(out[0], "가나다라마. 바사아자차.\f카타파 하거너.")
        self.assertEqual(out[1], "sure")

    def test_원판_창이_절_중간에서_끝나면_같은_종류의_한글_절_끝에서_가른다(self):
        jp = "あいうえおなので、{13}かきくけこさしすせそ。"  # 이유 절 뒤에서 끝나는 창
        out = pagesplit.propose("가나다라마이라 바사아자 차카타파하 거너더러.", jp)
        self.assertEqual(out[0], "가나다라마이라\f바사아자 차카타파하 거너더러.")

    def test_글자_비율이_아니라_뜻_대응이다(self):
        # 글자 비율로는 「가나다라마바 사아자차카」 쯤이지만, 원판 창이 「…ので、」 로 끝나니 이유 절 뒤(이라)에서 가른다
        jp = "あいうなので、{13}かきくけこさしすせそたちつて。"
        out = pagesplit.propose("가나다이라 마바사아자차카타파하 거너더러머버서어저처커터퍼.", jp)
        self.assertTrue(out[0].startswith("가나다이라\f"))

    def test_화자_머리는_비율에_안_든다(self):
        jp = "{16}ながいなまえのひと{14}\nあいうえお。{13}かきくけこ。"
        out = pagesplit.propose("가나다라마. 바사아 자차카.", jp)
        self.assertEqual(out[0], "가나다라마.\f바사아 자차카.")

    def test_창_하나짜리는_손대지_않는다(self):
        self.assertIsNone(pagesplit.propose("가나다라마.", "あいうえお。"))

    def test_짧은_감탄_문장은_뒤_문장에_붙는다(self):
        jp = "あいうえお。{13}えっ、かきくけこ？そんなさしすせそ。"
        out = pagesplit.propose("가나다라마. 어? 바사아자차? 카타파하거너더.", jp)
        self.assertEqual(out[0], "가나다라마.\f어? 바사아자차? 카타파하거너더.")


if __name__ == "__main__":
    unittest.main()
