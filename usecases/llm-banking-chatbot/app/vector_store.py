"""Local TF-IDF vector store for card-product retrieval.

The sample needs semantic search over the card catalogue (find the cards
whose description matches a question like "best travel card with lounge
access"), but it must work with no API key and no external service. This
module implements a small, deterministic TF-IDF retriever with the Python
standard library only:

* documents are card products (plus, optionally, customer-profile text),
* terms are lower-cased word tokens with a small stop-word list,
* ranking is cosine similarity, with two business boosts applied on top:
  only cards the customer is eligible for are considered, and cards whose
  category matches the customer's top spending category rank higher.

Nothing here calls an embedding API. If a maintainer wants dense
embeddings, they can swap :class:`TfidfVectorStore` for an OpenAI or
local-model embedding store behind the same ``search`` interface.
"""

from __future__ import annotations

import math
import re
from collections import Counter

TOKEN_RE = re.compile(r"[a-z0-9]+")

STOP_WORDS = frozenset(
    """
    a an the and or of on in for to with no per year all everything
    is are be best what which should get give me my i you your we our
    card cards credit product products do does can could would want
    looking looking-for about please tell show find recommend recommendation
    """.split()
)


def tokenize(text):
    """Lower-case word tokens, minus stop words."""
    return [t for t in TOKEN_RE.findall(str(text).lower()) if t not in STOP_WORDS]


class TfidfVectorStore:
    """TF-IDF index over a list of documents.

    Each document is a dict with a ``doc_id`` and a ``text`` field. Extra
    fields are kept on the document and returned with search results.
    """

    def __init__(self, documents):
        self.documents = list(documents)
        self._doc_freq = Counter()
        self._vectors = []
        self._norms = []
        for doc in self.documents:
            counts = Counter(tokenize(doc["text"]))
            for term in counts:
                self._doc_freq[term] += 1
            self._vectors.append(counts)
        self._doc_count = max(len(self.documents), 1)
        for idx, counts in enumerate(list(self._vectors)):
            vector = {}
            for term, count in counts.items():
                tf = 1.0 + math.log(count)
                idf = math.log(self._doc_count / self._doc_freq[term]) + 1.0
                vector[term] = tf * idf
            norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
            self._norms.append(norm)
            self._vectors[idx] = vector

    def _query_vector(self, query):
        counts = Counter(tokenize(query))
        vector = {}
        for term, count in counts.items():
            if term in self._doc_freq:
                tf = 1.0 + math.log(count)
                idf = math.log(self._doc_count / self._doc_freq[term]) + 1.0
                vector[term] = tf * idf
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        return vector, norm

    def search(self, query, top_k=3):
        """Return the ``top_k`` documents as ``(score, document)`` pairs.

        Scores are cosine similarities in [0, 1]. An empty or
        stop-word-only query scores 0 against everything and returns the
        documents in catalogue order with score 0.
        """
        query_vector, query_norm = self._query_vector(query)
        scored = []
        for doc, vector, norm in zip(self.documents, self._vectors, self._norms):
            dot = sum(query_vector.get(t, 0.0) * w for t, w in vector.items())
            score = dot / (query_norm * norm) if dot else 0.0
            scored.append((score, doc))
        # Highest score first; ties keep catalogue order (stable sort).
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return scored[:top_k]


def product_document(product):
    """One searchable document per card product."""
    text = " ".join(
        [
            product["product_name"],
            product["product_category"],
            product["rewards"],
            product["perks"],
            f"annual fee {product['annual_fee_usd']} dollars",
            f"APR {product['apr_percent']} percent",
        ]
    )
    return {"doc_id": product["product_id"], "text": text, "product": product}


def build_product_store(eligible_cards):
    """Build a store over the cards one customer is eligible for."""
    return TfidfVectorStore([product_document(card) for card in eligible_cards])


def rank_products(question, eligible_cards, top_category=None, top_k=3):
    """Rank eligible cards for a question, with a spending-category boost.

    Cards whose category matches the customer's top spending category get a
    +0.15 score boost (capped at 1.0), so the answer explains the fit in
    terms of the customer's own behaviour — the hyper-personalization the
    article describes.
    """
    if not eligible_cards:
        return []
    store = build_product_store(eligible_cards)
    results = store.search(question, top_k=len(eligible_cards))
    boosted = []
    for score, doc in results:
        product = doc["product"]
        if top_category and product["product_category"] == top_category:
            score = min(score + 0.15, 1.0)
        boosted.append((score, product))
    boosted.sort(key=lambda pair: pair[0], reverse=True)
    return boosted[:top_k]
