"""Access to the Dozer APIs of the llm-banking-chatbot sample.

Two ways to get the same views:

* :class:`DozerClient` — talks to a running Dozer over its REST API
  (``POST <base_url><endpoint-path>/query`` with a JSON query body, see
  https://getdozer.io/docs/dozer/ and the samples in dozer-samples).
* :class:`OfflineFixture` — recomputes the exact same views from the CSV
  files in ``data/`` with plain Python. Used by ``--offline`` mode and by
  the test suite, so the sample can be explored and verified without a
  running Dozer (and without any API key).

Both expose the same three views, so the chatbot code above them does not
care which source is used:

* ``customer_profiles`` — one row per customer, with transaction aggregates.
* ``category_spending`` — spend per customer per merchant category.
* ``eligible_cards`` — cards whose minimum credit score the customer meets.
"""

from __future__ import annotations

import csv
import os
from collections import defaultdict
from dataclasses import dataclass, field

try:
    import requests
except ImportError:  # pragma: no cover - requests is in requirements.txt
    requests = None  # type: ignore[assignment]

# Endpoint paths, kept in sync with dozer-config.yaml. Dozer >= 0.4 has no
# `endpoints:` section: every cache (SQL views + source tables) is exposed
# automatically at /<table_name>, queried via POST <path>/query.
ENDPOINT_PROFILES = "/customer_profiles"
ENDPOINT_SPENDING = "/category_spending"
ENDPOINT_PRODUCTS = "/card_products"
ENDPOINT_ELIGIBLE = "/eligible_cards"

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "data")


