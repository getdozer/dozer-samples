#!/usr/bin/env bash
# Scripted demo: run the tests, then ask the chatbot the questions in
# questions.txt for two customers, and save the full transcript.
# Run from the sample directory: ./demo/run_demo.sh
# Needs the sample's requirements installed; pick the interpreter with PY:
#   PY=.venv/bin/python ./demo/run_demo.sh
set -e
cd "$(dirname "$0")/.."
PY=${PY:-python3}
{
  echo "$ ./run_tests.sh"
  "$PY" -m unittest discover -s tests 2>&1 | tail -3
  echo
  echo "$ python -m app.banking_chatbot --customer C001 --scripted demo/questions.txt"
  "$PY" -m app.banking_chatbot --customer C001 --scripted demo/questions.txt
  echo "$ python -m app.banking_chatbot --customer C011 --question \"What card should I get as a student?\""
  "$PY" -m app.banking_chatbot --customer C011 --question "What card should I get as a student?"
} | tee demo/transcript.txt
