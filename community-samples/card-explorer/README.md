# Card Explorer

Ask the same question for two fictional customers. Avery spent most of the
sample month on travel and Blake spent most on groceries. The leading card
changes even though the question and the product catalog stay the same.

This example uses only synthetic records and fictional credit cards. The
calculation ignores fees, interest, caps and eligibility. Keep it on loopback
and use only the included fixtures. There is no user authentication.

## How it works

1. Dozer reads two CSV sources, joins profiles with purchases and groups the
   ten transactions by customer. The REST endpoint exposes three summaries.
2. A LangChain runnable sends a filtered POST to `/profiles/query`. It requires
   exactly one matching record. The query uses a single customer ID even
   though the aggregate has a composite primary key.
3. Each Qdrant point stores a fictional card and a vector of its reward rates
   for travel, grocery and dining. The query vector contains cents spent in
   the same category order. A dot product ranks the cards by simulated
   rewards. The embedded database runs in memory and needs no daemon.
4. Python recomputes the top two totals from the returned terms in integer
   arithmetic and rounds once per card to the nearest cent, with halves up.
   A purchase mix of 70,000, 4,100 and 8,900 cents against Waypoint's
   4%, 1% and 1% yields USD 29.30. Canvas at 2% yields USD 16.60.
5. A LangChain prompt gives a local LLM the question and the retrieved
   comparison facts. vLLM constrains its response to a topic. The application
   returns that fact verbatim and rejects unknown topics. The model can still
   choose the wrong topic. The printed ranking remains independently checkable.
   The application leaves the name, ID and raw transactions out of the prompt.

## Start the data service

Use Python 3.12, [Dozer 0.3.0](https://github.com/getdozer/dozer/releases/tag/v0.3.0)
and `protoc` (tested with 25.3). Put both executables on your PATH.
Run these commands from `community-samples/card-explorer` in a fresh checkout.
Use a clean environment without tracing or external API settings.

```sh
dozer --version
protoc --version
dozer --ignore-pipe run
```

Leave that process running. The config reserves 127.0.0.1 ports 58080 and
58081. In a second terminal in the same folder, confirm the three rows and
ten purchases have loaded. The health endpoint may be ready before ingestion
finishes.

```sh
curl -fsS http://127.0.0.1:58080/profiles
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python explorer.py C001 --compare-only
python explorer.py C001 --category dining --compare-only
```

| Fixture | Purchases | Sample spend | First card | Simulated reward |
| --- | ---: | ---: | --- | ---: |
| C001 | 4 | USD 830.00 | Waypoint | USD 29.30 |
| C002 | 3 | USD 464.00 | Pantry | USD 17.18 |
| C003 | 3 | USD 200.00 | Bistro | USD 6.95 |

The second command limits C001 to USD 89.00 of dining purchases. Bistro
now leads at USD 3.56. The printed purchase count always covers the full
month. A scope with no spending returns an error. Category filtering is
explicit through the flag, so a question cannot silently change the scope.

## Ask questions

The comparison above works on CPU without downloading a model. For the
chat step, start a separate vLLM environment on a supported machine with
a free GPU. This example was tested with vLLM 0.36.0 and an RTX 4090.
The first run downloads the public model. Keep the server on loopback.

```sh
vllm serve Qwen/Qwen2.5-0.5B-Instruct \
  --revision 7ae557604adf67be50417f59c2c2f167def9a775 \
  --host 127.0.0.1 --port 8000 --max-model-len 4096 \
  --dtype half --gpu-memory-utilization 0.6 --enforce-eager --load-format safetensors
```

In the Python client environment run the following commands. The client
uses a placeholder for the local OpenAI-compatible endpoint. No cloud key is
required. If the model runs on a separate trusted host, first forward its
loopback endpoint to local port 8000 using your existing secure connection.

```sh
python explorer.py C001 'How do the rates compare?'
python explorer.py C002 'How do the rates compare?'
python explorer.py C003 'How big is the rewards gap?'
python explorer.py C001 'How do the rates compare?' --category dining
python explorer.py C001 --chat
```

For C003 the difference between Bistro and Canvas is USD 2.95. In chat
mode try `Where did I spend the most?` and `How far apart are the rewards?`.
Follow-ups use the same summary and ranked products. Press Enter on a blank
line to exit. Start another invocation to retrieve a fresh summary or change
customers. Stop the local services with Ctrl+C when done.

## Verify

```sh
python -m unittest -v
DOZER_LIVE=1 python -m unittest -v
```

The first run uses embedded Qdrant and stubs the HTTP and model boundaries.
The second also checks the live Dozer API for all three fixtures and a missing
customer. Neither test command needs the model. Use the four single-question
commands above to exercise real inference.

Distributed under the [MIT license](LICENSE).
