"""빌드 입력 지문 — 입력이 같으면 같고, 롬을 바꿀 수 있는 입력(환경변수 · 빌드 인자)이 바뀌면 달라야 한다(낡은 이미지 재사용 방지)."""

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import buildkey


class BuildKey(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(buildkey.key(True), buildkey.key(True))

    def test_args_change_key(self):
        self.assertNotEqual(buildkey.key(True), buildkey.key(False))
        self.assertNotEqual(buildkey.key(True), buildkey.key(True, dialogue_on=False))

    def test_env_changes_key(self):
        base = buildkey.key(True)
        os.environ["ED_DEBUG"] = "1"
        try:
            self.assertNotEqual(base, buildkey.key(True))
        finally:
            del os.environ["ED_DEBUG"]


if __name__ == "__main__":
    unittest.main()
