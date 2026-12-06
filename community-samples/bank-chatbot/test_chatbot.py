import unittest

from chatbot import ProductSelection, explain_selection, local_url, retrieve_products, select_profile


class RetrievalTests(unittest.TestCase):
    def test_customer_context_contains_only_selected_identity(self):
        rows = [dict(customer_id=1, name="Ada", total_spend=340, internal="hidden"), dict(customer_id=2, name="Lin", total_spend=50)]
        self.assertEqual(select_profile(rows, 2), dict(customer_id=2, name="Lin", total_spend=50))
        with self.assertRaises(ValueError):
            select_profile(rows, 999)
        with self.assertRaises(ValueError):
            select_profile(rows + [rows[0]], 1)

    def test_model_cannot_introduce_unretrieved_product(self):
        context = {"profile": dict(customer_id=1, name="Ada", total_spend=340), "products": retrieve_products("travel", 0)}
        with self.assertRaises(ValueError):
            explain_selection(context, ProductSelection(product_id=3))
        facts = explain_selection(context, ProductSelection(product_id=1))["verified_facts"]
        self.assertEqual(facts["annual_fee"], 0)
        self.assertEqual(facts["observed_total_spend"], 340)

    def test_no_fee_filters_premium_and_finds_travel(self):
        products = retrieve_products("travel purchase rewards", 0)
        self.assertEqual(products[0]["name"], "Travel Zero")
        self.assertTrue(all(p["annual_fee"] == 0 for p in products))

    def test_paid_catalogue_can_retrieve_premium(self):
        products = retrieve_products("premium lounge", 100)
        self.assertEqual(products[0]["name"], "Travel Premium")

    def test_negative_fee_rejected(self):
        with self.assertRaises(ValueError):
            retrieve_products("travel", -1)

    def test_nonlocal_or_authenticated_endpoints_rejected(self):
        for value in ["https://example.com", "http://10.0.0.1", "http://user:secret@localhost"]:
            with self.assertRaises(ValueError):
                local_url(value)
        self.assertEqual(local_url("http://127.0.0.1:8080/"), "http://127.0.0.1:8080")


if __name__ == "__main__":
    unittest.main()
