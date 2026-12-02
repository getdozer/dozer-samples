"""Banking chatbot CLI: Dozer + LLM + Vector DB + LangChain.

Usage:
    python -m app.banking_chatbot --customer C001 --question "What is the best travel card for me?"
    python -m app.banking_chatbot --customer C001 --interactive
    python -m app.banking_chatbot --customer C001 --scripted demo/questions.txt

Modes:
    --offline (default)   Read the CSV fixtures, no Dozer needed, no API key.
    --dozer [URL]         Read the live Dozer REST API (default http://localhost:8080).
    --openai              Answer with ChatOpenAI instead of the offline
                          responder (requires OPENAI_API_KEY).

The chatbot never recommends a card the customer is not eligible for: the
vector store is built only over the ``eligible_cards`` view, and the LLM
only ever sees that ranked list plus the Dozer customer profile.
"""

from __future__ import annotations

import argparse
import sys

from app.dozer_client import DozerClient, OfflineFixture
from app.langchain_chain import build_context, create_chain
from app.vector_store import rank_products


def answer_question(source, customer_id, question, use_openai=False):
    """Answer one question for one customer.

    Returns ``(answer, context)``. Raises ``ValueError`` for an unknown
    customer and for an empty question.
    """
    if not question or not question.strip():
        raise ValueError("Please ask a question (the question was empty).")
    profile = source.profile_for(customer_id)
    if profile is None:
        raise ValueError(f"Unknown customer id: {customer_id!r}. Try one of C001-C012.")
    top_category = source.top_category(customer_id)
    spending = source.category_spending(customer_id)
    eligible = source.eligible_cards(customer_id)
    ranked = rank_products(question, eligible, top_category=top_category, top_k=3)
    context = build_context(profile, top_category, spending, ranked)
    chain = create_chain(use_openai=use_openai)
    answer = chain.invoke({"context": context, "question": question.strip()})
    return answer, context


def _make_source(args):
    if args.dozer is not None:
        return DozerClient(base_url=args.dozer or "http://localhost:8080")
    return OfflineFixture()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="LLM banking chatbot (Dozer + LangChain + local vector search)."
    )
    parser.add_argument("--customer", required=True, help="Customer id, e.g. C001")
    parser.add_argument("--question", help="One question to answer and exit.")
    parser.add_argument("--interactive", action="store_true", help="Ask questions in a loop.")
    parser.add_argument("--scripted", metavar="FILE", help="Answer each question in FILE, one per line.")
    parser.add_argument("--dozer", nargs="?", const="http://localhost:8080",
                        help="Use the live Dozer REST API (optional base URL).")
    parser.add_argument("--openai", action="store_true",
                        help="Answer with ChatOpenAI (needs OPENAI_API_KEY).")
    args = parser.parse_args(argv)

    try:
        source = _make_source(args)
    except Exception as exc:  # noqa: BLE001 - report cleanly to the CLI user
        print(f"Error: could not start the data source: {exc}", file=sys.stderr)
        return 1

    questions = []
    if args.question:
        questions.append(args.question)
    if args.scripted:
        with open(args.scripted, encoding="utf-8") as handle:
            questions.extend(line.strip() for line in handle if line.strip())
    if not questions and not args.interactive:
        parser.error("give --question, --scripted FILE, or --interactive")

    for question in questions:
        try:
            answer, _ = answer_question(source, args.customer, question, use_openai=args.openai)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(f"You: {question}")
        print(answer)
        print()

    if args.interactive:
        print("Ask me about credit cards (type 'quit' to stop).")
        while True:
            try:
                question = input("You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if question.lower() in {"quit", "exit"}:
                break
            if not question:
                continue
            try:
                answer, _ = answer_question(source, args.customer, question, use_openai=args.openai)
            except ValueError as exc:
                print(f"Error: {exc}")
                continue
            print(answer)
            print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
