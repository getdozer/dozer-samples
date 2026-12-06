import unittest

from chatbot import local_url, retrieve_products


class RetrievalTests(unittest.TestCase):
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
