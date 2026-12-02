"""LangChain chain for the banking chatbot.

The chain is the same whether an LLM API key is present or not:

* **Retrieval** happens in :mod:`app.vector_store` (local TF-IDF over the
  cards the customer is eligible for, boosted by their top spending
  category). The retrieved cards plus the Dozer customer profile are
  formatted into the ``context`` the chain receives.
* **Generation** uses a ``ChatPromptTemplate`` + LLM + ``StrOutputParser``.
  With ``OPENAI_API_KEY`` set and ``--openai``, the LLM is
  ``ChatOpenAI(model="gpt-4o-mini")``. Without a key (the default) the LLM
  is :func:`offline_llm`, a deterministic template responder implemented
  as a LangChain ``RunnableLambda`` — same chain shape, no key, no network,
  and fully reproducible answers for tests and the demo video.

A :class:`TfidfRetriever` is also provided: the TF-IDF store wrapped as a
real LangChain ``BaseRetriever``, so the retrieval step can be dropped
into any LangChain retrieval chain (``create_retrieval_chain`` and friends)
unchanged.
"""

from __future__ import annotations

import os
import re

try:
    from langchain_core.documents import Document
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_core.retrievers import BaseRetriever
    from langchain_core.runnables import RunnableLambda

    _LANGCHAIN_AVAILABLE = True
except ImportError:  # pragma: no cover - langchain-core is in requirements.txt
    Document = None  # type: ignore[assignment]
    StrOutputParser = None  # type: ignore[assignment]
    ChatPromptTemplate = None  # type: ignore[assignment]
    BaseRetriever = object  # type: ignore[assignment]
    RunnableLambda = None  # type: ignore[assignment]
    _LANGCHAIN_AVAILABLE = False

SYSTEM_PROMPT = (
    "You are a helpful banking assistant for a credit-card advisor. "
    "Answer ONLY using the customer profile and card list in the context. "
    "Recommend at most three cards, always from the eligible list, and "
    "explain each recommendation with the customer's own spending "
    "behaviour. If the context does not contain an answer, say so instead "
    "of inventing one. Keep the answer short and friendly."
)

PROMPT_TEMPLATE = ChatPromptTemplate.from_messages(
    [
        ("system", SYSTEM_PROMPT),
        (
            "human",
            "Context:\n{context}\n\nQuestion: {question}\n\n"
            "Answer in plain text. Start with a one-line greeting that "
            "uses the customer's name.",
        ),
    ]
) if _LANGCHAIN_AVAILABLE else None


def build_context(profile, top_category, spending_rows, ranked_cards):
    """Format the retrieval + profile facts the LLM may use."""
    lines = [
        f"Customer: {profile['name']} (id {profile['customer_id']}, age {profile['age']}, {profile['city']})",
        f"Segment: {profile['segment']}; credit score: {profile['credit_score']}; "
        f"member since {profile['member_since']}.",
        f"Lifetime spend: ${profile['total_spend']:.2f} across {profile['txn_count']} transactions "
        f"(average ${profile['avg_txn_amount']:.2f}).",
        f"Top spending category: {top_category or 'unknown'}.",
    ]
    if spending_rows:
        breakdown = ", ".join(
            f"{row['merchant_category']} ${row['category_spend']:.2f}" for row in spending_rows
        )
        lines.append(f"Spend by category: {breakdown}.")
    lines.append("Eligible cards (ranked best first):")
    for score, card in ranked_cards:
        lines.append(
            f"- {card['product_name']} ({card['product_category']}): {card['rewards']}, "
            f"annual fee ${card['annual_fee_usd']:.0f}, APR {card['apr_percent']}%, "
            f"perks: {card['perks']} (match score {score:.2f})"
        )
    return "\n".join(lines)


