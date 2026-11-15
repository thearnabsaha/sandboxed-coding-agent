# Results

> The v1 sections below are labelled **v1**. The v2 results (after the fixes) are at the end of this file.

All numbers come from runs in this repo (`results/runs*`, raw JSON per arm/task). Cost is $0 because only free tiers were used.

## Experiment 1: gpt-oss-20b via Pollinations (keyless), stopped early

- Task pool: SWE-bench Lite, sympy only, run on Python 3.13. 51/77 tasks pass gold-patch validation; 20 were sampled with seed 0.
- **This run was stopped early:** 19 of 60 planned runs finished, giving 5 complete paired task triples. Everything below uses N=5 per arm, not the planned 20.

| Arm | N | Resolved | Rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task (sd) | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A baseline | 5 | 0 | 0% [0-43%] | 2 | 116,862 (35,259) | 4,129 | 10,361 | 21 | 371.8 | 0 | $0 |
| B compaction | 5 | 0 | 0% [0-43%] | 0 | 62,259 (8,825) | 2,616 | 4,518 | 21 | 128.5 | 0 | $0 |
| C compaction+reflection | 5 | 0 | 0% [0-43%] | 0 | 120,047 (35,154) | 5,580 | 4,691 | 38.4 | 410.3 | 0 | $0 |

Paired prompt-token ratios (bootstrap 95% CI): B/A 0.564 [0.455, 0.704], C/B 1.897 [1.46, 2.169], C/A 1.067 [0.75, 1.373].

**Findings**
- This is a null result on resolve rate: no arm resolved any task, so the arms cannot be told apart.
- Compaction (B) cut prompt tokens by about 44% (the CI excludes 1) and the peak context by about 56%.
- Reflection (C) roughly doubles token use compared with B.

## Experiment 2: nvidia/nemotron-3-ultra-550b-a55b via NVIDIA NIM (free tier)

**This is a partial snapshot of a run still in progress.** 3 complete task triples (8 runs) had finished; the paired table below uses the 2 triples on the common set. The workers are still running.

| Arm | N | Resolved | Rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds (total) | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | 2 | 0 | 0% [0-66%] | 1 | 127,928 | 5,396 | 9,800 | 21 | 183.0 | 14 | $0 |
| B | 2 | 0 | 0% [0-66%] | 0 | 59,532 | 4,398 | 4,638 | 21 | 119.0 | 16 | $0 |
| C | 2 | 0 | 0% [0-66%] | 0 | 117,881 | 8,676 | 4,864 | 42 | 238.9 | 37 | $0 |

Paired prompt-token ratios: B/A 0.465 [0.393, 0.537], C/B 2.045, C/A 0.922 (bootstrap over only 2 pairs, so not meaningful).

**Comparison with gpt-oss-20b**
- The larger model also resolved 0 tasks, another null result on resolve rate.
- The token-saving effect of compaction is consistent across both models (about 0.46-0.56x).
- Unlike gpt-oss, which had 0 blocked commands, Nemotron triggered the guardrail often (up to 19 blocks in one C run). It tried more shell commands that the allow-list rejects.

## Limitations
- The sample is small (N=5 paired for experiment 1), so the CIs are wide.
- Only one repository (sympy) is covered.
- The runs use Python 3.13 rather than the original environments, and tests run as pytest node IDs.
- Arm C gets more compute (up to 2 attempts).
- Docker was unavailable, so the sandbox is bubblewrap.
- A small free-tier model mostly hit max_steps without producing a patch.

---
# v2 results (2026-11-02, after the D10/D11 fixes)
**What changed v1 → v2:** quote-aware guardrails (84/94 v1 blocks were false positives); a more tolerant edit_file plus a new replace_lines tool; a workflow prompt and a nudge at half the step budget; obs_limit raised to 8000; max_steps 40; the action parser now accepts several JSON objects per reply (D11); P2P tests that are env-broken even with the gold patch are excluded (4/51 tasks); work-dir collision fixed. The harness was re-confirmed end to end: gold 20/20 resolved, empty 0/20 (results/sanity_e2e_v2.json).
**Subset (pre-registered, eval/subset.py):** gold patch touches 1 file with ≤6 changed lines; 24 qualify, 20 sampled with seed 0 (data/subset_v2.json). Agents never see the hidden tests or the gold patch.
**Model:** nvidia/nemotron-3.5-lightning-30b-a3b on the NVIDIA NIM free tier, $0. nemotron-3-ultra-550b-a55b was **dropped**: it returned HTTP 429 on every call for more than 2 h. mistralai/mistral-large-4-1t-a52b ran best-effort and finished only **2 runs** (arms A and B on 15346, both unresolved, no triple), so it is not analysed.
**N:** the 21:50 IST deadline stopped the runs. Complete paired triples (same task in A, B and C): **N = 9** of the planned 20. A and B also have a 10th task (21627, unresolved) that is excluded from the paired table.

