"""조판 메모(`check_typeset_all.install`)가 `typeset.wrap` 결과와 부수효과(`LAST_SPANS`)를 바꾸지 않는다 · 플래그가 다르면 키가 갈린다."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import typeset  # noqa: E402
import check_typeset_all as cta  # noqa: E402

TEXT = "가나다라마바사 아자차카타파하 가나다라마바사 아자차카타파하 가나다라마바사 아자차카타파하."


class MemoTest(unittest.TestCase):
    def test_same_result_and_spans(self):
        dm = typeset._dict()
        ml = typeset.maxlens(typeset.candidates(dm))
        want = typeset.wrap(TEXT, dm, ml, rules=True)
        spans = list(typeset.LAST_SPANS)
        orig, one = typeset.wrap, typeset.ONELINE
        try:
            cta.install()
            for _ in range(2):  # 계산 · 적중
                typeset.LAST_SPANS = []
                self.assertEqual(typeset.wrap(TEXT, dm, ml, rules=True), want)
                self.assertEqual(typeset.LAST_SPANS, spans)
            typeset.ONELINE = not typeset.ONELINE  # 플래그가 다르면 다시 계산한다(키가 다르다)
            before = cta.STATS["miss"]
            typeset.wrap(TEXT, dm, ml, rules=True)
            self.assertEqual(cta.STATS["miss"], before + 1)
        finally:
            typeset.ONELINE = one
            typeset.wrap = orig


if __name__ == "__main__":
    unittest.main()
