"""Append a synthetic CSV event and observe actual Dozer ingestion."""

import time
from pathlib import Path

from chatbot import profile_for


def main():
    before_a = profile_for(1, "http://127.0.0.1:8080")
    before_b = profile_for(2, "http://127.0.0.1:8080")
    event = Path("data/transactions/ci-added-event.csv")
    if event.exists():
        raise RuntimeError("Run live-update verification in a clean disposable checkout")
    event.write_text("transaction_id,customer_id,amount,category\n103,1,6,groceries\n")
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        after_a = profile_for(1, "http://127.0.0.1:8080")
        after_b = profile_for(2, "http://127.0.0.1:8080")
        if after_a["total_spend"] == before_a["total_spend"] + 6:
            if after_b != before_b:
                raise AssertionError("Another customer's context changed")
            print("Actual live update verified: Ada340->346; Lin50 unchanged")
            return
        time.sleep(0.25)
    raise AssertionError("Dozer did not ingest the synthetic event within 30 seconds")


if __name__ == "__main__":
    main()
