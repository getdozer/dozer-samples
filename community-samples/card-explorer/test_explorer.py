import json
import os
import unittest
from io import BytesIO
from unittest.mock import patch

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from qdrant_client import QdrantClient

import explorer as app

ROW = {
    "customer_id": "C001",
    "display_name": "Avery",
    "preference": "travel",
    "transaction_count": 4,
    "travel_cents": 70000,
    "grocery_cents": 4100,
    "dining_cents": 8900,
    "total_cents": 83000,
}


class ExplorerTest(unittest.TestCase):
    def setUp(self):
        self.db = QdrantClient(":memory:")
        self.addCleanup(self.db.close)
        app.catalog(self.db)

    def test_filter_is_scoped_to_one_id_and_detects_duplicates(self):
        with patch("explorer.build_opener") as opener:
            call = opener.return_value.open
            call.return_value = BytesIO(json.dumps([ROW]).encode())
            self.assertEqual(app.profile("C001"), ROW)
            request = call.call_args.args[0]
            self.assertEqual(
                json.loads(request.data),
                {"$filter": {"customer_id": "C001"}, "$limit": 2},
            )
            for bad in [
                [],
                [ROW, ROW],
                [dict(ROW, customer_id="C002")],
                [dict(ROW, total_cents=1)],
            ]:
                call.return_value = BytesIO(json.dumps(bad).encode())
                with self.assertRaises(ValueError):
                    app.profile("C001")

    def test_invalid_id_never_sends_request(self):
        with patch("explorer.build_opener") as opener:
            with self.assertRaises(ValueError):
                app.profile("*")
            opener.assert_not_called()

    def test_change_scope_changes_top_card(self):
        full = app.compare(self.db, ROW)
        self.assertEqual(full["results"], [("Waypoint", 2930), ("Canvas", 1660)])
        dining = app.compare(self.db, ROW, "dining")
        self.assertEqual(dining["results"], [("Bistro", 356), ("Canvas", 178)])

    def test_round_once_to_whole_cents(self):
        small = dict(ROW, travel_cents=25)
        self.assertEqual(
            app.compare(self.db, small, "travel")["results"][1], ("Canvas", 1)
        )
        self.assertEqual(app.dollars(1), "USD 0.01")
        with self.assertRaises(ValueError):
            app.compare(self.db, dict(ROW, travel_cents=0), "travel")

    def test_model_receives_categories_and_ranking_without_raw_account(self):
        result = app.compare(self.db, ROW)

        def answer(prompt, **options):
            text = prompt.to_string()
            for expected in ["travel", "Waypoint", "Canvas", "Why this card?"]:
                self.assertIn(expected, text)
            for private in ["Avery", "C001", "83000", "70000", "T001"]:
                self.assertNotIn(private, text)
            choices = options["extra_body"]["structured_outputs"]["choice"]
            self.assertEqual(choices, list(app.evidence(result)))
            return AIMessage(content=choices[1])

        self.assertEqual(
            app.explain(result, "Why this card?", RunnableLambda(answer)),
            "The simulated gap between Waypoint and Canvas is USD 12.70.",
        )

    def test_model_cannot_substitute_unverified_text(self):
        result = app.compare(self.db, ROW)

        def unsupported(prompt, **options):
            return AIMessage(content="Canvas wins by 900 dollars.")

        with self.assertRaisesRegex(ValueError, "Unexpected topic"):
            app.explain(result, "Why?", RunnableLambda(unsupported))

    @unittest.skipUnless(os.environ.get("DOZER_LIVE") == "1", "requires running sample")
    def test_live_dozer(self):
        for customer, count, total, best in [
            ("C001", 4, 83000, ("Waypoint", 2930)),
            ("C002", 3, 46400, ("Pantry", 1718)),
            ("C003", 3, 20000, ("Bistro", 695)),
        ]:
            row = app.profile(customer)
            self.assertEqual(
                (row["transaction_count"], row["total_cents"]), (count, total)
            )
            self.assertEqual(app.compare(self.db, row)["results"][0], best)
        with self.assertRaises(ValueError):
            app.profile("C999")


if __name__ == "__main__":
    unittest.main()
