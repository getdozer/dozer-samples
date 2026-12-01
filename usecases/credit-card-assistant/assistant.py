"""Compare fictional cards using two Dozer APIs, a local Qdrant index, and a local LLM."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from urllib.request import Request, urlopen

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from qdrant_client import QdrantClient, models

HERE = Path(__file__).resolve().parent
DOZER = "http://127.0.0.1:7812"
MODEL = "http://127.0.0.1:7814/v1/chat/completions"
DIMENSIONS = 128


def post(url, body):
    request = Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def customer_context(customer):
    def rows(endpoint):
        found = post(
            DOZER + "/" + endpoint + "/query",
            {"$filter": {"customer_id": {"$eq": customer}}},
        )
        if any(row["customer_id"] != customer for row in found):
            raise ValueError("Unexpected customer in Dozer response")
        return found

    preferences = rows("preferences")
    if len(preferences) != 1:
        raise ValueError("Unknown sample customer")
    spend = {row["category"]: int(row["spend_cents"]) for row in rows("spending")}
    return {
        "annual_fee_cap": int(preferences[0]["annual_fee_cap"]),
        "spend_cents": spend,
    }


def embed(text):
    # Deterministic term hashing keeps the tiny catalogue reproducible without an embedding download.
    vector = [0.0] * DIMENSIONS
    for term in re.findall(r"[a-z]+", text.lower()):
        digest = hashlib.sha256(term.encode()).digest()
        vector[int.from_bytes(digest[:2], "big") % DIMENSIONS] += 1
    norm = math.sqrt(sum(x * x for x in vector)) or 1
    return [x / norm for x in vector]


def retrieve(question, context):
    cards = json.loads((HERE / "cards.json").read_text())
    client = QdrantClient(":memory:")
    try:
        client.create_collection(
            "cards",
            vectors_config=models.VectorParams(
                size=DIMENSIONS, distance=models.Distance.COSINE
            ),
        )
        client.upsert(
            "cards",
            points=[
                models.PointStruct(
                    id=i,
                    vector=embed(card["description"] + " " + " ".join(card["rates"])),
                    payload=card,
                )
                for i, card in enumerate(cards)
            ],
        )
        terms = question + " " + " ".join(context["spend_cents"])
        matches = client.query_points(
            "cards",
            query=embed(terms),
            limit=len(cards),
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="annual_fee",
                        range=models.Range(lte=context["annual_fee_cap"]),
                    )
                ]
            ),
        ).points
        result = []
        for hit in matches:
            card = dict(hit.payload)
            # Integer cents and actual net purchases include refunds, with no assumed annualization.
            hundredths_of_cents = sum(
                cents * card["rates"].get(category, card["rates"]["other"])
                for category, cents in context["spend_cents"].items()
            )
            result.append(
                {
                    **card,
                    "sample_rewards_cents": round(hundredths_of_cents / 100),
                    "relevance": hit.score,
                }
            )
        return sorted(
            result, key=lambda c: (-c["sample_rewards_cents"], -c["relevance"], c["id"])
        )
    finally:
        client.close()


def explain(question, context, cards):
    top = cards[0]
    positives = {k: v for k, v in context["spend_cents"].items() if v > 0}
    facts = {
        "rewards": f'{top["name"]} earns the highest sample rewards at ${top["sample_rewards_cents"]/100:.2f}.',
        "annual_fee": f'{top["name"]} charges ${top["annual_fee"]} per year. Your sample annual fee cap is ${context["annual_fee_cap"]}.',
        "period": "The comparison uses the purchases shown and does not project a full year of rewards.",
    }
    if positives:
        category = max(positives, key=positives.get)
        rate = top["rates"].get(category, top["rates"]["other"])
        facts["spending"] = (
            f'Your largest net spending category is {category} (${positives[category]/100:.2f}). {top["name"]} earns {rate}% there.'
        )
    if len(cards) > 1:
        other = cards[1]
        facts["alternative"] = (
            f'{other["name"]} earns ${other["sample_rewards_cents"]/100:.2f} on these purchases and has a ${other["annual_fee"]} annual fee.'
        )
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You answer questions about fictional cards. Choose two or three different fact IDs that best answer the question, in reading order. Return only the requested JSON.",
            ),
            (
                "human",
                "Question: {question}\nAvailable facts computed from this customer's Dozer context and the retrieved catalogue:\n{facts}",
            ),
        ]
    )
    schema = {
        "type": "object",
        "properties": {
            "facts": {
                "type": "array",
                "minItems": 2,
                "maxItems": 3,
                "items": {"type": "string", "enum": list(facts)},
            }
        },
        "required": ["facts"],
        "additionalProperties": False,
    }

    def choose(messages):
        body = {
            "model": "sample-local",
            "temperature": 0,
            "max_tokens": 100,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "card_explanation", "schema": schema},
            },
            "messages": [
                {
                    "role": "system" if m.type == "system" else "user",
                    "content": m.content,
                }
                for m in messages.to_messages()
            ],
        }
        content = post(MODEL, body)["choices"][0]["message"]["content"]
        selected = list(dict.fromkeys(json.loads(content)["facts"]))
        if not selected or any(k not in facts for k in selected):
            raise ValueError("The local model selected a fact outside the catalogue")
        return " ".join(facts[k] for k in selected)

    return (prompt | RunnableLambda(choose)).invoke(
        {"question": question, "facts": json.dumps(facts)}
    )


def answer(customer, question):
    context = customer_context(customer)
    cards = retrieve(question, context)
    if not cards:
        return "No sample product meets the annual fee cap."
    lines = [
        f'{c["name"]}: annual fee ${c["annual_fee"]}, rewards on the sample purchases ${c["sample_rewards_cents"]/100:.2f}.'
        for c in cards
    ]
    if not context["spend_cents"]:
        return (
            "No transactions are available for this sample customer. Eligible options:\n"
            + "\n".join(lines)
        )
    narrative = explain(question, context, cards)
    return narrative + "\n\nCatalogue comparison\n" + "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("customer", help="C001, C002, or C003")
    parser.add_argument(
        "question",
        nargs="?",
        default="Which card fits my purchases? Explain the tradeoff.",
    )
    args = parser.parse_args()
    print(answer(args.customer, args.question))
