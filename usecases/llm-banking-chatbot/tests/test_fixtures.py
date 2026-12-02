"""Tests for the offline fixture: CSV integrity and view logic.

The expected numbers below are hand-computed from the CSV files in data/,
so they catch regressions in both the data and the aggregation code.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.dozer_client import OfflineFixture

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


class TestCsvIntegrity(unittest.TestCase):
    def setUp(self):
        self.fixture = OfflineFixture(data_dir=DATA_DIR)

    def test_row_counts(self):
        self.assertEqual(len(self.fixture.store.customers), 12)
        self.assertEqual(len(self.fixture.store.transactions), 51)
        self.assertEqual(len(self.fixture.store.card_products), 8)

    def test_customer_ids_unique(self):
        ids = [c["customer_id"] for c in self.fixture.store.customers]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_transaction_has_a_customer(self):
        known = {c["customer_id"] for c in self.fixture.store.customers}
        for txn in self.fixture.store.transactions:
            self.assertIn(txn["customer_id"], known)

    def test_credit_scores_in_range(self):
        for customer in self.fixture.store.customers:
            self.assertGreaterEqual(customer["credit_score"], 300)
            self.assertLessEqual(customer["credit_score"], 850)

    def test_product_ids_unique(self):
        ids = [p["product_id"] for p in self.fixture.store.card_products]
        self.assertEqual(len(ids), len(set(ids)))


class TestCustomerProfiles(unittest.TestCase):
    def setUp(self):
        self.fixture = OfflineFixture(data_dir=DATA_DIR)

    def test_amara_profile(self):
        # Hand-computed: 420 + 85.50 + 310 + 120.25 + 265 = 1200.75.
        profile = self.fixture.profile_for("C001")
        self.assertEqual(profile["name"], "Amara Chen")
        self.assertEqual(profile["txn_count"], 5)
        self.assertAlmostEqual(profile["total_spend"], 1200.75)
        self.assertAlmostEqual(profile["avg_txn_amount"], 240.15)

    def test_kira_profile(self):
        # Hand-computed: 40 + 18 + 30 = 88.00 over 3 transactions.
        profile = self.fixture.profile_for("C011")
        self.assertEqual(profile["txn_count"], 3)
        self.assertAlmostEqual(profile["total_spend"], 88.00)
        self.assertAlmostEqual(profile["avg_txn_amount"], 29.33)

    def test_ben_profile(self):
        # Hand-computed: 540 + 120 + 480 + 90 = 1230.00 over 4 transactions.
        profile = self.fixture.profile_for("C002")
        self.assertEqual(profile["txn_count"], 4)
        self.assertAlmostEqual(profile["total_spend"], 1230.00)

    def test_unknown_customer_returns_none(self):
        self.assertIsNone(self.fixture.profile_for("C999"))


class TestCategorySpending(unittest.TestCase):
    def setUp(self):
        self.fixture = OfflineFixture(data_dir=DATA_DIR)

    def test_amara_top_category_is_travel(self):
        # Hand-computed: travel 420 + 310 + 265 = 995.00.
        self.assertEqual(self.fixture.top_category("C001"), "travel")
        rows = {r["merchant_category"]: r for r in self.fixture.category_spending("C001")}
        self.assertAlmostEqual(rows["travel"]["category_spend"], 995.00)
        self.assertEqual(rows["travel"]["txn_count"], 3)

    def test_carla_groceries(self):
        # Hand-computed: groceries 210.40 + 185.00 = 395.40.
        rows = {r["merchant_category"]: r for r in self.fixture.category_spending("C003")}
        self.assertAlmostEqual(rows["groceries"]["category_spend"], 395.40)
        self.assertEqual(rows["groceries"]["txn_count"], 2)


class TestEligibleCards(unittest.TestCase):
    def setUp(self):
        self.fixture = OfflineFixture(data_dir=DATA_DIR)

    def _product_ids(self, customer_id):
        return sorted(c["product_id"] for c in self.fixture.eligible_cards(customer_id))

    def test_dev_three_eligible_cards(self):
        # Score 655: P002 (650), P004 (600), P007 (640). P003 needs 660.
        self.assertEqual(self._product_ids("C004"), ["P002", "P004", "P007"])

    def test_kira_only_student_card(self):
        # Score 612: only P004 (min 600).
        self.assertEqual(self._product_ids("C011"), ["P004"])

    def test_liam_eligible_for_everything(self):
        # Score 834: all 8 products (highest minimum is 780).
        self.assertEqual(len(self._product_ids("C012")), 8)

    def test_amara_not_eligible_for_lounge_elite(self):
        # Score 742: P008 needs 780.
        self.assertNotIn("P008", self._product_ids("C001"))
        self.assertIn("P001", self._product_ids("C001"))


if __name__ == "__main__":
    unittest.main()
