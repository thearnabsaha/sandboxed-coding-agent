# Results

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

This run is in progress; see `results/runs_nim`, `results/summary_runs_nim.json` and `per_task_runs_nim.csv`. Partial numbers are added as runs finish.

## Limitations
- The sample is small (N=5 paired for experiment 1), so the CIs are wide.
- Only one repository (sympy) is covered.
- The runs use Python 3.13 rather than the original environments, and tests run as pytest node IDs.
- Arm C gets more compute (up to 2 attempts).
- Docker was unavailable, so the sandbox is bubblewrap.
- A small free-tier model mostly hit max_steps without producing a patch.
