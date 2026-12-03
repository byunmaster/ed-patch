import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kanma_voice as K


class KanmaVoiceTest(unittest.TestCase):
    def test_glyph_wait_counts_until_last_glyph(self):
        g, w, s = K.glyph_wait("가나", "/{f05}다라{w10}마{w20}", 7)
        self.assertEqual(g, 2 * 7 + 3 * 5)  # 화자 2자는 앞 속도 · 본문 3자는 f05
        self.assertEqual(w, 0x10)  # 마지막 글자 뒤 대기(0x20)는 세지 않는다
        self.assertEqual(s, 5)

    def test_with_scale_min_speed_and_drop_zero_wait(self):
        t = K.with_scale("/{f05}가{w01}나{w40}다", 0.1, 0.1, 7)
        self.assertIn("{f01}", t)
        self.assertNotIn("{w01}", t)  # 0 으로 반올림된 대기는 표기를 뺀다
        self.assertIn("{w06}", t)

    def test_with_scale_inserts_speed_when_missing(self):
        self.assertTrue(K.with_scale("/가나", 1.0, 1.0, 7).startswith("/{f07}"))

    def test_fit_keeps_already_fitting(self):
        txt = "/{f01}가"
        self.assertEqual(K.fit_one("", txt, 600, 7), txt)

    def test_fit_shrinks_to_target(self):
        spk, txt = "프래드", "/{f10}" + "가" * 20 + "{w80}나"
        out = K.fit_one(spk, txt, 300, 7)
        g, w, _ = K.glyph_wait(spk, out, 7)
        self.assertLessEqual(K.predict(g, w) + K.HI, 300 - K.START_DELAY - K.TAIL)


if __name__ == "__main__":
    unittest.main()
