"""Signing the update feeds: the key stays outside the repo, a signature the app accepts."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import sign_update                                   # noqa: E402
from compago.integrations import updater              # noqa: E402


class SignTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.key = Path(self.tmp.name) / "keys" / "update-key.pem"

    def tearDown(self):
        self.tmp.cleanup()

    def test_keygen_sign_and_the_app_accepts_it(self):
        public = sign_update.keygen(self.key)
        if os.name != "nt":
            self.assertEqual(self.key.stat().st_mode & 0o777, 0o600)
        feed = Path(self.tmp.name) / "latest.json"
        feed.write_bytes(b'{"version": "9.9.9"}')
        with mock.patch("compago.UPDATE_KEYS", (public,)), mock.patch.object(updater, "UPDATE_KEYS", (public,)):
            sig = sign_update.sign(feed, self.key)
            self.assertEqual(sig.name, "latest.json.sig")
            self.assertTrue(sign_update.verify(feed))
            feed.write_bytes(b'{"version": "9.9.8"}')
            self.assertFalse(sign_update.verify(feed))

    def test_never_overwrites_a_key(self):
        sign_update.keygen(self.key)
        with self.assertRaises(SystemExit):
            sign_update.keygen(self.key)

    def test_never_inside_the_repository(self):
        with self.assertRaises(SystemExit):
            sign_update.keygen(ROOT / "update-key.pem")
        self.assertFalse((ROOT / "update-key.pem").exists())

    def test_refuses_a_key_the_app_does_not_know(self):
        sign_update.keygen(self.key)
        feed = Path(self.tmp.name) / "latest.json"
        feed.write_bytes(b"{}")
        with mock.patch("compago.UPDATE_KEYS", ("AAAA",)):
            with self.assertRaises(SystemExit):
                sign_update.sign(feed, self.key)

    def test_build_without_public_key_is_refused(self):
        with mock.patch("compago.UPDATE_KEYS", ()):
            with self.assertRaises(SystemExit):
                sign_update.require_keys()


class GitignoreTest(unittest.TestCase):
    def test_key_files_are_ignored(self):
        text = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("*.pem", text)


if __name__ == "__main__":
    unittest.main()
