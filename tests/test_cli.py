"""Unit tests for the Subcent audit CLI operator surface."""

from __future__ import annotations

import contextlib
import io
import os
import sqlite3
import tempfile
import unittest

from subcent.cli import main

SCHEMA = """
CREATE TABLE audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    status TEXT NOT NULL,
    amount REAL NOT NULL,
    recipient TEXT NOT NULL,
    rationale TEXT NOT NULL,
    reason TEXT NOT NULL
)
"""


def _make_db(path: str, rows: list[tuple[str, str, float, str, str, str]]) -> None:
    with sqlite3.connect(path) as conn:
        conn.execute(SCHEMA)
        conn.executemany(
            "INSERT INTO audit_logs "
            "(timestamp, status, amount, recipient, rationale, reason) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )


class TestCliValidation(unittest.TestCase):
    def test_negative_limit_is_rejected_with_exit_code_two(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "audit.db")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as caught:
                    main(["audit", "--db", db_path, "-n", "-1"])

        self.assertEqual(caught.exception.code, 2)
        self.assertIn("positive", stderr.getvalue().lower())

    def test_zero_limit_is_rejected_with_exit_code_two(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "audit.db")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as caught:
                    main(["audit", "--db", db_path, "-n", "0"])

        self.assertEqual(caught.exception.code, 2)

    def test_audit_renders_status_rows_from_temp_db(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "audit.db")
            _make_db(
                db_path,
                [
                    ("2026-11-30T10:00:00", "APPROVED", 1.5, "stripe.com", "research", "OK"),
                    ("2026-11-30T10:01:00", "BLOCKED", 12.0, "wallet.xyz", "", "limit exceeded"),
                    ("2026-11-30T10:02:00", "PENDING", 2.0, "api.test", "hold", "waiting"),
                    ("2026-11-30T10:03:00", "FAILED", 3.0, "api.test", "retry", "timeout"),
                ],
            )
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(["audit", "--db", db_path, "-n", "10"])

        self.assertEqual(code, 0)
        for status in ("APPROVED", "BLOCKED", "PENDING", "FAILED"):
            self.assertIn(status, stdout.getvalue())
        self.assertIn("$1.50", stdout.getvalue())
        self.assertIn("limit exceeded", stdout.getvalue())

    def test_missing_db_is_a_clean_message_not_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "absent.db")
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                code = main(["audit", "--db", db_path])

        self.assertEqual(code, 0)
        self.assertIn("No audit database found", stdout.getvalue())
        self.assertNotIn("Traceback", stdout.getvalue())

    def test_corrupt_db_returns_error_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            db_path = os.path.join(directory, "corrupt.db")
            with open(db_path, "w", encoding="utf-8") as handle:
                handle.write("this is not a SQLite database")
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = main(["audit", "--db", db_path])

        self.assertEqual(code, 1)
        self.assertIn("Error reading audit database", stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_no_subcommand_prints_help_and_returns_zero(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main([])

        self.assertEqual(code, 0)
        self.assertIn("usage:", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
