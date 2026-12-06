# Synthetic bank chatbot

This sample uses actual Dozer 0.1.35 to join the customer and transaction CSV
datasets. The data and card products are entirely synthetic, not financial advice.

## Runtime prerequisites

Linux x86_64, the official Dozer 0.1.35 release, Python 3.11+, `protoc`, and
standard protobuf headers are required. On Debian/Ubuntu install
`protobuf-compiler libprotobuf-dev` and set `PROTOC_INCLUDE=/usr/include`.

From this directory run `dozer --ignore-pipe -c dozer-config.yaml`.
In another terminal run `python verify_dozer.py`: Ada must total 340, Lin 50.
The aggregate endpoint uses both grouped columns as its primary key.

## Retrieval and generation

Create an isolated Python environment and install `requirements.txt`.
Run `python -m unittest -v test_chatbot.py`.

With Dozer running:

```sh
python chatbot.py --customer 1 --question "travel purchase rewards" --max-fee 0 --context-only
```

The real embedded Qdrant store searches local lexical hashing vectors and applies
the annual-fee filter before returning products. These are not semantic model
embeddings. No hosted vector service, embedding key or paid API is required.

For generation, separately install a local Ollama server and pull `qwen2.5:0.5b`,
then omit `--context-only`. LangChain's prompt/model chain calls only the loopback
Ollama endpoint. Model downloads require disk/network capacity, not paid tokens.
Do not send real customer data. The CLI rejects non-loopback endpoint URLs.

## Evidence and remaining work

Actual Linux Dozer 0.1.35 profile assertions passed in run47521596617.
Run47604727677 additionally passed four retrieval/filter/URL tests and executed
the actual Dozer -> embedded Qdrant -> LangChain -> Ollama 0.13.2 chain with
Qwen2.5:0.5b on a disposable Linux runner. The observed answer was only
`Travel Zero`: successful inference is not evidence of a sufficiently grounded
explanation. No mock Dozer or model response was used.

Run47607128063 passed six tests and actual structured local-model selections:
Ada/travel selected Travel Zero, Lin/groceries selected Grocery Zero. The model
returns only a validated product ID; displayed customer, spending, product terms
and annual fee are copied deterministically from the current Dozer/catalogue
facts, not model-authored explanations. An unknown/unretrieved ID fails closed.
This does not establish suitability, eligibility or a real product recommendation.

The same run added a new synthetic transaction CSV and observed Dozer update
Ada's aggregate from 340 to 346 while Lin stayed at 50. `verify_live_update.py`
is for disposable clean checkouts only; it intentionally leaves its synthetic
event in place. Re-running it against the same directory is rejected.

An actual 26.9-second terminal recording is available in the contributor fork:
[demo video](https://github.com/Aming9303/dozer-samples/blob/evidence/bank-chatbot-1690/evidence/bank-chatbot-1690.mp4).
[Run47609779409](https://github.com/Aming9303/dozer-samples/actions/runs/47609779409)
passed six tests and recorded both actual local-model selections and the live
CSV update on a disposable Linux virtual display. No user desktop was captured.
With Dozer and Ollama running in a clean checkout, `bash demo.sh` reproduces the
sequence; it adds a synthetic transaction and must not be repeated in place.

Python 3.11 is selected because the runner's default Python could
not install the selected scikit-learn release. Direct dependencies are pinned;
the Ollama model tag is not yet a content-pinned model lock.
