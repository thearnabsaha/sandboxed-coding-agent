# Design decisions log

Each entry: **choice**, why, alternatives considered, trade-off.

## D1. Model / provider: `qwen2.5-coder:3b-instruct` (Q4_K_M GGUF) served locally by Ollama on CPU
- **Why:** hard constraint of free resources only. No Groq/Gemini/OpenAI key existed in the box env or `~/.config`, so a local model was the only free option that needs no key.
- **How obtained:** `ollama pull` failed (registry blob redirect to an R2 host blocked by the box egress proxy), so the official GGUF `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` (`qwen2.5-coder-3b-instruct-q4_k_m.gguf`) was downloaded from Hugging Face and imported with `ollama create` (see `Modelfile`).
- **Alternatives:** 7B coder (better, but the box has ~15 GB RAM shared with other agents and only 8 vCPUs; too slow / OOM risk), 1.5B (faster, weaker), Groq/Gemini free tier (much stronger models but needs a key from the user).
- **Trade-off:** a 3B model is far below the models used in published SWE-bench results; absolute resolve rates will be very low. The experiment is about *relative* effects of context engineering on the same weak model, and token cost.

## D2. Sandbox: bubblewrap (bwrap) + rlimits, not Docker
- **Why:** Docker is not installed on the box and there is no daemon; bwrap is present and works unprivileged.
- **Achieved:** no network (net namespace), PID/IPC/UTS namespaces, read-only system dirs and venv ("read-only base image"), only the task workspace writable, private tmpfs `/tmp`, `$HOME` not mounted, scrubbed env, RLIMIT_AS / RLIMIT_CPU / RLIMIT_FSIZE, wall-clock timeout with process-group kill. Verified by `tests/test_sandbox.py`.
- **Not achieved / limits:** no seccomp filter, no cgroup (memory limit is address-space based, which is coarser than cgroup RSS limits), no per-sandbox process-count limit (RLIMIT_NPROC is host-wide per uid on this shared box), same kernel as host (namespace escape bugs would apply). Docker/gVisor/Firecracker would be stronger.
- **Alternatives:** Docker (unavailable), nsjail/firejail (not installed), plain subprocess + rlimits (no network or FS isolation).

## D3. Guardrails: allow-list of executables + deny-list of dangerous patterns, applied before the sandbox
- **Why:** defence in depth: the sandbox contains damage, the guardrail refuses obviously unsafe intent (network tools, package installs, deletes, privilege, paths outside the workspace, mutating git) and gives the model an explicit error message so it can re-plan. Blocked commands are counted per run as a metric.
- **Trade-off:** regex guardrails are bypassable by a determined adversary and can have false positives (e.g. `sed -i` is blocked to force use of the `edit_file` tool). That is why it is layered on top of the sandbox, not instead of it.

## D1-revised. Model / provider actually used: `gpt-oss-20b` via Pollinations anonymous free tier
- **What happened:** the local Ollama `qwen2.5-coder:3b` (D1) was installed and works, but the box is shared with other agents running their own llama.cpp servers (load average 17-35 on 8 vCPUs). Measured throughput: ~5 prompt tok/s, 0.2 gen tok/s (330-token prompt took 56-91 s). A SWE-bench run of 60 trajectories x ~20 calls x ~3-10k tokens would take weeks.
- **Chosen instead:** `https://text.pollinations.ai/openai` (alias `openai`), a free, **keyless** OpenAI-compatible endpoint; it currently serves the open-weights `gpt-oss-20b` (the `model` field of every response is logged as `served_model`). No API key, no cost.
- **Trade-offs / honesty notes:** (1) third-party hosted, so exact sampling settings are not under our control; we pass `seed=0` but determinism is not guaranteed; (2) the provider prepends its own system prompt, so reported `prompt_tokens` include a constant overhead of roughly 300 tokens per call (measured: a 2-word message reports 310 prompt tokens); we also log `prompt_chars` of our own messages; (3) the model sometimes emits native `tool_calls` instead of text; the client normalises them into the harness's JSON action format; (4) the same model is used for all three arms, so the comparison is fair, but the absolute numbers are not comparable with leaderboard entries.
- **Rejected:** Groq/Gemini free tiers (need a user API key, none on box), local 3B (too slow on shared CPU; still supported via `--provider ollama`).

