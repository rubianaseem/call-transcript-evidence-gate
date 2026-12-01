import hashlib
import unittest
from pathlib import Path

from evals.lock import heldout_hash_ok

ROOT = Path(__file__).resolve().parent.parent


class LockTests(unittest.TestCase):
    def test_heldout_unchanged(self):
        ok, h = heldout_hash_ok()
        self.assertTrue(ok, h)

    def test_vendored_unchanged(self):
        for line in (ROOT / "VENDORED.sha256").read_text().splitlines():
            want, path = line.split()
            self.assertEqual(hashlib.sha256((ROOT / path).read_bytes()).hexdigest(), want, path)


if __name__ == "__main__":
    unittest.main()
