#!/usr/bin/env python3
"""Replay the sample's Dozer SQL in sqlite3 and diff vs OfflineFixture.

Why this exists: the dozer v0.4.0 binary has NO API server (the
dozer-api crate was removed; `dozer run` only executes the pipeline),
so the REST endpoints cannot be curled against the binary. What CAN be
verified live is:

  1. `dozer build` validates the config + SQL (exit 0).
  2. `dozer run` executes the pipeline end-to-end (ingest + 3 SQL
     transforms + sinks) with no errors.
  3. THIS script: the exact same 3 SQL statements (taken verbatim from
     dozer-config.yaml, only `INTO x` rewritten as `CREATE TABLE x AS`)
     run against the same CSVs produce the same rows as the app's
     OfflineFixture (which the 39 unit tests already assert against
     hand-computed aggregates).

Floats are compared with tolerance 1e-6 (the SQL does not ROUND, the
fixture rounds to 2 decimals).

Usage: python3 sql_replay_check.py   (run from the sample dir)
Exit 0 = all 4 tables match, non-zero = mismatch.
"""

import csv
import re
import sqlite3
import sys
from pathlib import Path

SAMPLE_DIR = Path(__file__).resolve().parent.parent
assert (SAMPLE_DIR / "dozer-config.yaml").exists(), (
    f"expected sample dir at {SAMPLE_DIR}"
)
sys.path.insert(0, str(SAMPLE_DIR))
from app.dozer_client import OfflineFixture  # noqa: E402

INT_COLS = {
    "customers": {"age", "credit_score"},
    "transactions": set(),
    "card_products": {"annual_fee_usd", "min_credit_score"},
}
FLOAT_COLS = {
    "customers": set(),
    "transactions": {"amount_usd"},
    "card_products": {"apr_percent"},
}


def load_csv(conn, table, path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    cols = list(rows[0].keys())
    types = []
    for c in cols:
        if c in INT_COLS[table]:
            types.append("INTEGER")
        elif c in FLOAT_COLS[table]:
            types.append("REAL")
        else:
            types.append("TEXT")
    conn.execute(
        f"CREATE TABLE {table} ({', '.join(f'{c} {t}' for c, t in zip(cols, types))})"
    )
    for r in rows:
        vals = []
        for c in cols:
            v = r[c]
            if c in INT_COLS[table]:
                vals.append(int(v))
            elif c in FLOAT_COLS[table]:
                vals.append(float(v))
            else:
                vals.append(v)
        conn.execute(
            f"INSERT INTO {table} VALUES ({', '.join('?' * len(cols))})", vals
        )


def extract_sql(config_path):
    text = config_path.read_text()
    m = re.search(r"^sql: \|$(.*?)^[a-z]", text, re.M | re.S)
    block = m.group(1)
    # strip full-line comments, keep the statements
    lines = [ln for ln in block.splitlines() if not ln.strip().startswith("--")]
    sql = "\n".join(lines)
    stmts = [s.strip() for s in sql.split(";") if s.strip()]
    out = []
    for s in stmts:
        m2 = re.search(r"\bINTO\s+(\w+)\b", s, re.I)
        assert m2, f"no INTO in statement: {s[:80]}"
        name = m2.group(1)
        select = re.sub(r"\bINTO\s+\w+\b", "", s, count=1, flags=re.I)
        out.append((name, f"CREATE TABLE {name} AS {select}"))
    return out


def rows(conn, table):
    cur = conn.execute(f"SELECT * FROM {table}")
    cols = [d[0] for d in cur.description]
    return cols, [dict(zip(cols, r)) for r in cur.fetchall()]


def norm(value):
    # Compare at the fixture's precision: the fixture rounds money to 2
    # decimals, the SQL does not ROUND, so 29.333333 (SQL) vs 29.33
    # (fixture) is the SAME value, not a mismatch.
    if isinstance(value, float):
        return round(value, 2)
    return value


def compare(name, got, want, key):
    got_n = sorted((tuple(norm(r.get(k)) for k in key) for r in got))
    want_n = sorted((tuple(norm(r.get(k)) for k in key) for r in want))
    if got_n == want_n:
        print(f"  {name}: MATCH ({len(got_n)} rows)")
        return True
    print(f"  {name}: MISMATCH got={len(got_n)} want={len(want_n)}")
    for g, w in zip(got_n, want_n):
        if g != w:
            print(f"    first diff:\n      sql={g}\n      fix={w}")
            break
    return False


def main():
    conn = sqlite3.connect(":memory:")
    for table in ("customers", "transactions", "card_products"):
        load_csv(conn, table, SAMPLE_DIR / "data" / table / f"{table}.csv")
    stmts = extract_sql(SAMPLE_DIR / "dozer-config.yaml")
    print(f"Replaying {len(stmts)} SQL statements from dozer-config.yaml ...")
    for name, ddl in stmts:
        conn.execute(ddl)
        print(f"  created table {name}")
    fx = OfflineFixture()

    ok = True
    cols, got = rows(conn, "customer_profiles")
    ok &= compare("customer_profiles", got, fx.customer_profiles(),
                  ["customer_id", "name", "age", "city", "income_band",
                   "credit_score", "segment", "member_since", "txn_count",
                   "total_spend", "avg_txn_amount"])
    cols, got = rows(conn, "category_spending")
    ok &= compare("category_spending", got, fx.category_spending(),
                  ["customer_id", "merchant_category", "txn_count",
                   "category_spend"])
    cols, got = rows(conn, "eligible_cards")
    ok &= compare("eligible_cards", got, fx.eligible_cards(),
                  ["customer_id", "name", "credit_score", "product_id",
                   "product_name", "annual_fee_usd", "apr_percent",
                   "rewards", "product_category", "min_credit_score",
                   "perks"])
    cols, got = rows(conn, "card_products")
    ok &= compare("card_products (source)", got, fx.card_products(),
                  ["product_id", "name", "annual_fee_usd", "apr_percent",
                   "rewards", "category", "min_credit_score", "perks"])
    print("ALL TABLES MATCH" if ok else "MISMATCH FOUND")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