## Lightning, complete paired triples (N=9)
| Arm | N | Resolved | Resolve rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task (sd) | Total prompt tok | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A baseline (full history, no reflection) | 9 | 1 | 11% [2-44%] | 4 | 397,088 (98,047) | 3,573,796 | 12,167 | 15,539 | 39.8 | 899.6 | 14 | $0 |
| B compaction | 9 | 0 | 0% [0-30%] | 4 | 151,535 (40,699) | 1,363,818 | 12,438 | 7,102 | 36 | 713.3 | 3 | $0 |
| C compaction + reflection | 9 | 1 | 11% [2-44%] | 4 | 288,051 (120,096) | 2,592,459 | 22,093 | 7,386 | 67.4 | 1699.3 | 29 | $0 |

Paired tests on the 9 tasks (exact McNemar; bootstrap 2000×, seed 0):
| Comparison | Discordant (row arm only / other only) | McNemar p | Mean prompt-token ratio [95% CI] |
|---|---|---|---|
| B vs A | 0 / 1 | 1.0 | 0.402 [0.316, 0.495] |
| C vs B | 1 / 0 | 1.0 | 2.108 [1.385, 3.205] |
| C vs A | 0 / 0 | 1.0 | 0.788 [0.539, 1.035] |

All runs including incomplete triples: A 1/10, B 0/10, C 1/9.
The resolved task is sympy__sympy-24213: A (still at max_steps, but its diff passed) and C (finished) both solved it.

## v1 vs v2
| | v1 gpt-oss-20b (N=5 triples) | v1 nemotron-ultra (N=2 partial) | v2 lightning (N=9 triples) |
|---|---|---|---|
| Resolved A/B/C | 0/0/0 | 0/0/0 | 1/0/1 |
| B/A token ratio | 0.564 [0.455, 0.704] | 0.465 [0.393, 0.537] | 0.402 [0.316, 0.495] |
| Non-empty patches (A+B+C) | 4/15 (v1 patches re-scored with the v2 evaluator: still 0 resolved) | – | 12/27 |
| Guardrail blocks A/B/C | 0/0/0 | 14/16/37 | 14/3/29 |

**Guardrail blocks in v2:** I inspected them by hand. They are mostly (i) commands with unbalanced quotes that the model emitted (a trailing `""`), which are rejected as "unparseable"; (ii) `pip install`; and (iii) `env` / `pip`, which are not on the allow-list. These are intended rejections; the v1 false-positive classes (quotes, `/dev/null`, `which`, `xargs`) no longer appear.

## Honest reading
- Resolve rates are tiny and all CIs overlap (A 11% [2–44%], B 0% [0–30%], C 11% [2–44%]). **No difference in resolve rate between arms is detectable** at N=9 (McNemar p=1.0 for every pair).
- The robust finding is cost: compaction (B) cuts prompt tokens to **0.40×** of the baseline [0.32, 0.50] on the same tasks. Reflexion (C) roughly doubles B's tokens (2.11×) by retrying.
- Most failures still end at max_steps (23/27 runs), often after malformed JSON or shell quoting from a 3B-active model.
- Limitations: free-tier 429s throttled the runs (about 40–60% of calls were retried); N=9 instead of 20; one model; sympy only; Python 3.13 instead of the original environments.

# v3 results (2026-11-03): nemotron-3-ultra, pre-registered 30-task sympy subset

