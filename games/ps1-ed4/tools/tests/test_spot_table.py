"""서는 자리 표 압축(3바이트 항목) — 61곳 전부가 압축 전 값(`qa_spots.json`)과 같게 풀리는지, 자리 없는 줄은 None 인지 값을 대조한다."""

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import qa_list as LST


class SpotTable(unittest.TestCase):
    def test_61곳_전부_압축_전_값과_같다(self):
        with open(os.path.join(HERE, "..", "qa_spots.json")) as f:
            spots = json.load(f)
        rows = [p for p in sorted(int(k) for k in LST._load_places()) if p not in LST.PLACE_HIDDEN]
        table = LST.spot_table()
        self.assertEqual(len(table), 3 * len(rows))
        n = 0
        for i, p in enumerate(rows):
            got = LST.spot_decode(table, i)
            if str(p) in spots:
                want = tuple(spots[str(p)]) + ((2,) if len(spots[str(p)]) == 3 else ())
                self.assertEqual(got, want, f"장소 {p}")
                n += 1
            else:
                self.assertIsNone(got, f"장소 {p}")
        self.assertGreater(n, 50)


if __name__ == "__main__":
    unittest.main()
