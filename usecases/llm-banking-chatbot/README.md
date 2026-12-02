# LLM Banking Chatbot — Dozer + LLM + Vector DB + LangChain

A complete working sample for [getdozer/dozer#1690](https://github.com/getdozer/dozer/issues/1690)
(Algora $250 bounty): a banking chatbot that hyper-personalizes credit-card
recommendations with Dozer, a vector database, and LangChain.

Dozer ingests three local CSV datasets — customer profiles, transactions,
and credit-card products — joins and aggregates them with streaming SQL,
and exposes the results as low-latency REST/gRPC APIs. The Python app reads
those APIs, retrieves the most relevant cards with a local TF-IDF vector
store, and answers questions with a LangChain chain. **No API key is
required**: offline mode runs everything locally with deterministic,
reproducible answers. With `OPENAI_API_KEY` set, `--openai` swaps the
offline responder for `ChatOpenAI` — same chain, same retrieval.

```
┌──────────────┐   streaming SQL    ┌──────────────────┐
│ CSV datasets │ ─────────────────▶ │ Dozer REST / gRPC│
│ customers /  │  profiles, spend,  │ /customers/*     │
│ transactions │  eligible cards    │ /cards/*         │
│ card products│                    └──────┬───────────┘
└──────────────┘                           │ REST
                                           ▼
                              ┌────────────────────────┐
                              │ Python app             │
                              │ TF-IDF vector store ──▶│ ranked cards
                              │ LangChain chain ───────▶│ answer
                              │ (offline or ChatOpenAI)│
                              └────────────────────────┘
```

## What the sample demonstrates

| Piece of the issue | Where it lives |
| --- | --- |
| Dozer sources from multiple datasets | `dozer-config.yaml` — one `!LocalStorage` connection, three `!CSV` tables |
| Unified customer profile (the article's "single customer view") | SQL view `customer_profiles` (customers ⨝ transactions, with spend aggregates) |
| Spend behaviour per customer | SQL view `category_spending` (spend per customer/category) |
| Only recommend cards the customer can get | SQL view `eligible_cards` (credit score ≥ card minimum) |
| Vector-DB retrieval over the catalogue | `app/vector_store.py` — TF-IDF + cosine similarity, stdlib only |
| LangChain integration | `app/langchain_chain.py` — `ChatPromptTemplate \| LLM \| StrOutputParser`, plus a `TfidfRetriever` (`BaseRetriever`) |
| Chatbot that answers with profile context | `app/banking_chatbot.py` — CLI, `--offline` / `--dozer` / `--openai` / `--interactive` / `--scripted` |
| Works with no API key | offline mode everywhere; OpenAI is opt-in |

## Datasets (fictional, in `data/`)

| File | Rows | Contents |
| --- | --- | --- |
| `data/customers/customers.csv` | 12 | id, name, age, city, income band, credit score, segment, member since |
| `data/transactions/transactions.csv` | 51 | id, customer, merchant category, amount (USD), date, channel |
| `data/card_products/card_products.csv` | 8 | id, name, annual fee, APR, rewards, category, min credit score, perks |

Customers cover six segments (`frequent-traveller`, `family`, `student`,
`young-professional`, `small-business`) and credit scores from 612 to 834,
so eligibility actually matters: e.g. Kira (C011, score 612) is only
eligible for `Student Start`, while Liam (C012, score 834) is eligible for
all eight cards.

## Quickstart

### 1. Serve the APIs with Dozer

Install Dozer (see [installation](https://getdozer.io/docs/installation)),
then from this directory:

```bash
dozer build -c ./dozer-config.yaml
dozer run --ignore-pipe -c ./dozer-config.yaml
```

(`dozer` with no subcommand does not work in v0.4.0; `--ignore-pipe`
keeps Dozer from waiting on stdin when run from a script.)

> **Live status (verified 2026-12-02 against Dozer v0.4.0):** `dozer
> build` validates this config and `dozer run` executes the whole
> pipeline live (CSV ingest → 3 SQL views → sinks) with no errors, and
> the SQL results match the offline fixture row-for-row (see
> `dev/sql_replay_check.py` in the PR notes). **But the v0.4.0
> open-source binary does NOT serve the REST/gRPC API** — the API
> server was removed from the OSS binary, so `dozer run` on its own
> listens on no port. The paths below are the auto-exposed
> `/<table_name>` paths a Dozer deployment with the API component (e.g.
> Dozer Cloud) serves; the chatbot's `--dozer` mode needs such a
> deployment. Offline mode (`--offline`, the default) works fully
> without Dozer.

Query an endpoint, e.g.:

```bash
curl -X POST http://localhost:8080/customer_profiles/query \
  --header 'Content-Type: application/json' --data-raw '{}'

curl -X POST http://localhost:8080/eligible_cards/query \
  --header 'Content-Type: application/json' \
  --data-raw '{"$filter": {"customer_id": {"$eq": "C001"}}}'
```

Endpoints (auto-exposed at `/<table_name>` in Dozer >= 0.4):

| Endpoint | Path | Primary key |
| --- | --- | --- |
| `customer_profiles` | `/customer_profiles` | `customer_id` |
| `category_spending` | `/category_spending` | `customer_id`, `merchant_category` |
| `card_products` | `/card_products` | `product_id` |
| `eligible_cards` | `/eligible_cards` | `customer_id`, `product_id` |

### 2. Ask the chatbot (no Dozer needed)

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt

# One question (offline mode: CSV fixtures, no key, no Dozer)
.venv/bin/python -m app.banking_chatbot --customer C001 \
  --question "What is the best travel card for me?"

# Interactive mode
.venv/bin/python -m app.banking_chatbot --customer C001 --interactive

# Against the live Dozer API instead of the fixtures
.venv/bin/python -m app.banking_chatbot --customer C001 --dozer \
  --question "What is the best travel card for me?"

# With a real LLM (requires OPENAI_API_KEY)
OPENAI_API_KEY=sk-... .venv/bin/python -m app.banking_chatbot --customer C001 \
  --openai --question "What is the best travel card for me?"
```

Example answer (offline mode, Amara Chen — frequent traveller, top
spending category travel, $1,200.75 lifetime spend):

```
Hi Amara Chen! Based on your profile, here is my recommendation.

Top pick: Aero Miles Platinum — 3x miles on travel. It costs $95 per year
at 18.9% APR, and it fits because your top spending category is travel.
Perks: Free airport lounge access; No foreign transaction fees.

Other good fits:
- Cashback Everyday (cashback): 2% cashback on everything, $0 per year, 21.9% APR.
- Dine Rewards (dining): 4% cashback on dining, $0 per year, 19.9% APR.
```

### 3. Run the tests

```bash
./run_tests.sh
# or: python -m unittest discover -s tests -v
```

39 tests, stdlib `unittest` (no pytest needed). The LangChain tests are
skipped automatically when `langchain-core` is not installed. Coverage:
CSV integrity and hand-computed aggregates, `dozer-config.yaml` structure
(YAML parses; sources/sinks/SQL agree; client paths match the
auto-exposed `/<table_name>` API paths), TF-IDF ranking, and offline
chatbot answers — including the guarantee that the chatbot never names a
card the customer is not eligible for.

### 4. Watch / re-run the demo

```bash
./demo/run_demo.sh        # scripted Q&A, saves demo/transcript.txt
```

`demo/demo_script.md` is the shot-by-shot script used for the demo video
(see `demo/` for the recording). To re-render the video from the
transcript: `python demo/render_video.py` (needs Pillow + ffmpeg).

## How the RAG works

1. **Dozer** builds the facts: the unified profile, spend by category, and
   the eligible-cards list. The chatbot never sees a card the customer
   cannot get.
2. **Retrieval** (`app/vector_store.py`): the eligible cards become TF-IDF
   documents (name, category, rewards, perks, fee, APR). The question is
   scored against them with cosine similarity. Cards whose category matches
   the customer's top spending category get a +0.15 boost, so the ranking
   reflects the customer's own behaviour.
3. **Generation** (`app/langchain_chain.py`): a LangChain chain
   (`ChatPromptTemplate | LLM | StrOutputParser`) receives the profile +
   ranked cards as context. The system prompt forbids inventing products.
   Without a key the LLM is a deterministic template responder wrapped as a
   `RunnableLambda`; with `--openai` it is `ChatOpenAI(model="gpt-4o-mini")`.
   `TfidfRetriever` also exposes the store as a LangChain `BaseRetriever`,
   so the retrieval step can be reused in any LangChain retrieval chain.

## Files

```
usecases/llm-banking-chatbot/
├── README.md                  This file
├── dozer-config.yaml          Dozer: 3 CSV sources, 3 SQL views, 4 auto-exposed API paths
├── data/
│   ├── customers/customers.csv
│   ├── transactions/transactions.csv
│   └── card_products/card_products.csv
├── app/
│   ├── dozer_client.py        Dozer REST client + offline fixture (same views)
│   ├── vector_store.py        Stdlib TF-IDF retrieval + eligibility-aware ranking
│   ├── langchain_chain.py     LangChain chain, offline LLM, TfidfRetriever
│   └── banking_chatbot.py     CLI (--offline / --dozer / --openai / --interactive)
├── tests/                     39 unittest tests (fixtures, config, retrieval, chatbot)
├── demo/
│   ├── questions.txt          Scripted demo questions
│   ├── run_demo.sh            Runs the scripted demo, saves transcript.txt
│   ├── demo_script.md         Shot-by-shot demo video script
│   └── render_video.py        Renders transcript.txt to demo.mp4 (Pillow + ffmpeg)
├── requirements.txt
└── run_tests.sh
```

## Known limitations

* The original article (`getdozer.io/blog/llm-chatbot`) returns 404, so the
  sample is built from the issue text and the repo's own conventions
  (`usecases/<name>/` with `dozer-config.yaml` + README), not from the
  article.
* The TF-IDF store is a local, keyless stand-in for a vector database
  (pgvector/Qdrant). Swapping in dense embeddings only requires replacing
  `TfidfVectorStore` behind the same `search` interface.
* The Dozer config follows the format used by the other samples in this
  repo (LocalStorage `!CSV` + `sql: ... INTO ...`) but is updated for
  Dozer v0.4.0: the old top-level `endpoints:` section was removed in
  0.4 (caches are auto-exposed at `/<table_name>`), `dozer build`
  requires at least one sink (three no-op Dummy sinks, one per SQL
  view), and the SQL is written around v0.4.0's limits — no statement
  may reference an earlier statement's `INTO` table, and JOIN ON only
  allows `=`/`AND` (the eligibility range test lives in WHERE). It is
  validated structurally by `tests/test_config.py` and was verified
  live with Dozer v0.4.0 (see §1): `dozer build` + `dozer run` pass,
  and the SQL results match the offline fixture exactly.
