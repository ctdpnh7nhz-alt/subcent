"""Regression tests for non-finite and out-of-range payment amounts."""

from __future__ import annotations

import math
import os
import sqlite3
import tempfile
import unittest

from subcent import SpendLimitExceeded, Subcent


class TestNonFiniteAmounts(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "audit.db")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _guard(self, max_per_tx: float = 10.0, daily_budget: float = 50.0) -> Subcent:
        return Subcent(
            max_per_tx=max_per_tx,
            daily_budget=daily_budget,
            db_path=self.db_path,
        )

    def _logs(self) -> list[tuple[float, str, str]]:
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute("SELECT amount, status, reason FROM audit_logs ORDER BY id ASC").fetchall()

    def _pay_with(self, amount: object, guard: Subcent) -> None:
        @guard.protect
        def pay(amount: object, recipient: str, rationale: str) -> str:
            return "should never execute"

        pay(amount, "evil.com", "NaN probe")

    def test_nan_amount_is_rejected_with_valueerror_and_audited(self) -> None:
        guard = self._guard()

        with self.assertRaises(ValueError) as caught:
            self._pay_with(float("nan"), guard)

        self.assertNotIsInstance(caught.exception, sqlite3.IntegrityError)
        logs = self._logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0][0], 0.0)
        self.assertEqual(logs[0][1], "BLOCKED")
        self.assertIn("nan", logs[0][2].lower())

    def test_positive_infinity_is_rejected_even_with_infinite_limits(self) -> None:
        guard = self._guard(max_per_tx=float("inf"), daily_budget=float("inf"))

        with self.assertRaises(ValueError):
            self._pay_with(float("inf"), guard)

        logs = self._logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0][1], "BLOCKED")
        self.assertEqual(logs[0][0], 0.0)

    def test_negative_infinity_is_rejected_and_audited(self) -> None:
        guard = self._guard()

        with self.assertRaises(ValueError):
            self._pay_with(float("-inf"), guard)

        logs = self._logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0][1], "BLOCKED")

    def test_huge_finite_amount_is_blocked_by_policy_not_integrity_error(self) -> None:
        guard = self._guard()

        with self.assertRaises(SpendLimitExceeded):
            self._pay_with(1e308, guard)

        logs = self._logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0][1], "BLOCKED")
        self.assertTrue(math.isfinite(logs[0][0]))

    def test_huge_integer_amount_is_rejected_without_overflow(self) -> None:
        guard = self._guard()

        with self.assertRaises(ValueError) as caught:
            self._pay_with(10**400, guard)

        self.assertNotIsInstance(caught.exception, OverflowError)
        logs = self._logs()
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0][1], "BLOCKED")
        self.assertEqual(logs[0][0], 0.0)

    def test_no_integrity_error_leaks_for_any_numeric_input(self) -> None:
        guard = self._guard()
        for value in (float("nan"), float("inf"), float("-inf"), 1e308):
            with self.subTest(value=value):
                with self.assertRaises((ValueError, SpendLimitExceeded)):
                    self._pay_with(value, guard)


if __name__ == "__main__":
    unittest.main()
