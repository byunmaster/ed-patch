"""조판·압축 디스크 캐시(`pages_cache`) — 적중이 계산과 같고, 거짓 적중을 대조 모드가 잡는다. 원본 없이 돈다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pages_cache
import typeset


class PagesCache(unittest.TestCase):
    def setUp(self):  # 실제 캐시 파일을 건드리지 않게 임시 저장소로 돌린다
        import tempfile

        self.tmp = tempfile.TemporaryDirectory()
        self._old = (pages_cache._store, pages_cache._path, pages_cache._new, dict(pages_cache._memo_stores))
        pages_cache._store, pages_cache._path, pages_cache._new = {}, Path(self.tmp.name) / "pages-t.pkl", 0

    def tearDown(self):
        pages_cache._store, pages_cache._path, pages_cache._new = self._old[:3]
        pages_cache._memo_stores.clear()
        pages_cache._memo_stores.update(self._old[3])
        pages_cache._memo_new.discard("unit")
        self.tmp.cleanup()

    def test_적중_결과가_계산과_같다(self):
        text = "안녕하세요. 오늘은 날씨가 좋네요. 그렇죠? 정말 좋아요."
        want = typeset._pages_real(text, speaker=False)
        a = typeset.pages(text, speaker=False)
        b = typeset.pages(text, speaker=False)  # 적중
        self.assertEqual(a, want)
        self.assertEqual(b, want)
        b.append(["변조"])  # 호출자가 고쳐도 저장본이 안 바뀐다
        self.assertEqual(typeset.pages(text, speaker=False), want)

    def test_상태가_다르면_다른_키(self):
        text = "가나다라마바사 아자차카타파하 가나다라마바사 아자차카타파하"
        old = typeset.LINES
        try:
            a = typeset.pages(text, speaker=False)
            typeset.LINES = 2
            b = typeset.pages(text, speaker=False)
        finally:
            typeset.LINES = old
        self.assertNotEqual(a, b)
        self.assertEqual(typeset.pages(text, speaker=False), a)

    def test_대조_모드는_거짓_적중을_잡는다(self):
        pages_cache._memo_stores["unit"] = (Path(self.tmp.name) / "unit.pkl", {})
        r1 = pages_cache.memo("unit", ("k",), lambda: b"x")
        self.assertEqual(r1, b"x")
        pages_cache.VERIFY = True
        try:
            with self.assertRaises(SystemExit):
                pages_cache.memo("unit", ("k",), lambda: b"y")
        finally:
            pages_cache.VERIFY = False


if __name__ == "__main__":
    unittest.main()
