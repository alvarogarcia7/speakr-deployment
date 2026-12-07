"""Tests for set_authelia_user.py: run with  python3 scripts/test_set_authelia_user.py"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import set_authelia_user as sau

HASH_A = "$argon2id$v=19$m=65536,t=3,p=4$AAAA$hashA"
HASH_B = "$argon2id$v=19$m=65536,t=3,p=4$BBBB$hashB"


class UpsertTest(unittest.TestCase):
    def test_first_user_creates_the_file_layout(self):
        out = sau.upsert("", "admin", "admin", HASH_A, admin=True)
        self.assertEqual(out, f'users:\n  admin:\n    displayname: "admin"\n    password: "{HASH_A}"\n'
                              "    groups:\n      - admin\n")

    def test_adding_a_user_keeps_the_admin(self):
        first = sau.upsert("", "admin", "admin", HASH_A, admin=True)
        out = sau.upsert(first, "alvaro", "alvaro", HASH_B, admin=False)
        self.assertIn("  admin:\n", out)
        self.assertIn("      - admin\n", out)
        self.assertIn("  alvaro:\n", out)
        self.assertNotIn("alvaro:\n    displayname: \"alvaro\"\n    password: \"" + HASH_B + "\"\n    groups", out)

    def test_replacing_a_user_changes_only_that_block(self):
        text = sau.upsert(sau.upsert("", "admin", "admin", HASH_A, admin=True), "alvaro", "alvaro", HASH_A, False)
        out = sau.upsert(text, "alvaro", "alvaro", HASH_B, admin=False)
        self.assertEqual(out.count("  alvaro:"), 1)
        self.assertIn(HASH_B, out)
        self.assertEqual(out.count(HASH_A), 1)  # only the admin still has the first hash
        self.assertIn(f'  admin:\n    displayname: "admin"\n    password: "{HASH_A}"\n    groups:\n      - admin\n', out)

    def test_replacing_admin_keeps_other_users(self):
        text = sau.upsert(sau.upsert("", "admin", "admin", HASH_A, admin=True), "alvaro", "alvaro", HASH_B, False)
        out = sau.upsert(text, "admin", "admin", HASH_B, admin=True)
        self.assertIn(f'  alvaro:\n    displayname: "alvaro"\n    password: "{HASH_B}"\n', out)
        self.assertEqual(out.count("  admin:"), 1)
        self.assertNotIn(HASH_A, out)

    def test_quotes_and_newlines_are_refused(self):
        with self.assertRaises(ValueError):
            sau.upsert("", "x", 'bad"name', HASH_A, False)
        with self.assertRaises(ValueError):
            sau.upsert("", "x", "x", "a\nb", False)

    def test_file_must_start_with_users(self):
        with self.assertRaises(ValueError):
            sau.upsert("something else\n", "x", "x", HASH_A, False)


class SafetyTest(unittest.TestCase):
    def test_cannot_replace_the_admin_with_a_normal_user(self):
        first = sau.upsert("", "admin", "admin", HASH_A, admin=True)
        with self.assertRaises(ValueError):
            sau.upsert(first, "admin", "admin", HASH_B, admin=False)

    def test_name_match_is_exact_not_a_prefix(self):
        text = sau.upsert(sau.upsert("", "ann", "ann", HASH_A, False), "ann.b", "ann.b", HASH_B, False)
        out = sau.upsert(text, "ann", "ann", HASH_B, False)
        self.assertIn("  ann.b:\n", out)
        self.assertEqual(out.count("  ann:"), 1)
        self.assertNotIn(HASH_A, out)  # ann's old hash is gone
        self.assertEqual(out.count(HASH_B), 2)  # ann and ann.b both have HASH_B now

    def test_file_with_a_leading_comment_is_reported_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "users_database.yml"
            path.write_text("# managed by make\nusers:\n", encoding="utf-8")
            self.assertEqual(sau.main(["x", str(path), "alvaro", "alvaro", HASH_B]), 1)


class MainTest(unittest.TestCase):
    def test_writes_file_with_private_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "users_database.yml"
            self.assertEqual(sau.main(["x", str(path), "admin", "admin", HASH_A, "--admin"]), 0)
            self.assertEqual(sau.main(["x", str(path), "alvaro", "alvaro", HASH_B]), 0)
            text = path.read_text(encoding="utf-8")
            self.assertIn("  admin:", text)
            self.assertIn("  alvaro:", text)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertFalse(path.with_suffix(".yml.tmp").exists())

    def test_bad_username_is_refused_and_file_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "users_database.yml"
            sau.main(["x", str(path), "admin", "admin", HASH_A, "--admin"])
            before = path.read_text(encoding="utf-8")
            self.assertEqual(sau.main(["x", str(path), "bad name", "x", HASH_B]), 1)
            self.assertEqual(path.read_text(encoding="utf-8"), before)


if __name__ == "__main__":
    unittest.main()
