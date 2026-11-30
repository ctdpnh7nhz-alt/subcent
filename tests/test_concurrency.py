"""Concurrency regression tests for the atomic daily-budget reservation.

The budget check used to be a non-atomic read-sum-then-insert, so two guards (or two
threads) sharing one audit DB could both see "budget available" and overspend. These
tests race threads against a tight ``daily_budget`` and assert committed spend never
exceeds it.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, List, Tuple

from subcent import Subcent


class TestConcurrentBudget(unittest.TestCase):
    """Threads racing a shared audit DB must never exceed daily_budget."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "concurrent_audit.db")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _committed_rows(self) -> List[Tuple[str, float]]:
        with sqlite3.connect(self.db_path) as conn:
            return conn.execute(
                "SELECT status, amount FROM audit_logs WHERE status IN ('PENDING', 'APPROVED')"
            ).fetchall()

    def test_parallel_guards_never_exceed_daily_budget(self) -> None:
        """10 threads x 10 payments of $1.00 against a $20 budget approve at most 20."""
        guard = Subcent(max_per_tx=5.0, daily_budget=20.0, db_path=self.db_path)

        @guard.protect
        def pay(amount: float, recipient: str, rationale: str) -> str:
            return f"paid:{amount}"

        results: List[str] = []
        lock = threading.Lock()

        def worker() -> None:
            for _ in range(10):
                try:
                    outcome = pay(1.00, "stripe.com", "Concurrent budget probe")
                except Exception:
                    continue
                with lock:
                    results.append(outcome)

        with ThreadPoolExecutor(max_workers=10) as pool:
            for future in [pool.submit(worker) for _ in range(10)]:
                future.result()

        committed = self._committed_rows()
        approved_total = sum(amount for _, amount in committed)
        self.assertLessEqual(approved_total, 20.0)
        # The reservation must actually hold: exactly the budget gets through, never more.
        self.assertEqual(len(committed), 20)
        self.assertEqual(len(results), 20)

    def test_two_guard_instances_sharing_one_db_respect_budget(self) -> None:
        """Separate Subcent objects (as two agent processes would be) share one budget."""
        budget = 15.0
        guards = [Subcent(max_per_tx=5.0, daily_budget=budget, db_path=self.db_path) for _ in range(3)]

        def make_pay(guard: Subcent) -> Callable[[float, str, str], str]:
            @guard.protect
            def pay(amount: float, recipient: str, rationale: str) -> str:
                return "ok"

            return pay

        payers = [make_pay(guard) for guard in guards]
        approved = 0
        lock = threading.Lock()

        def worker(pay: Callable[[float, str, str], str]) -> None:
            nonlocal approved
            for _ in range(8):
                try:
                    pay(1.0, "stripe.com", "Cross-process budget probe")
                except Exception:
                    continue
                with lock:
                    approved += 1

        with ThreadPoolExecutor(max_workers=6) as pool:
            futures = [pool.submit(worker, payer) for payer in payers for _ in range(2)]
            for future in futures:
                future.result()

        committed_total = sum(amount for _, amount in self._committed_rows())
        self.assertLessEqual(committed_total, budget)
        self.assertEqual(approved, int(budget))


if __name__ == "__main__":
    unittest.main()
