# Demo video script — LLM Banking Chatbot (Dozer + LangChain)

Target length: ~30 seconds. Recorded with `./demo/run_demo.sh`
(scripted terminal session), rendered to `demo/demo.mp4` by
`demo/render_video.py`. No voice-over; on-screen text carries it.

## Shot list

| # | Time | On screen | Narration / text |
| --- | --- | --- | --- |
| 1 | 0:00-0:05 | Title card | "LLM Banking Chatbot — Dozer + LLM + Vector DB + LangChain" |
| 2 | 0:05-0:11 | `./run_tests.sh` + first Q&A | "39 tests, all passing" — Amara (C001): best travel card → Aero Miles Platinum |
| 3 | 0:11-0:17 | Chatbot Q&A, Amara (C001) | Student card + groceries cashback questions, ranked from her profile |
| 4 | 0:17-0:23 | Chatbot Q&A, Kira (C011) | "What card should I get as a student?" → Student Start, the only card she is eligible for |
| 5 | 0:23-0:28 | End card | "Offline mode: no API key. --openai uses ChatOpenAI. Repo: getdozer/dozer-samples, usecases/llm-banking-chatbot" |

## How to re-record

```bash
./demo/run_demo.sh        # regenerates demo/transcript.txt
python demo/render_video.py   # regenerates demo/demo.mp4
```

The transcript is the source of truth; the video is rendered from it, so
re-running those two commands reproduces the video exactly.
