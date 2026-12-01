# A local assistant for comparing fictional credit cards

An invented bank has a customer preferences file and a stream of purchase and refund records. Dozer joins them and publishes each customer's net spend by category. A LangChain prompt uses those results and a locally queried Qdrant product catalogue to answer questions about the sample cards. The example runs on loopback with no cloud account.

## Run the example

1. Install Dozer **0.1.35**, the release used for the REST endpoint examples, and make `protoc` available on your path. From this directory run `dozer --ignore-pipe`. The REST API listens on port 7812. The Linux release needs its OpenSSL 1.1 runtime. [Dozer 0.1.35 release](https://github.com/getdozer/dozer/releases/tag/v0.1.35)
2. In another terminal, start a local llama.cpp server. This sample was exercised with Qwen2.5-0.5B-Instruct Q4_K_M and llama.cpp build 12900. Download the GGUF file once and start the server with the command below. [Qwen model card and weights](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) · [llama.cpp](https://github.com/ggml-org/llama.cpp)
3. In a Python 3.12 virtual environment, run `python -m pip install -r requirements.txt`. Run the assistant with one of the sample IDs.

```sh
llama-server -m /path/to/qwen2.5-0.5b-instruct-q4_k_m.gguf --alias sample-local --host 127.0.0.1 --port 7814 -c 2048
```

```sh
python assistant.py C001 "Which card fits my grocery purchases?"
python assistant.py C002 "What does the annual fee mean for my travel spending?"
python assistant.py C003
```

C001 has a zero-dollar annual fee cap. The $12 grocery refund leaves $134 in groceries and $50 in transit. The Market Card earns $5.86 on those transactions and the Metro Card earns $3.34. C002 allows a $95 annual fee. Journey earns $63.20 on the observed purchases before its annual fee. C003 has preferences and no transactions. The app shows eligible options and makes no claim about spending that hasn't occurred.

## Follow a transaction through the system

Inspect the filtered Dozer output with a POST to `/spending/query`.

```sh
curl -s -H 'Content-Type: application/json' \
  -d '{"$filter":{"customer_id":{"$eq":"C001"}}}' \
  http://127.0.0.1:7812/spending/query
```

Write a new CSV containing the header from `data/transactions/transactions.csv` and the row `T900,C001,groceries,600`. Place the finished file in that directory under a new name. The streaming aggregate for C001's groceries moves from 13,400 to 14,000 cents. C002's totals stay the same. Run the assistant again to see the updated amounts.

## How an answer is produced

The two Dozer endpoints accept a customer filter. The application also checks every returned record against that ID. Qdrant searches descriptions and reward categories using deterministic term vectors, and applies the customer's fee cap as a payload filter. The application computes rewards for the sample period from integer cents and sorts the eligible products by those rewards, breaking ties by relevance. LangChain passes only the qualifying comparison facts to the local language model. Constrained JSON decoding lets the model choose which facts best answer the question, while product terms and money amounts come directly from the catalogue and Dozer results.

The sample's IDs, purchases and products are fictitious. Its APIs are for a single-machine demonstration.
