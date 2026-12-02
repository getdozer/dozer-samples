#!/usr/bin/env bash
# Run the sample's test suite (stdlib unittest, no extra test runner needed).
# Run from the sample directory: ./run_tests.sh
# The LangChain tests are skipped automatically if langchain-core is not
# installed; install requirements first for the full suite:
#   python -m venv .venv && .venv/bin/pip install -r requirements.txt
set -e
cd "$(dirname "$0")"
python3 -m unittest discover -s tests -v
