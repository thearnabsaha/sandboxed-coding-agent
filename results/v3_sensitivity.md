| Arm | N | Resolved | Resolve rate [Wilson 95%] | Non-empty patch | Mean prompt tok/task (sd) | Total prompt tok | Mean completion tok | Mean peak prompt | Mean LLM calls | Mean wall s | Blocked cmds | Cost |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A baseline (full history, no reflection) | 18 | 10 | 56% [34-75%] | 16 | 414,397 (226,808) | 7,459,152 | 13,713 | 19,516 | 34.2 | 1389.8 | 20 | $0 |
| B compaction | 18 | 9 | 50% [29-71%] | 15 | 172,412 (71,463) | 3,103,410 | 11,673 | 7,501 | 34.6 | 2953.2 | 15 | $0 |
| C compaction + reflection | 18 | 9 | 50% [29-71%] | 16 | 272,813 (173,675) | 4,910,639 | 18,615 | 8,080 | 51.9 | 2055.4 | 27 | $0 |

B_vs_A {'n_pairs': 18, 'B_only_resolved': 0, 'A_only_resolved': 1, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 0.556, 'ratio_boot95': (0.404, 0.77)}
C_vs_B {'n_pairs': 18, 'C_only_resolved': 1, 'B_only_resolved': 1, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 1.569, 'ratio_boot95': (1.273, 1.855)}
C_vs_A {'n_pairs': 18, 'C_only_resolved': 1, 'A_only_resolved': 2, 'mcnemar_exact_p': 1.0, 'mean_prompt_token_ratio': 0.947, 'ratio_boot95': (0.562, 1.505)}
