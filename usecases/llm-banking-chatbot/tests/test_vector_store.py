"""Tests for the local TF-IDF vector store and product ranking."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.dozer_client import OfflineFixture
from app.vector_store import TfidfVectorStore, rank_products, tokenize

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


class TestTokenize(unittest.TestCase):
    def test_lowercases_and_drops_stop_words(self):
        self.assertEqual(tokenize("Best Travel Card With Lounge Access"), ["travel", "lounge", "access"])

    def test_empty_query_gives_no_tokens(self):
        self.assertEqual(tokenize("what is the best card for me"), [])


class TestTfidfVectorStore(unittest.TestCase):
    def setUp(self):
        self.store = TfidfVectorStore(
            [
                {"doc_id": "a", "text": "travel miles lounge access"},
                {"doc_id": "b", "text": "fuel cashback groceries"},
                {"doc_id": "c", "text": "student no annual fee credit history"},
            ]
        )

    def test_travel_query_ranks_travel_doc_first(self):
        top = self.store.search("best travel card with lounge access", top_k=1)
        self.assertEqual(top[0][1]["doc_id"], "a")
        self.assertGreater(top[0][0], 0)

    def test_scores_are_between_zero_and_one(self):
        for score, _ in self.store.search("travel", top_k=3):
            self.assertGreaterEqual(score, 0.0)
            self.assertLessEqual(score, 1.0)

    def test_empty_query_returns_zero_scores(self):
        for score, _ in self.store.search("what is the best", top_k=3):
            self.assertEqual(score, 0.0)

    def test_top_k_is_respected(self):
        self.assertEqual(len(self.store.search("travel", top_k=2)), 2)


class TestRankProducts(unittest.TestCase):
    def setUp(self):
        self.fixture = OfflineFixture(data_dir=DATA_DIR)

    def test_travel_question_ranks_travel_cards_first(self):
        eligible = self.fixture.eligible_cards("C001")
        ranked = rank_products("best travel card with lounge access", eligible, top_category="travel", top_k=3)
        top_ids = [card["product_id"] for _, card in ranked]
        self.assertIn(top_ids[0], {"P001", "P008"})
        self.assertIn("P001", top_ids)
        self.assertNotIn("P008", top_ids)  # C001 (742) is not eligible for P008 (780)

    def test_fuel_question_ranks_fuel_saver_first(self):
        eligible = self.fixture.eligible_cards("C003")
        ranked = rank_products("best card for fuel cashback", eligible, top_category="groceries", top_k=3)
        self.assertEqual(ranked[0][1]["product_id"], "P007")

    def test_student_question_ranks_student_start_first(self):
        eligible = self.fixture.eligible_cards("C011")
        ranked = rank_products("student card with no annual fee", eligible, top_category="groceries", top_k=3)
        self.assertEqual(ranked[0][1]["product_id"], "P004")

    def test_business_question_ranks_business_edge_first(self):
        eligible = self.fixture.eligible_cards("C006")
        ranked = rank_products("business card for company spending", eligible, top_category="online_shopping", top_k=3)
        self.assertEqual(ranked[0][1]["product_id"], "P005")

    def test_no_eligible_cards_returns_empty(self):
        self.assertEqual(rank_products("travel card", [], top_category="travel"), [])


if __name__ == "__main__":
    unittest.main()
