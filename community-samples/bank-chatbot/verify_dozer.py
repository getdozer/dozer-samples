"""Verify the synthetic multi-source profile API, not a simulated Dozer server."""

import json
from urllib.request import urlopen


def verify_profiles(base_url="http://127.0.0.1:8080"):
    with urlopen(f"{base_url}/profiles", timeout=5) as response:
        rows = json.load(response)
    if not isinstance(rows, list):
        raise ValueError("Expected a Dozer record array")
    observed = {
        (row["customer_id"], row["name"]): row["total_spend"] for row in rows
    }
    expected = {(1, "Ada"): 340, (2, "Lin"): 50}
    if len(rows) != 2 or observed != expected:
        raise ValueError(f"Unexpected joined profiles: {observed!r}")
    print("Actual Dozer joined profiles verified: Ada=340, Lin=50")
    return rows


if __name__ == "__main__":
    verify_profiles()