## D4. Harness: plain Python loop, not LangGraph
- **Why:** fewer dependencies, every token and every tool call is visible and logged; LangGraph adds state-graph abstractions that do not change the experiment.
- **Structure:** planner call -> ReAct loop (Yao et al. 2022, *ReAct*) with one JSON action per turn -> tool router -> (arm C only) Reflexion retry (Shinn et al. 2023, *Reflexion*).
- **Trade-off:** no built-in checkpointing/visualisation; resumability is implemented by writing one JSON per (arm, task) and skipping existing files.

## D5. Context engineering (arms B, C)
- Sliding working window of the last 3 steps verbatim; observations in the window truncated to 4,000 chars (head+tail).
- Older steps replaced by **rule-based extractive** one-line summaries (tool, args, first line of output, size). *Rejected:* LLM summarisation - doubles the number of calls on a rate-limited free tier, and adds a source of hallucination; rule-based is deterministic and free.
- All raw observations archived in **SQLite FTS5** (BM25) and the top-2 relevant past observations re-injected every turn, queried by the last two actions: MemGPT-style main-context/archival tiering (Packer et al. 2023, *MemGPT*). *Rejected:* vector DB/embeddings - needs an embedding model (extra calls or local CPU); BM25 over code identifiers works well for symbol names.
- Ordering per *Lost in the Middle* (Liu et al. 2023): task + plan + reflections at the start, compacted summaries and retrieved memory in the middle, most recent steps and a restated task reminder at the end.

## D6. Reflexion signal (arm C) uses only agent-visible information
- After an attempt, a self-check runs: non-empty diff, package still imports, existing tests of the modified modules (`<pkg>/tests/test_<module>.py` at the base commit) pass. On failure the LLM writes a <=4-sentence reflection and one more attempt runs (max 2 attempts), keeping the edits.
- **Why:** using the hidden SWE-bench FAIL_TO_PASS tests for reflection would leak the evaluation oracle.
- **Trade-off:** a weak signal (existing tests usually pass even if the issue is not fixed); arm C also gets up to 2x the step budget, so it is "compaction + reflection + more compute", reported as such.

## D7. Evaluation set: SWE-bench Lite (Jimenez et al. 2024), sympy subset, N=20
- Full SWE-bench requires per-repo Docker images (~100+ GB, Docker unavailable). sympy is pure Python and testable in one venv. All 77 SWE-bench Lite sympy tasks were checked: a task is kept only if its FAIL_TO_PASS tests fail at base+test_patch and pass with the gold patch in our Python 3.13 sandbox -> 51/77 valid (`data/validated_tasks.json`; older sympy versions fail on py3.13). 20 were drawn with `random.Random(0).sample`.
- Resolution = official criterion: all FAIL_TO_PASS pass and all PASS_TO_PASS pass after applying the hidden test patch, run in the sandbox (`eval/swebench.py`). Tests are run with pytest node ids rather than sympy's `bin/test` (deviation from the official harness).
- **Trade-off:** single repository => results do not generalise across SWE-bench; N=20 is small (one task = 5 percentage points).

## D8. Metrics
- Resolve rate; provider-reported prompt/completion tokens per task (sum over all calls, including planner/reflection); peak prompt size; LLM calls; wall time; cost (USD 0, free tier); guardrail-blocked commands per arm.


## D9 - NVIDIA NIM larger model (2026-11-02)
- **Model:** nvidia/nemotron-3-ultra-550b-a55b (free tier at integrate.api.nvidia.com), temperature 0 and seed 0. It was chosen because it was the largest of the free usable models.
- **Key handling:** the key is read from env NVIDIA_API_KEY only and is never logged or committed.
- **Rate limit:** calls are paced at about 1.6 s per worker with backoff, to stay under the ~40 req/min limit.
- **Tasks:** first-from results/runs, so the tasks match the gpt-oss run.
- **gpt-oss run stopped early** at 19/60 runs (5 paired triples) to free time for the NIM rerun.
- **Statistics:** Wilson 95% CIs for resolve rates, and paired bootstrap over prompt-token ratios. Wilson (1927) and Efron (1979) are cited for these methods.

## D10 - Why v1 resolved 0 tasks: diagnosis and v2 fixes (2026-11-02)
I diagnosed this by reading the v1 trajectories in results/runs* (gpt-oss-20b and nemotron-3-ultra) and by end-to-end harness checks. These root causes were found and fixed:

