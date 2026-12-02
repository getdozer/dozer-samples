"""Tests for dozer-config.yaml: it parses and is internally consistent.

These tests guard the Dozer side of the sample: the YAML must be valid,
every source table must exist in the LocalStorage connection, every SQL
view (``INTO``) must be covered by a Dummy sink and served at the
auto-exposed ``/<table_name>`` API path (Dozer >= 0.4 has no
``endpoints:`` section), and the SQL must only reference tables the
config defines.
"""

import os
import re
import sys
import unittest

import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..")
CONFIG_PATH = os.path.join(SAMPLE_DIR, "dozer-config.yaml")


def _strip_sql_comments(sql):
    # Comments must not affect the structural checks below (e.g. a note
    # mentioning "JOIN ON" or "INTO" must not be read as SQL).
    return "\n".join(
        line.split("--", 1)[0] for line in sql.splitlines()
    )


def _unknown_tag(loader, tag_suffix, node):
    # dozer-config.yaml uses custom tags (!LocalStorage, !Table, !CSV).
    # For structural tests we only care about the mapping underneath.
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node, deep=True)
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node, deep=True)
    return loader.construct_scalar(node)


yaml.SafeLoader.add_multi_constructor("!", _unknown_tag)


def _load_config():
    with open(CONFIG_PATH, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


class TestDozerConfig(unittest.TestCase):
    def setUp(self):
        self.config = _load_config()

    def test_version_and_app_name(self):
        self.assertEqual(self.config["version"], 1)
        self.assertEqual(self.config["app_name"], "llm-banking-chatbot")

    def test_local_storage_connection_with_three_csv_tables(self):
        connections = self.config["connections"]
        self.assertEqual(len(connections), 1)
        connection = connections[0]
        self.assertEqual(connection["name"], "banking_data")
        details = connection["config"]["details"]
        self.assertEqual(details["path"], "data")
        tables = connection["config"]["tables"]
        table_names = sorted(t["name"] for t in tables)
        self.assertEqual(table_names, ["card_products", "customers", "transactions"])
        for table in tables:
            self.assertEqual(table["config"]["extension"], ".csv")
            # The CSV files must actually exist under data/<table>/<table>.csv.
            csv_path = os.path.join(
                SAMPLE_DIR, "data", table["name"], f"{table['name']}.csv"
            )
            self.assertTrue(os.path.exists(csv_path), f"missing {csv_path}")

    def test_sources_match_connection_tables(self):
        tables = {t["name"] for t in self.config["connections"][0]["config"]["tables"]}
        for source in self.config["sources"]:
            self.assertIn(source["table_name"], tables)
            self.assertEqual(source["connection"], "banking_data")

    def test_api_paths_and_sinks_cover_sql_outputs(self):
        # Dozer >= 0.4 exposes every cache automatically at /<table_name>
        # (no `endpoints:` section anymore) and requires every SQL output
        # table to be used by a sink.
        sql = _strip_sql_comments(self.config["sql"])
        produced = set(re.findall(r"INTO\s+(\w+)", sql))
        self.assertEqual(
            produced,
            {"customer_profiles", "category_spending", "eligible_cards"},
        )
        sinks = {s["config"]["table_name"] for s in self.config["sinks"]}
        self.assertEqual(sinks, produced)
        sources = {s["table_name"] for s in self.config["sources"]}
        # The REST client must use the auto-exposed paths for every served
        # table (3 SQL views + the raw card_products source table).
        from app.dozer_client import (
            ENDPOINT_ELIGIBLE,
            ENDPOINT_PRODUCTS,
            ENDPOINT_PROFILES,
            ENDPOINT_SPENDING,
        )

        self.assertEqual(
            {
                ENDPOINT_PROFILES,
                ENDPOINT_SPENDING,
                ENDPOINT_PRODUCTS,
                ENDPOINT_ELIGIBLE,
            },
            {f"/{t}" for t in produced | {"card_products"}},
        )
        self.assertTrue(all(p.startswith("/") for p in (
            ENDPOINT_PROFILES, ENDPOINT_SPENDING,
            ENDPOINT_PRODUCTS, ENDPOINT_ELIGIBLE,
        )))

    def test_sql_references_only_known_tables(self):
        known = {"customers", "transactions", "card_products",
                 "customer_profiles", "category_spending", "eligible_cards"}
        sql = _strip_sql_comments(self.config["sql"])
        referenced = set(re.findall(r"(?:FROM|JOIN)\s+(\w+)", sql))
        self.assertTrue(referenced <= known, f"unknown tables: {referenced - known}")

    def test_sql_has_no_select_star(self):
        # Explicit columns keep the produced schemas stable and reviewable.
        self.assertNotIn("SELECT *", self.config["sql"])


if __name__ == "__main__":
    unittest.main()
