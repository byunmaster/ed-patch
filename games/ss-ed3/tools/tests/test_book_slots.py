"""책 전용 글리프 칸(`book_map.json`) 회귀 — 본 배정의 **안 나오는 음절 칸**을 제자리에서 쓴다(12-03).

🔴 지키는 것: ① 책 칸이 겹치지 않고 다른 배정(내림·합자·크레딧)·코드 예약 칸과 안 부딪힌다 ② 책 칸은 본 배정 칸이다(새 칸을 안 넓혔다)
③ 그 칸에 앉은 본 음절이 한글판 어디에도 안 나온다 — 나오면 책 글리프가 그 글자를 덮어 **조용히 딴 글자**가 된다(`hangul_map.load` 가 가려 빌드가 멈추지만 게이트에서 먼저 잡는다).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import codearea as CA
import hangul_map as H


def _book():
    if not os.path.exists(H.BOOK_PATH):
        return None
    import json

    with open(H.BOOK_PATH, encoding="utf-8") as f:
        return json.load(f)


class BookSlots(unittest.TestCase):
    def test_book_slots_are_unused_main_slots(self):
        doc = _book()
        if doc is None or not os.path.exists(H.MAP_PATH):
            return
        slots = doc["slots"]
        self.assertEqual(len(slots), len(set(slots)), "책 칸이 겹친다")
        raw = H.load_raw()
        main_slots = set(raw.values())
        assert set(slots) <= main_slots, "책 칸이 본 배정 밖이다(새 칸을 넓혔다)"
        others = set(H.load_low().values()) | set(H.load_liga().values()) | set(H.load_cred().values())
        assert not (set(slots) & others), "책 칸이 내림·합자·크레딧 칸과 겹친다"
        assert not (set(slots) & CA.RESERVED_SLOTS), "책 칸이 코드 예약 칸에 앉았다"
        used = H.source_syllables()
        inv = {i: ch for ch, i in raw.items()}
        hit = sorted(inv[i] for i in slots if inv[i] in used)
        assert not hit, f"책 칸에 앉은 본 음절이 문안에 나온다: {hit[:10]}"


    def test_shadowed_syllables_not_encodable(self):
        doc = _book()
        if doc is None or not os.path.exists(H.MAP_PATH):
            return
        raw, cur = H.load_raw(), H.load()
        assert set(raw) - set(cur) == {ch for ch, i in raw.items() if i in set(doc["slots"])}


class BookTune(unittest.TestCase):
    def test_tuned_glyphs_are_drawable_and_in_book_map(self):
        import build_font as BF

        doc = _book()
        if doc is None:
            return
        tuned = BF.tuned_cells()  # 그릴 수 없는 화소쌍이면 여기서 멈춘다
        self.assertFalse(set(tuned) - set(doc["chars"]), "손질본 글자가 책 배정에 없다")


if __name__ == "__main__":
    unittest.main()
