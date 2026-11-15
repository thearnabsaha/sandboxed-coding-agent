| Arm | N | Resolved | Resolve rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task (sd) | Total prompt tok | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A baseline (full history, no reflection) | 22 | 11 | 50% [31-69%] | 19 | 478,432 (290,467) | 10,525,507 | 13,708 | 21,833 | 34.8 | 1400.8 | 23 | $0 |
| B compaction | 22 | 9 | 41% [23-61%] | 16 | 167,323 (81,483) | 3,681,103 | 11,049 | 7,526 | 32.9 | 2605.7 | 16 | $0 |
| C compaction + reflection | 22 | 9 | 41% [23-61%] | 17 | 302,781 (175,468) | 6,661,183 | 19,367 | 8,703 | 56.1 | 2230.2 | 43 | $0 |

B_vs_A {'n_pairs': 22, 'B_only_resolved': 0, 'A_only_resolved': 2, 'mcnemar_exact_p': 0.5, 'mean_prompt_token_ratio': 0.494, 'ratio_boot95': (0.356, 0.684)}
C_vs_B {'n_pairs': 22, 'C_only_resolved': 1, 'B_only_resolved': 1, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 2.482, 'ratio_boot95': (1.436, 3.918)}
C_vs_A {'n_pairs': 22, 'C_only_resolved': 1, 'A_only_resolved': 3, 'mcnemar_exact_p': 0.625, 'mean_prompt_token_ratio': 0.895, 'ratio_boot95': (0.574, 1.333)}
