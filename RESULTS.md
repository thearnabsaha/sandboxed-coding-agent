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
