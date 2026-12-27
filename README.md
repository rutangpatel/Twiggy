# twiggy-genie

<!-- EVAL RESULTS: written by backend/evals.py, do not edit below -->

## Eval results

25 sample requests, run on 2026-12-27.
Main model: `liquid/lfm-3-1.7b:free`. Used only when it fails: `nvidia/nemotron-3.5-super-vl:free, openai/gpt-oss-120b`.
Run them yourself with `uv run python evals.py` in `backend/`.

| Measure | Result |
|---|---|
| Task success | 25 of 25 (100%) |
| Constraint violations | 0 |
| Average tool calls per request | 5.0 |
| Average time per reply | 20.2 s (slowest 49.1 s) |
| Tokens | 1,173,241 in, 109,404 out |
| Highest possible cost | $0.145 in total, $0.0058 per request |

The main model is free. This cost is what it would be if the paid backup answered everything.
Times include waiting when a model is busy.
