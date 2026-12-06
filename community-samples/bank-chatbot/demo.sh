#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
printf '\nSynthetic bank example: real Dozer, Qdrant, LangChain and local Qwen\n'
printf 'All customer and product data is synthetic. No paid APIs.\n\n'
python3 verify_dozer.py
sleep 2
printf '\nADA: zero-fee travel card, actual model selection + verified facts\n'
python3 chatbot.py --customer 1 --question 'Which zero annual fee card is relevant for travel?' --max-fee 0
sleep 3
printf '\nLIN: zero-fee grocery card, isolated customer context\n'
python3 chatbot.py --customer 2 --question 'Which zero annual fee card is relevant for grocery spending?' --max-fee 0
sleep 3
printf '\nAdding a real synthetic CSV event to the running Dozer source...\n'
python3 verify_live_update.py
printf '\nDemo completed. Model selects IDs; program renders verified facts.\n'
sleep 4
