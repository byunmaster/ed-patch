import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice_editor_apply as A


class ApplyTest(unittest.TestCase):
    def test_offset_and_target(self):
        rows = [
            {"key": "386:1:2", "offset": 12, "target": None, "frames_jp": 100},
            {"key": "386:1:3", "offset": None, "target": 130, "frames_jp": 100},
            {"key": "386:1:4", "offset": None, "target": None, "frames_jp": 100},
        ]
        t = A.rows_to_table(rows)
        self.assertEqual(t, {"386:1:2": 12.0, "386:1:3": 30.0})

    def test_recorded_row_length_edit(self):
        r = {
            "key": "1:2:3",
            "offset": None,
            "frames_jp": 200,
            "const": 90,
            "t_start": 0,
            "t_end": 6.0,
            "t_start0": 0,
            "t_end0": 5.0,
        }
        t = A.rows_to_table([r])
        self.assertAlmostEqual(t["1:2:3"], 6.0 * A.FPS - 90 - 200, delta=0.1)
        r["t_end"] = 5.0  # 안 바꾼 줄은 표에 안 넣는다
        self.assertEqual(A.rows_to_table([r]), {})

    def test_adjust_waits(self):
        self.assertEqual(A.adjust_waits("가 {w14}나", 10), ("가 {w1e}나", 0.0))
        self.assertEqual(A.adjust_waits("가 {w14}나", -20), ("가 나", 0.0))
        new, rest = A.adjust_waits("가 나 다 라", 30)
        self.assertIn("{w1e}", new)
        self.assertEqual(rest, 0.0)

    def test_merge_edits(self):
        base = {
            "rows": [
                {"clip": "a", "idx": 1, "t_start": 0, "t_end": 5},
                {"clip": "a", "idx": 2, "t_start": 5, "t_end": 9},
            ]
        }
        rows = A.merge_edits(
            base,
            [
                {"clip": "a", "idx": 2, "ts": 5.5, "te": 11.0},
                {"clip": "zz", "idx": 1, "ts": 1, "te": 2},
            ],
        )
        self.assertEqual((rows[1]["t_start"], rows[1]["t_end"]), (5.5, 11.0))
        self.assertEqual(rows[0]["t_end"], 5)

    def test_out_of_range_rejected(self):
        with self.assertRaises(SystemExit):
            A.rows_to_table([{"key": "1:2:3", "offset": 999, "target": None, "frames_jp": 10}])

    def test_sort_key_numeric(self):
        self.assertLess(A.sort_key("386:9:2"), A.sort_key("386:10:1"))


if __name__ == "__main__":
    unittest.main()