1. **No attempt ever finished.** Every v1 attempt ended in `max_steps` (37) or `llm_error` (4); 0 finished.
   - Agents spent the 20-step budget reading 60-100-line windows.
   - Only 9 edit_file calls happened across all v1 runs, and 4 of them failed on exact-match.
   - Fix:
     - Raised the budget to 40 steps and ctx_limit to 64k.
     - read_file now returns 200 lines by default (300 max).
     - The system prompt now gives an explicit locate → reproduce → edit → verify → finish workflow.
     - A nudge at half budget fires if no edit has been made.
2. **The edit tool was fragile.** Exact-match `old` text often failed on indentation or copied line numbers.
   - Fix: copied "N: " prefixes are stripped, and a unique whitespace-tolerant match is accepted.
   - A new `replace_lines` tool replaces a line range.
   - Edit observations now show the resulting git diff.
3. **The guardrail over-blocked.** v1 split the command on `| ; &&` before shlex, so quoted regex alternations (`'a|b'`) and multi-line `python -c "..."` were blocked as "unparseable".
   - Replaying all 94 v1 blocks through the v2 guardrail: 84 were false positives. Only 10 remain blocked, all `cd /home/user ...` (outside the workspace, correctly blocked).
   - Fix: the whole command is now lexed in a quote-aware way, and segments are split only on unquoted operators. `which`, `xargs` (the inner command is checked) and `/dev/null` are now allowed.
   - Tests cover both directions: the real v1 false positives now pass, and dangerous commands (`; rm -rf`, `| sh`, `xargs rm`, `os.system`, `python -m http.server`, ...) are still blocked.
4. **Harness bug: env-broken PASS_TO_PASS.** v1 validation only checked FAIL_TO_PASS.
   - Under Python 3.13, 4 of the 51 valid tasks have P2P tests that fail even with the gold patch. Examples: test_latex_Float in 15609; test_integral and test_double_integral in 23262.
   - Those tasks were unresolvable by any agent.
   - Fix: `eval/p2p_baseline.py` records the gold-failing P2P tests per task in data/p2p_env_broken.json. evaluate() ignores exactly those tests; the v1 rule is still reported as `resolved_v1_rule`.
   - End-to-end sanity through the same path as agent runs (materialise → working-tree edit → recorded `git diff` → re-apply on a fresh checkout → evaluate): gold patch resolved 20/20 and empty patch 0/20 (results/sanity_e2e_v2.json).
5. **Task difficulty.** The v2 subset was pre-registered before any v2 agent run (eval/subset.py):
   - Validated tasks whose gold patch touches exactly 1 file and changes ≤6 lines (24 tasks qualify); 20 were sampled with random.Random(0).
   - The gold patch is used only as size metadata. Neither the gold patch nor the FAIL_TO_PASS tests are ever shown to the agent; the agent sees only the problem statement.
6. **NIM client fixes:**
   - The client now logs retries (never the key).
   - It falls back to `reasoning_content` when `content` is empty (reasoning models).
   - It merges consecutive same-role turns and patches empty contents, because Mistral returned HTTP 400.
   - It surfaces 4xx bodies in errors.
   - nemotron-3-ultra hit sustained HTTP 429 on the free tier; see RESULTS.md for what that did to N.
7. The run directory now includes the output dir name, so concurrent experiments cannot collide.

## D11 — Action-parser fix (found during v2, 2026-11-02)
The first v2 lightning run (15346, arm A) hit max_steps with 40 LLM calls but only 1 tool call: the model printed
several JSON actions per reply and the greedy `\{.*\}` regex in `parse_action` then failed to decode anything.
Fix: `json.JSONDecoder.raw_decode` from each `{`, take the first object with a `"tool"` key (+ unit test).
This bug likely also contributed to v1's max_steps failures (cf. ReAct, Yao et al. 2023: action-format robustness).
The aborted run is kept in results/aborted_v2_parsebug/ and is excluded from v2 numbers; all v2 runs restarted.
Model availability: nemotron-3-ultra-550b returned HTTP 429 on every call on the free tier, so the v2 primary model
is nvidia/nemotron-3.5-lightning-30b-a3b (NVIDIA NIM); mistral-large-4 runs best-effort with one worker.

## D12: v2 run outcome
Deadline-bounded: N=9 complete triples on nemotron-3.5-lightning. Ultra was dropped (persistent 429s); mistral-large-4 is best-effort (2 runs, excluded). Only complete paired triples are analysed. Incomplete runs stay in results/runs_v2_* for transparency. Tests: exact McNemar for resolve rates; paired bootstrap for token ratios (Efron & Tibshirani 1993); Wilson intervals (Wilson 1927).