def _to_float(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _read_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


@dataclass
class DataStore:
    """The three raw datasets, loaded once and shared by the fixture."""

    customers: list = field(default_factory=list)
    transactions: list = field(default_factory=list)
    card_products: list = field(default_factory=list)

    @classmethod
    def from_data_dir(cls, data_dir=DATA_DIR):
        store = cls()
        store.customers = _read_csv(os.path.join(data_dir, "customers", "customers.csv"))
        store.transactions = _read_csv(os.path.join(data_dir, "transactions", "transactions.csv"))
        store.card_products = _read_csv(os.path.join(data_dir, "card_products", "card_products.csv"))
        for row in store.customers:
            row["age"] = _to_int(row.get("age"))
            row["credit_score"] = _to_int(row.get("credit_score"))
        for row in store.transactions:
            row["amount_usd"] = _to_float(row.get("amount_usd"))
        for row in store.card_products:
            row["annual_fee_usd"] = _to_float(row.get("annual_fee_usd"))
            row["apr_percent"] = _to_float(row.get("apr_percent"))
            row["min_credit_score"] = _to_int(row.get("min_credit_score"))
        return store


class OfflineFixture:
    """Recomputes the Dozer SQL views in plain Python.

    The logic mirrors the ``sql:`` block of ``dozer-config.yaml`` exactly:
    a LEFT JOIN of customers to transactions grouped per customer, spend
    grouped per customer/category, and an eligibility join on credit score.
    """

    def __init__(self, store=None, data_dir=DATA_DIR):
        self.store = store or DataStore.from_data_dir(data_dir)

    def customer_profiles(self):
        by_customer = defaultdict(list)
        for txn in self.store.transactions:
            by_customer[txn["customer_id"]].append(txn)
        profiles = []
        for customer in self.store.customers:
            txns = by_customer.get(customer["customer_id"], [])
            total = sum(t["amount_usd"] for t in txns)
            profiles.append(
                {
                    "customer_id": customer["customer_id"],
                    "name": customer["name"],
                    "age": customer["age"],
                    "city": customer["city"],
                    "income_band": customer["income_band"],
                    "credit_score": customer["credit_score"],
                    "segment": customer["segment"],
                    "member_since": customer["member_since"],
                    "txn_count": len(txns),
                    "total_spend": round(total, 2),
                    "avg_txn_amount": round(total / len(txns), 2) if txns else 0.0,
                }
            )
        return profiles

    def category_spending(self, customer_id=None):
        grouped = defaultdict(lambda: {"txn_count": 0, "category_spend": 0.0})
        for txn in self.store.transactions:
            key = (txn["customer_id"], txn["merchant_category"])
            grouped[key]["txn_count"] += 1
            grouped[key]["category_spend"] += txn["amount_usd"]
        rows = [
            {
                "customer_id": customer_id,
                "merchant_category": category,
                "txn_count": values["txn_count"],
                "category_spend": round(values["category_spend"], 2),
            }
            for (customer_id, category), values in sorted(grouped.items())
        ]
        if customer_id is not None:
            rows = [r for r in rows if r["customer_id"] == customer_id]
        return rows

    def top_category(self, customer_id):
        """The merchant category a customer spends most on (or None)."""
        rows = self.category_spending(customer_id)
        if not rows:
            return None
        return max(rows, key=lambda r: r["category_spend"])["merchant_category"]

    def card_products(self):
        return list(self.store.card_products)

    def eligible_cards(self, customer_id=None):
        profiles = {p["customer_id"]: p for p in self.customer_profiles()}
        rows = []
        for profile in profiles.values():
            for product in self.store.card_products:
                if profile["credit_score"] >= product["min_credit_score"]:
                    rows.append(
                        {
                            "customer_id": profile["customer_id"],
                            "name": profile["name"],
                            "credit_score": profile["credit_score"],
                            "product_id": product["product_id"],
                            "product_name": product["name"],
                            "annual_fee_usd": product["annual_fee_usd"],
                            "apr_percent": product["apr_percent"],
                            "rewards": product["rewards"],
                            "product_category": product["category"],
                            "min_credit_score": product["min_credit_score"],
                            "perks": product["perks"],
                        }
                    )
        if customer_id is not None:
            rows = [r for r in rows if r["customer_id"] == customer_id]
        return rows

    def profile_for(self, customer_id):
        for profile in self.customer_profiles():
            if profile["customer_id"] == customer_id:
                return profile
        return None


class DozerClient:
    """Minimal client for the Dozer REST API.

    Dozer serves each endpoint at ``POST <base_url><path>/query`` with a
    JSON query body (``{}`` returns everything, ``{"$limit": n}`` limits,
    ``{"$filter": {...}}`` filters). Responses are JSON arrays of records;
    Dozer adds ``__dozer_record_id`` / ``__dozer_record_version`` fields,
    which this client strips out.
    """

    def __init__(self, base_url="http://localhost:8080", timeout=10):
        if requests is None:
            raise RuntimeError("The 'requests' package is required for live Dozer mode (see requirements.txt).")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _query(self, path, body=None):
        response = requests.post(
            f"{self.base_url}{path}/query",
            json=body or {},
            headers={"Content-Type": "application/json"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        records = response.json()
        cleaned = []
        for record in records:
            cleaned.append({k: v for k, v in record.items() if not k.startswith("__dozer_")})
        return cleaned

    def customer_profiles(self):
        return self._query(ENDPOINT_PROFILES)

    def category_spending(self, customer_id=None):
        if customer_id is None:
            return self._query(ENDPOINT_SPENDING)
        return self._query(
            ENDPOINT_SPENDING,
            {"$filter": {"customer_id": {"$eq": customer_id}}},
        )

    def top_category(self, customer_id):
        rows = self.category_spending(customer_id)
        if not rows:
            return None
        return max(rows, key=lambda r: r["category_spend"])["merchant_category"]

    def card_products(self):
        return self._query(ENDPOINT_PRODUCTS)

    def eligible_cards(self, customer_id=None):
        if customer_id is None:
            return self._query(ENDPOINT_ELIGIBLE)
        return self._query(
            ENDPOINT_ELIGIBLE,
            {"$filter": {"customer_id": {"$eq": customer_id}}},
        )

    def profile_for(self, customer_id):
        rows = self._query(
            ENDPOINT_PROFILES,
            {"$filter": {"customer_id": {"$eq": customer_id}}},
        )
        return rows[0] if rows else None
