"""Detect altered source content and provenance in a release ZIP."""
from pathlib import Path
import tempfile
import unittest

from scripts.release_source import check_archive, write_archive


class SourceArchiveTests(unittest.TestCase):
    def test_checked_archive_accepts_exact_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.zip"
            files = {"README.md": (0o100644, b"one\n"), "run.sh": (0o100755, b"#!/bin/sh\n")}
            write_archive(path, "a" * 40, files)
            self.assertRegex(check_archive(path, "a" * 40, files), r"^[a-f0-9]{64}$")

    def test_changed_archive_fails_content_and_commit_verification(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.zip"
            original = {"README.md": (0o100644, b"original")}
            write_archive(path, "a" * 40, {"README.md": (0o100644, b"modified")})
            with self.assertRaisesRegex(ValueError, "content differs"):
                check_archive(path, "a" * 40, original)
            with self.assertRaisesRegex(ValueError, "provenance"):
                check_archive(path, "b" * 40, original)


if __name__ == "__main__":
    unittest.main()
