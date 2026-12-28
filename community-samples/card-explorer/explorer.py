"""Compare fictional card rewards against one Dozer profile, then explain locally."""

import argparse
import json
import re
from contextlib import closing
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from qdrant_client import QdrantClient, models

CATEGORIES = ("travel", "grocery", "dining")
CARDS = json.loads(Path(__file__).with_name("cards.json").read_text())
DOZER = "http://127.0.0.1:58080"
MODEL = "Qwen/Qwen2.5-0.5B-Instruct"


def profile(customer_id, base=DOZER):
    if not re.fullmatch(r"C[0-9]{3}", customer_id):
        raise ValueError("Use a fixture ID such as C001")
    query = {"$filter": {"customer_id": customer_id}, "$limit": 2}
    request = Request(
        base + "/profiles/query",
        data=json.dumps(query).encode(),
        headers={"Content-Type": "application/json"},
    )
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        rows = json.load(response)
    if len(rows) != 1 or rows[0]["customer_id"] != customer_id:
        raise ValueError(
            "Expected one matching profile. Check the ID and Dozer ingestion."
        )
    row = rows[0]
    cents = [row[c + "_cents"] for c in CATEGORIES]
    if (
        any(type(v) is not int or v < 0 for v in cents)
        or sum(cents) != row["total_cents"]
    ):
        raise ValueError("Expected nonnegative amounts in the three sample categories")
    return row


def catalog(client):
    client.create_collection(
        "cards",
        vectors_config=models.VectorParams(
            size=len(CATEGORIES), distance=models.Distance.DOT
        ),
    )
    client.upsert(
        "cards",
        points=[
            models.PointStruct(
                id=i, vector=[float(card[c]) for c in CATEGORIES], payload=card
            )
            for i, card in enumerate(CARDS)
        ],
    )


def compare(client, row, category=None):
    # The dot product of cents spent and reward percentages ranks the cards.
    spend = [row[c + "_cents"] if category in (c, None) else 0 for c in CATEGORIES]
    if not sum(spend):
        raise ValueError("No sample spending in this category")
    hits = client.query_points("cards", query=list(map(float, spend)), limit=2).points
    results = []
    for hit in hits:
        card = hit.payload
        # Use integer amounts, never a floating-point similarity score, for display.
        hundredths = sum(v * card[c] for v, c in zip(spend, CATEGORIES))
        results.append((card["name"], (hundredths + 50) // 100))
    largest = CATEGORIES[spend.index(max(spend))]
    return {
        "row": row,
        "scope": category or "all",
        "spend": sum(spend),
        "largest": largest,
        "rate": hits[0].payload[largest],
        "alt_rate": hits[1].payload[largest],
        "results": results,
    }


def evidence(result):
    (winner, high), (runner, low) = result["results"]
    category = result["largest"]
    rate, other = result["rate"], result["alt_rate"]
    return {
        "rates": f"The {category} rate is {rate}% for {winner} and {other}% for {runner}.",
        "gap": f"The simulated gap between {winner} and {runner} is {dollars(high - low)}.",
        "category": f"The largest expense category in this comparison is {category}.",
        "help": "I can compare the sample rates, rewards gap or largest category.",
    }


PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "Classify the user's question. Reply with one topic from the list. Use help for unrelated topics.",
        ),
        ("human", "What percentage does this card earn?"),
        ("ai", "rates"),
        ("human", "How far apart are the rewards?"),
        ("ai", "gap"),
        ("human", "Where did I spend the most?"),
        ("ai", "category"),
        (
            "human",
            "Topics and facts for this customer:\n{choices}\nUser question: {question}\nTopic:",
        ),
    ]
)


def explain(result, question, model):
    # A small free-form model can reverse the ranking. Restrict decoding
    # to a topic, then return the corresponding computed evidence.
    facts = evidence(result)
    constrained = model.bind(extra_body={"structured_outputs": {"choice": list(facts)}})
    chain = PROMPT | constrained | StrOutputParser()
    choices = "\n".join(f"{topic}: {fact}" for topic, fact in facts.items())
    topic = chain.invoke({"choices": choices, "question": question}).strip()
    if topic not in facts:
        raise ValueError("Unexpected topic. Check vLLM structured outputs.")
    return facts[topic]


def dollars(cents):
    return f"USD {cents // 100}.{cents % 100:02d}"


def report(result):
    row = result["row"]
    print(
        f"Dozer   {row['display_name']} | {row['transaction_count']} purchases | preference: {row['preference']}"
    )
    print(
        f"Scope   {result['scope']} | {dollars(result['spend'])} | largest: {result['largest']}"
    )
    for i, (name, cents) in enumerate(result["results"], 1):
        print(f"Rank {i}  {name:<12} {dollars(cents)} simulated rewards")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("customer")
    parser.add_argument("question", nargs="?", default="How do the rates compare?")
    parser.add_argument(
        "--category", choices=CATEGORIES, help="Limit the calculation to one category"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--chat",
        action="store_true",
        help="Ask follow-up questions about the same comparison",
    )
    mode.add_argument(
        "--compare-only", action="store_true", help="Skip the language model"
    )
    parser.add_argument(
        "--model", default=MODEL, help="Model served on loopback port 8000"
    )
    args = parser.parse_args()
    with closing(QdrantClient(":memory:")) as db:
        catalog(db)
        pipeline = RunnableLambda(profile) | RunnableLambda(
            lambda row: compare(db, row, args.category)
        )
        result = pipeline.invoke(args.customer)
    report(result)
    if not args.compare_only:
        from langchain_openai import ChatOpenAI
        from openai import APIError

        model = ChatOpenAI(
            model=args.model,
            temperature=0,
            max_tokens=60,
            timeout=30,
            max_retries=0,
            base_url="http://127.0.0.1:8000/v1",
            api_key="unused-local-placeholder",
        )
        question = args.question
        while question:
            try:
                print("Answer  " + explain(result, question, model))
            except APIError as exc:
                raise SystemExit(
                    "Check vLLM on port 8000 and the model ID, or use --compare-only."
                ) from exc
            if not args.chat:
                break
            try:
                question = input(
                    "Ask about rates, gap or largest category (Enter exits)> "
                ).strip()
            except EOFError:
                break


if __name__ == "__main__":
    try:
        main()
    except (URLError, TimeoutError, ValueError) as exc:
        raise SystemExit(f"Card Explorer: {exc}") from exc
