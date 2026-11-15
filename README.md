# sandboxed-coding-agent

A small, fully logged research harness for an LLM coding agent that fixes real GitHub issues
(SWE-bench Lite) inside a sandbox, with explicit **context engineering** and **Reflexion** retries,
evaluated in three ablation arms on the same tasks and the same model. Results: [RESULTS.md](RESULTS.md).
Design rationale with citations: [DECISIONS.md](DECISIONS.md).

## Components
| File | What |
|---|---|
| `agent/sandbox.py` | bubblewrap sandbox: no network, PID/IPC/UTS namespaces, read-only system + venv, only workspace writable, private `/tmp`, no `$HOME`, scrubbed env, RLIMIT_AS/CPU/FSIZE, wall timeout |
| `agent/guardrails.py` | command allow-list + deny-list (network tools, deletes, sudo, installs, paths outside workspace, mutating git, ...); counts blocked commands |
| `agent/tools.py` | tool router: `search_code`, `read_file`, `edit_file`, `run_tests`, `run_shell`, `finish` (all execution goes guardrail -> sandbox) |
| `agent/context.py` | context manager: `full` (baseline) or `compact` (sliding window + rule-based summaries + memory retrieval + Lost-in-the-Middle ordering) |
| `agent/memory.py` | SQLite FTS5 archival memory (MemGPT-style tier) with BM25 retrieval |
| `agent/loop.py` | planner -> ReAct loop -> self-check -> Reflexion retry |
| `agent/llm.py` | free LLM clients: Pollinations (keyless, gpt-oss-20b), NVIDIA NIM free tier (nemotron-3-ultra-550b-a55b) and local Ollama |
| `eval/swebench.py` | SWE-bench Lite task materialisation and FAIL_TO_PASS/PASS_TO_PASS verification inside the sandbox |
| `eval/validate_tasks.py` | keeps only tasks whose gold patch verifies in this environment |
| `eval/run_experiment.py` | runs arms A/B/C, one raw JSON log per (arm, task) in `results/runs/` |
| `eval/aggregate.py` | builds `results/summary.json`, `results/per_task.csv` and the results table |

## Setup
```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
git clone https://github.com/sympy/sympy /workspace/cache/sympy
python -c "from datasets import load_dataset; load_dataset('princeton-nlp/SWE-bench_Lite',split='test').to_json('data/swebench_lite.jsonl')"
python -m pytest -q tests/          # sandbox, guardrail and context-manager unit tests
```
Requires Linux with `bwrap` (bubblewrap) and unprivileged user namespaces. No API key needed.
Optional local model: `--provider ollama --model <name>` (see `.env.example`).

NVIDIA NIM (free tier): `export NVIDIA_API_KEY=...` (env only, never commit), then
`.venv/bin/python eval/run_experiment.py --provider nim --model nvidia/nemotron-3-ultra-550b-a55b --arms A,B,C --n 20 --out results/runs_nim --first-from results/runs`.
Calls are paced to about 40 req/min with backoff. Aggregate with `.venv/bin/python eval/aggregate.py results/runs_nim`.

## Reproduce
```bash
python eval/validate_tasks.py                                   # -> data/validated_tasks.json
python eval/run_experiment.py --arms A,B,C --n 20               # -> results/runs/*.json (resumable)
python eval/run_experiment.py --arms A,B,C --n 20 --reverse     # optional 2nd worker from the other end
python eval/aggregate.py                                        # -> results/summary.json, per_task.csv, table
```

## Headline results (v3, see RESULTS.md)
These results use nvidia/nemotron-3-ultra-550b-a55b (NVIDIA NIM free tier) on 22 complete paired triples from a pre-registered 30-task SWE-bench Lite sympy subset.
- **Resolved:** full history 11/22 (50% [31-69%]), compaction 9/22 (41%), compaction + reflection 9/22 (41%). All exact McNemar p ≥ 0.5, so this is a null result.
- **Tokens:** compaction cuts prompt tokens per task to 0.49× [0.36, 0.68] of full history. Reflection costs 2.5× [1.4, 3.9] more than compaction alone.
- **Sensitivity:** excluding infrastructure-error runs (18 triples) gives the same conclusions.

## Earlier results (v2, see RESULTS.md)
On a pre-registered 20-task SWE-bench-Lite sympy subset, with nvidia/nemotron-3.5-lightning-30b-a3b (NVIDIA NIM free tier, $0), **N=9 complete paired triples**: resolved A 1/9, B 0/9, C 1/9 (Wilson 95% CI 2–44%, 0–30%, 2–44%); no significant difference (McNemar p=1.0). Context compaction cut prompt tokens to 0.40× [0.32–0.50] of full history. v1 (before the fixes) resolved 0 tasks.