- **Model and provider:** `nvidia/nemotron-3-ultra-550b-a55b` on the NVIDIA NIM free tier. One model for the whole run, with no switch.
- **Harness:** frozen at tag `harness-v3-frozen` (D14).
- **Tasks:** 30 pre-registered SWE-bench Lite sympy tasks (D13, `data/v3_task_list.json`).
- **Arms:** A = full history, B = compaction, C = compaction + reflection.
- **Stopping rule:** workers were stopped at the 20:00 IST cutoff (D16). Only complete paired triples are analysed.
- **Output:** 69 of 90 runs finished (23 per arm), giving **N = 22 complete triples** (target was 30).
- **Statistics:** Wilson 95% CIs; exact McNemar; paired prompt-token ratios with a bootstrap 95% CI (2000 resamples, seed 0).
- **Output files:** `results/v3_primary.md`, `results/v3_sensitivity.md`, `results/v3_per_task.md`, `results/summary_runs_v3_ultra*.json`.

## Primary: all 22 complete triples, llm_error counted as unresolved (D17)

| Arm | N | Resolved | Rate [Wilson 95%] | Mean prompt tok/task | Mean completion tok | Mean LLM calls | Guardrail blocks |
|---|---|---|---|---|---|---|---|
| A full history | 22 | 11 | 50% [31-69%] | 478,432 | 13,708 | 34.8 | 23 |
| B compaction | 22 | 9 | 41% [23-61%] | 167,323 | 11,049 | 32.9 | 16 |
| C compaction + reflection | 22 | 9 | 41% [23-61%] | 302,781 | 19,367 | 56.1 | 43 |

| Pair | Discordant | Exact McNemar p | Mean prompt-token ratio [95% bootstrap CI] |
|---|---|---|---|
| B vs A | B-only 0, A-only 2 | 0.50 | 0.494 [0.356, 0.684] |
| C vs B | C-only 1, B-only 1 | 1.00 | 2.482 [1.436, 3.918] |
| C vs A | C-only 1, A-only 3 | 0.625 | 0.895 [0.574, 1.333] |

## Sensitivity: the 18 triples with no llm_error run

| Arm | Resolved | Rate [Wilson 95%] | Mean prompt tok/task | Guardrail blocks |
|---|---|---|---|---|
| A | 10/18 | 56% [34-75%] | 414,397 | 20 |
| B | 9/18 | 50% [29-71%] | 172,412 | 15 |
| C | 9/18 | 50% [29-71%] | 272,813 | 27 |

| Pair | Discordant | McNemar p | Token ratio [95% CI] |
|---|---|---|---|
| B vs A | 0 / 1 | 1.00 | 0.556 [0.404, 0.770] |
| C vs B | 1 / 1 | 1.00 | 1.569 [1.273, 1.855] |
| C vs A | 1 / 2 | 1.00 | 0.947 [0.562, 1.505] |

The per-task outcomes are in `results/v3_per_task.md`. Two tasks without a complete triple are excluded: 22005 (A only) and 22714 (B and C only).

## Reading

- **Resolve rate:** none of the arms differs significantly (all McNemar p ≥ 0.5). The arms disagree on only 4 of the 22 tasks, and on 18 tasks all three arms give the same outcome. This is a null result at this N.
- **Compaction (B):** cuts prompt tokens per task to about half of full history. The ratio CI excludes 1 in both analyses. In the primary analysis B resolved 2 fewer tasks than A, but that difference is not significant.
- **Reflection (C):** adds 1.6–2.5× tokens over B for no measurable gain in resolve rate. It also triggers the most guardrail blocks, because its retry attempts run more commands.
- **Compared with v2** (lightning, N = 9, 0–11% resolved): ultra resolves about 40–56% of these tasks. The task subsets differ, so this is not a controlled comparison.

## Limitations

- **N is below target:** 22 complete triples instead of 30. Rate CIs are about ±20 points, so only large effects would be detectable.
- **Two box resets** (01:37 and ~13:31 IST) killed the workers. Runs in progress were restarted from scratch (D15, D16), which cost about 12 hours.
- **Constant NIM 429s:** throughput was about 3 complete triples per hour under a total limit of about 20 requests per minute. Wall-clock times are dominated by backoff and are not comparable between arms.
- **llm_error runs:** 4 runs ended in llm_error after using up their retries (A/15346, B/16106, B/18057, C/18698). Two more C runs (16281, 20049) hit llm_error in an earlier attempt, then finished a later attempt unresolved. None were re-queued, because the workers were never idle (D17).
- **Scope:** one model (nemotron-3-ultra), one seed, sympy tasks only on Python 3.13, and an evaluator built on our own harness rather than the official SWE-bench Docker.
