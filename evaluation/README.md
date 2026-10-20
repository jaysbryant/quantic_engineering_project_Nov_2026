# RAG Evaluation Harness

Run from the repo root: `python -m evaluation.harness`

**Requirements:** `pip install -r rag/requirements.txt -r evaluation/requirements.txt` (the harness
imports `rag.retrieve`, so the `rag` package must be importable -- run from the repo root, or
ensure it is on `PYTHONPATH`). Set `ANTHROPIC_API_KEY` in the environment to enable LLM-judge
scoring (model `claude-sonnet-4-5`); if it is not set, the harness skips judging gracefully and
still reports retrieval/latency/k-ablation metrics.

**What it measures:** for every item in `gold_qa.json` (straightforward, multi_document,
tool_requiring, ambiguous, and out_of_scope questions), it calls `rag.retrieve.retrieve()`,
times retrieval latency, and (when an API key is available) uses the Anthropic API as an LLM
judge to score groundedness (does the retrieved context support the gold answer?) and citation
accuracy (do the retrieved citations match the gold sources?). It also runs a retrieval ablation
across `k = 3, 5, 8`, reporting hit-rate and citation/doc-id overlap per k. A human-readable
report prints to stdout; raw numbers are written to `evaluation/results.json`.

Note: this harness evaluates the retrieval layer only. Full end-to-end agent behavior (tool
calling, confirmation gates, decline/deflect phrasing for out-of-scope questions) is the agent
layer's responsibility and is out of scope for this module (see `agent_layer_interface_spec.md`).
