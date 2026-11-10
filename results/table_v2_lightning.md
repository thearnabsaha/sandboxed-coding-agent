| Arm | N | Resolved | Resolve rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task (sd) | Total prompt tok | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A baseline (full history, no reflection) | 9 | 1 | 11% [2-44%] | 4 | 397,088 (98,047) | 3,573,796 | 12,167 | 15,539 | 39.8 | 899.6 | 14 | $0 |
| B compaction | 9 | 0 | 0% [0-30%] | 4 | 151,535 (40,699) | 1,363,818 | 12,438 | 7,102 | 36 | 713.3 | 3 | $0 |
| C compaction + reflection | 9 | 1 | 11% [2-44%] | 4 | 288,051 (120,096) | 2,592,459 | 22,093 | 7,386 | 67.4 | 1699.3 | 29 | $0 |

B_vs_A {'n_pairs': 9, 'B_only_resolved': 0, 'A_only_resolved': 1, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 0.402, 'ratio_boot95': (0.316, 0.495)}
C_vs_B {'n_pairs': 9, 'C_only_resolved': 1, 'B_only_resolved': 0, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 2.108, 'ratio_boot95': (1.385, 3.205)}
C_vs_A {'n_pairs': 9, 'C_only_resolved': 0, 'A_only_resolved': 0, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 0.788, 'ratio_boot95': (0.539, 1.035)}