## D13: v3 pre-registered task list (committed before any v3 run)
Rule (eval/subset_v3.py): every validated sympy task in SWE-bench Lite, ids sorted, then 30 sampled with random.Random(2026) → data/v3_task_list.json.
There is no difficulty filter, and I did not extend to other repos, because their environments cost more to validate. Env-broken P2P tests are excluded exactly as in v2 (data/p2p_env_broken.json).
Only complete A/B/C triples are analysed. Deadline: 06:30 IST 2026-11-03.

## D14: v3 model choice and harness changes (before the freeze)
Availability probe on 2026-11-03 at ~00:15 IST: 2 tiny calls each (all HTTP 200), then 4 calls with a 4k-token prompt each.
- nemotron-3-ultra-550b-a55b: 6.6–28 s per call, 4/4 OK.
- mistral-large-4: 106–109 s per call, 2/4 timed out at 180 s.
- lightning: 1–3 s per call.
Ultra is now available again and is the strongest candidate, so **v3 uses nvidia/nemotron-3-ultra-550b-a55b**, with no model switch mid-run. A 4-call agent smoke test (excluded from results) ran at ~4 s per act step.
Harness changes since v2:
(1) A global cross-process rate limiter (fcntl timestamp file) allows at most one NIM request start every 3.2 s across all workers (≤18.75 req/min, retries included), because the RAG bot shares the limit. Unit test added.
(2) Ultra max_tokens raised to 2048 (the probe truncated at 1024).
(3) `--subset v3` reads data/v3_task_list.json.
Prompts, tools, step budget (40) and context settings are the same as v2. The harness is frozen at tag `harness-v3-frozen` (commit e5ae7fd); nothing changes after it.

## D15: v3 infrastructure incident (01:37 IST)
The box environment reset and deleted the project's .venv (it is gitignored), which killed all 5 workers. 9 runs had finished; the runs in flight were lost.
I recreated .venv from the same requirements.txt on the same Python 3.13.5; tests pass 17/17. The workers were restarted with identical commands. The lost in-flight runs restart from scratch.
No harness code changed, so the freeze at harness-v3-frozen still holds.
Post-rebuild harness check at 01:45 IST: sanity_e2e passes (gold 20/20 resolved, empty 0/20).

## D16: second box reset and deadline extension
The box reset again at ~13:31 IST on 2026-11-03: .venv was deleted and all workers died. 11 v3 runs had finished.
The 06:30 IST deadline passed during the outage with the runs incomplete. They lost ~12 h to the reset, not to model behaviour, so the deadline is extended to **20:00 IST 2026-11-03** (approved via cv editor).
I added scripts/bootstrap_env.sh, a one-command rebuild of .venv from requirements.txt. The .venv path is fixed by the frozen eval code, so it stays at ROOT/.venv.
The harness is unchanged: `git diff harness-v3-frozen -- agent eval` is empty. The 5 workers were restarted with identical commands, and in-flight runs restart from scratch.

## D17: llm_error policy (pre-registered 2026-11-03 15:29 IST, before final analysis)
- Runs that end in `llm_error` (all 429 retries used up) are infrastructure failures, not agent failures.
- **Primary analysis:** all complete A/B/C triples, with llm_error counted as unresolved.
- **Sensitivity analysis:** only triples where no arm had an llm_error.
- **Re-queue:** if workers are idle while a run has ended in llm_error, that exact run may be re-queued once. It uses the same frozen code and the same model. The original JSON moves to results/runs_v3_ultra/requeued/, and every re-queue is listed here.

## D18: v3 final outcome (2026-11-03 20:00 IST)
- Workers were stopped at the 20:00 IST cutoff with 69 of 90 runs finished, giving 22 complete triples. The harness was unchanged throughout.
- **llm_error definition:** a run counts as llm_error when its final attempt is llm_error; there were 4 such runs. Two C runs had an earlier attempt end in llm_error and finished unresolved. They count as unresolved, as D17 sets out.
- **Primary result:** A 11/22, B 9/22, C 9/22; McNemar p = 0.5 / 1.0 / 0.625.
- **Sensitivity (18 triples):** A 10/18, B 9/18, C 9/18.
- **Conclusion:** no measurable resolve-rate effect. Compaction gives a robust token reduction to about 0.5×. Reflection costs more tokens for no gain.
- **Re-queues:** none were done.
