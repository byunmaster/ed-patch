import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import memo as M


class Memo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old = M.CACHE_DIR
        M.CACHE_DIR = self.tmp

    def tearDown(self):
        M.CACHE_DIR = self.old

    def test_roundtrip_and_hit(self):
        m = M.Memo("t")
        k = M.key_of("가", 1, None)
        self.assertIsNone(m.get(k))
        m.put(k, ("블록", None))
        m.save()
        m2 = M.Memo("t")
        self.assertEqual(m2.get(k), ("블록", None))

    def test_key_separates_inputs(self):
        self.assertNotEqual(M.key_of("ab", "c"), M.key_of("a", "bc"))
        self.assertNotEqual(M.key_of("x", True), M.key_of("x", False))

    def test_fingerprint_changes_with_env(self):
        a = M.fingerprint()
        M._FP = None
        os.environ["ED_MEMO_TEST_SWITCH"] = "1"
        try:
            b = M.fingerprint()
        finally:
            del os.environ["ED_MEMO_TEST_SWITCH"]
            M._FP = None
        self.assertNotEqual(a, b)

    def test_off_switch(self):
        os.environ["ED_NO_MEMO"] = "1"
        try:
            m = M.Memo("t2")
            m.put("k", 1)
            self.assertIsNone(m.get("k"))
        finally:
            del os.environ["ED_NO_MEMO"]


if __name__ == "__main__":
    unittest.main()
