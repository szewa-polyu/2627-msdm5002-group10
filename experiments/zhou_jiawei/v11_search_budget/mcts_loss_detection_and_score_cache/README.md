# MCTS Loss Detection and Score Caching

MSDM5002 Group 10 · Five-in-a-Row

These experiments use the original V11 as the baseline. The first tests when the MCTS solver can declare a position lost. The second tests how much search time can be saved by reusing scores. The merged game uses the score cache with V11's original search budgets.

## Experiment 1 — Loss detection and forced replies

- **Candidate reopening.** When every move on the shortlist is marked as losing, the solver checks legal moves omitted from that shortlist. It declares a loss only after all legal replies are accounted for. If search ends with unresolved replies, the position stays unknown.
- **Forced replies.** When the opponent has exactly one immediate winning point and the current player cannot win immediately, only the blocking move needs to be searched. This reduces the cost of reopening in those positions.

An exhaustive checker tests the legal moves in seven small endgames and their reflections. All three versions passed the 14 cases. A case with a forced win accepts any move that guarantees it. Where every legal move loses, the test checks that the chosen move is legal.

| Comparison | Board seeds | Games | Wins in listed order |
| --- | ---: | ---: | ---: |
| Original V11 vs. candidate reopening | 4 development seeds | 8 | 4–4 |
| Candidate reopening vs. forced replies | 4 development seeds | 8 | 4–4 |
| Original V11 vs. forced replies | 8 fresh seeds | 16 | 8–8 |

Each seed was played twice with colors swapped and identical board connections. In the 16 fresh-seed games, all 2,580 moves were checked against the rules. Six games ended in an exact five and ten reached a full board. Total thinking time was 62.84 s for V11 and 64.08 s for forced replies. V11 was faster on all eight seed pairs. The loss-detection changes remain experimental.

## Experiment 2 — Reusing scores

Candidate scoring and leaf evaluation accounted for about 37% and 39% of self time in a profile of 24 development positions. The cache reuses a candidate score or a point's contribution to a leaf score when the relevant local stones are identical. The lookup covers connected five-cell windows and their endpoints, which can determine whether a line is exactly five. Candidate scores also depend on the player to move. A fresh cache is created for each `best_move()` call.

Validation checked 4,046 candidate score calculations, 192 leaf evaluations, and 96 window-boundary and disconnected-edge cases. Matched-position timing used 32 positions and three repeats with alternating version order. The fixed-work benchmark removed time-based stopping inside the MCTS loop and kept the iteration caps and deterministic stops. On the 60 paired runs that entered MCTS, the two versions produced matching search trees across 11,271 iterations per version.

| Measure | Original V11 | V11 with score cache |
| --- | ---: | ---: |
| Fixed work, median MCTS loop time | 88.18 ms | 33.53 ms |
| Original budgets, median `best_move()` time over 96 calls per version | 24.46 ms | 19.59 ms |
| Eight color-swapped games, total thinking time | 41.18 s | 21.67 s |
| Wins in those eight games | 4 | 4 |

Under the original budgets the versions selected the same move in all 96 paired calls. The eight games used four other board seeds. All 1,768 moves were checked, and every board filled, so White received the win each time. The cache cut total thinking time by about 47% in this match set. The results establish the timing improvement for these runs.

## Rerun and inspect

Run from this directory with Python and NumPy. The cache benchmark used Python 3.12.16 and NumPy 2.3.5 on Windows 11. The scripts run without opening a game window. Timings and time-limited move choices can vary across runs and machines.

```sh
python scripts/v11_endgame_cases.py versions/project_V11_before_cache.py
python scripts/v11_endgame_cases.py versions/project_V11_solver_widen.py
python scripts/v11_endgame_cases.py versions/project_V11_solver_forced.py
python scripts/ab_compare.py --games 5002 6121 9107 12003 --out rerun_reopening.json
python scripts/third_compare.py --games 5002 6121 9107 12003 --repeat 9 --out rerun_forced.json
python scripts/holdout_compare.py --seed-count 8 --out rerun_holdout.json
```

```sh
python scripts/profile_scoring.py
python scripts/cached_verify.py --out rerun_cache_checks.json
python scripts/cached_bench.py --mode fixed standard --repeat 3 --out rerun_cache_timings.json
python scripts/cached_bench_matches.py --out rerun_cache_matches.json
```

The JSON records contain the recorded outcomes, timings, and move sequences. The source paths in the records point to the corresponding benchmark snapshots in [versions](versions/).

- [Original V11 vs. candidate reopening](results/ab_results.json)
- [Candidate reopening vs. forced replies](results/third_results.json)
- [Fresh-seed loss-detection comparison](results/holdout_results_20261203.json)
- [Cache validation, timing, and match records](results/cached_scores_results_20261203.json)