def _parse_rendered_prompt(text):
    """Split a rendered prompt back into its context and question parts."""
    match = re.search(r"Context:\n(.*?)\n\nQuestion:\s*(.*)", text, re.DOTALL)
    if not match:
        return text, ""
    return match.group(1).strip(), match.group(2).strip()


def offline_llm(prompt_value):
    """Deterministic, keyless stand-in for an LLM.

    Takes the rendered prompt, reads the customer name and the ranked
    eligible cards out of its context block, and composes a short answer
    that only uses facts from that context. Used as a LangChain
    ``RunnableLambda`` so the chain shape is identical to the OpenAI path.
    """
    text = prompt_value.to_string() if hasattr(prompt_value, "to_string") else str(prompt_value)
    context, question = _parse_rendered_prompt(text)
    name_match = re.search(r"Customer:\s*([^(]+?)\s*\(id", context)
    name = name_match.group(1).strip() if name_match else "there"
    top_category_match = re.search(r"Top spending category:\s*([^\n.]+)", context)
    top_category = top_category_match.group(1).strip() if top_category_match else "unknown"
    cards = re.findall(
        r"^- (.+?) \((.+?)\): (.+?), annual fee \$(\d+), APR ([\d.]+)%, perks: (.+?) \(match score ([\d.]+)\)",
        context,
        re.MULTILINE,
    )
    if not cards:
        return (
            f"Hi {name}! I could not find a card that fits your profile from "
            "the information I have. Could you tell me a bit more about "
            "what you are looking for?"
        )
    best = cards[0]
    answer = [
        f"Hi {name}! Based on your profile, here is my recommendation.",
        "",
        f"Top pick: {best[0]} — {best[2]}. It costs ${best[3]} per year at "
        f"{best[4]}% APR, and it fits because your top spending category is "
        f"{top_category}. Perks: {best[5]}.",
    ]
    if len(cards) > 1:
        answer.append("")
        answer.append("Other good fits:")
        for card in cards[1:3]:
            answer.append(
                f"- {card[0]} ({card[1]}): {card[2]}, ${card[3]} per year, "
                f"{card[4]}% APR."
            )
    answer.append("")
    answer.append(
        "This is based only on your Dozer customer profile and the cards "
        "you are eligible for — I did not invent any product."
    )
    return "\n".join(answer)


def create_chain(use_openai=False):
    """Build the ``prompt | llm | parser`` chain.

    ``use_openai=True`` selects ``ChatOpenAI`` and requires
    ``OPENAI_API_KEY`` to be set; anything else (or a missing key) falls
    back to the deterministic offline responder.
    """
    if not _LANGCHAIN_AVAILABLE:
        raise RuntimeError("langchain-core is required (see requirements.txt).")
    if use_openai and os.environ.get("OPENAI_API_KEY"):
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    else:
        llm = RunnableLambda(offline_llm)
    return PROMPT_TEMPLATE | llm | StrOutputParser()


if _LANGCHAIN_AVAILABLE:
    from pydantic import ConfigDict

    class TfidfRetriever(BaseRetriever):
        """The local TF-IDF store exposed as a LangChain retriever."""

        store: object
        top_k: int = 3

        model_config = ConfigDict(arbitrary_types_allowed=True)

        def _get_relevant_documents(self, query, *, run_manager=None):
            results = self.store.search(query, top_k=self.top_k)
            return [
                Document(
                    page_content=doc["text"],
                    metadata={"doc_id": doc["doc_id"], "score": round(score, 4)},
                )
                for score, doc in results
            ]

else:  # pragma: no cover - langchain-core is in requirements.txt
    class TfidfRetriever:  # type: ignore[no-redef]
        """Fallback retriever with the same interface, no LangChain needed."""

        def __init__(self, store, top_k=3):
            self.store = store
            self.top_k = top_k

        def invoke(self, query):
            return [
                {"page_content": doc["text"], "metadata": {"doc_id": doc["doc_id"], "score": score}}
                for score, doc in self.store.search(query, top_k=self.top_k)
            ]
