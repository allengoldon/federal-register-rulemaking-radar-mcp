"""Unit tests for micro-USD Pay-Per-Event (PPE) BillingLedger."""

from __future__ import annotations

import math
import unittest

from src.billing import (
    BillingLedger,
    EVENT_ACTOR_START,
    EVENT_DOCUMENT_DETAIL_LOOKUP,
    EVENT_FEDERAL_REGISTER_QUERY,
    EVENT_RULEMAKING_SIGNAL_EMITTED,
    normalize_budget_micro_usd,
)


class TestBillingLedger(unittest.TestCase):
    def test_exact_micro_usd_rates_and_totals(self) -> None:
        ledger = BillingLedger()
        self.assertTrue(ledger.is_unlimited)
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))
        self.assertTrue(ledger.charge(EVENT_FEDERAL_REGISTER_QUERY, 2))
        self.assertTrue(ledger.charge(EVENT_DOCUMENT_DETAIL_LOOKUP, 3))
        self.assertTrue(ledger.charge(EVENT_RULEMAKING_SIGNAL_EMITTED, 4))

        # 0.005 + 2*0.01 + 3*0.005 + 4*0.003 = 0.005 + 0.02 + 0.015 + 0.012 = 0.052
        self.assertEqual(ledger.total_micro_usd, 52_000)
        self.assertEqual(ledger.total_usd, 0.052)
        summary = ledger.to_dict()
        self.assertEqual(summary["total_usd"], 0.052)
        self.assertTrue(summary["budget_unlimited"])
        self.assertFalse(summary["budget_stopped"])

    def test_infinite_and_nan_budget_protection(self) -> None:
        self.assertIsNone(normalize_budget_micro_usd(float("inf")))
        self.assertIsNone(normalize_budget_micro_usd(float("-inf")))
        self.assertIsNone(normalize_budget_micro_usd(float("nan")))
        self.assertIsNone(normalize_budget_micro_usd(None))
        with self.assertRaises(ValueError):
            normalize_budget_micro_usd(-0.01)

        ledger = BillingLedger(max_budget_usd=math.inf)
        self.assertTrue(ledger.is_unlimited)
        self.assertTrue(ledger.charge(EVENT_FEDERAL_REGISTER_QUERY, 10))

    def test_finite_budget_soft_stop(self) -> None:
        # Budget: $0.020 = 20_000 micro-USD
        ledger = BillingLedger(max_budget_usd=0.020)
        self.assertFalse(ledger.is_unlimited)
        self.assertTrue(ledger.charge(EVENT_ACTOR_START, 1))             # 5_000
        self.assertTrue(ledger.charge(EVENT_FEDERAL_REGISTER_QUERY, 1))  # 15_000
        self.assertEqual(ledger.remaining_micro_usd(), 5_000)
        self.assertEqual(ledger.max_affordable_units(EVENT_RULEMAKING_SIGNAL_EMITTED), 1)
        self.assertFalse(ledger.charge(EVENT_FEDERAL_REGISTER_QUERY, 1)) # needs 10_000
        self.assertTrue(ledger.budget_stopped)
        self.assertTrue(ledger.charge(EVENT_RULEMAKING_SIGNAL_EMITTED, 1))  # 18_000
        self.assertEqual(ledger.total_micro_usd, 18_000)


if __name__ == "__main__":
    unittest.main()
