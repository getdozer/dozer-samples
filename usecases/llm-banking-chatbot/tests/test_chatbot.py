"""Tests for the LangChain chain and the chatbot CLI (offline mode).

The LangChain tests need langchain-core installed; they are skipped on a
bare system Python. Run the full suite with the venv from the README
(``python -m venv .venv && .venv/bin/pip install -r requirements.txt``)
or with ``./run_tests.sh``.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    import langchain_core  # noqa: F401

    LANGCHAIN_AVAILABLE = True
except ImportError:
    LANGCHAIN_AVAILABLE = False

from app.banking_chatbot import answer_question
from app.dozer_client import OfflineFixture

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


@unittest.skipUnless(LANGCHAIN_AVAILABLE, "langchain-core is not installed")
class TestLangChainChain(unittest.TestCase):
    def setUp(self):
        self.source = OfflineFixture(data_dir=DATA_DIR)

    def test_offline_answer_recommends_travel_card_for_amara(self):
        answer, _ = answer_question(
            self.source, "C001", "What is the best travel card for me?"
        )
        self.assertIn("Amara Chen", answer)
        self.assertIn("Aero Miles Platinum", answer)
        self.assertIn("travel", answer.lower())

    def test_offline_answer_recommends_student_card_for_kira(self):
        answer, _ = answer_question(
            self.source, "C011", "What card should I get as a student?"
        )
        self.assertIn("Kira Novak", answer)
        self.assertIn("Student Start", answer)

    def test_offline_answer_only_recommends_eligible_cards(self):
        # C011 (score 612) is only eligible for P004; no other card name
        # may appear in the recommendation.
        answer, _ = answer_question(self.source, "C011", "What card should I get?")
        self.assertIn("Student Start", answer)
        for forbidden in (
            "Aero Miles Platinum",
            "Cashback Everyday",
            "Dine Rewards",
            "Business Edge",
            "Family Plus",
            "Fuel Saver",
            "Lounge Elite",
        ):
            self.assertNotIn(forbidden, answer)

    def test_unknown_customer_raises(self):
        with self.assertRaises(ValueError):
            answer_question(self.source, "C999", "What card should I get?")

    def test_empty_question_raises(self):
        with self.assertRaises(ValueError):
            answer_question(self.source, "C001", "   ")

    def test_chain_is_a_langchain_runnable(self):
        from app.langchain_chain import create_chain

        chain = create_chain(use_openai=False)
        self.assertTrue(callable(getattr(chain, "invoke", None)))
        result = chain.invoke(
            {
                "context": (
                    "Customer: Test User (id C000, age 30, Testville)\n"
                    "Segment: family; credit score: 700; member since 2020-01-01.\n"
                    "Lifetime spend: $100.00 across 1 transactions (average $100.00).\n"
                    "Top spending category: groceries.\n"
                    "Eligible cards (ranked best first):\n"
                    "- Family Plus (family): 3% cashback on groceries, annual fee $49, "
                    "APR 19.9%, perks: 3% groceries cashback; Free additional cards "
                    "(match score 0.50)"
                ),
                "question": "What card should I get?",
            }
        )
        self.assertIn("Test User", result)
        self.assertIn("Family Plus", result)


@unittest.skipUnless(LANGCHAIN_AVAILABLE, "langchain-core is not installed")
class TestTfidfRetriever(unittest.TestCase):
    def test_retriever_returns_langchain_documents(self):
        from app.langchain_chain import TfidfRetriever
        from app.vector_store import build_product_store

        fixture = OfflineFixture(data_dir=DATA_DIR)
        store = build_product_store(fixture.eligible_cards("C001"))
        retriever = TfidfRetriever(store=store, top_k=2)
        docs = retriever.invoke("best travel card with lounge access")
        self.assertEqual(len(docs), 2)
        self.assertEqual(docs[0].metadata["doc_id"], "P001")
        self.assertIn("travel", docs[0].page_content)


if __name__ == "__main__":
    unittest.main()
