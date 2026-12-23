"""The phone login page must accept exactly as many characters as the server issues.

It once capped input at 6 while DashboardServer.new_key() made 8-character keys,
so a key typed by hand was cut short and always rejected (only the QR link worked).
"""
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dashboard.server import DashboardServer  # noqa: E402

LOGIN = (ROOT / "dashboard" / "static" / "login.html").read_text(encoding="utf-8")


class LoginKeyLength(unittest.TestCase):
    def _issued(self) -> str:
        fake = types.SimpleNamespace(_pending_keys={})
        return DashboardServer.new_key(fake)

    def test_input_maxlength_matches_issued_key(self):
        n = int(re.search(r'id="key"[^>]*maxlength="(\d+)"', LOGIN, re.S).group(1))
        self.assertEqual(n, len(self._issued()))

    def test_script_constant_matches_issued_key(self):
        n = int(re.search(r"const KEY_LEN = (\d+);", LOGIN).group(1))
        self.assertEqual(n, len(self._issued()))

    def test_issued_key_survives_the_pages_character_filter(self):
        for _ in range(200):
            key = self._issued()
            self.assertEqual(re.sub(r"[^A-Z2-9]", "", key), key)


if __name__ == "__main__":
    unittest.main()
