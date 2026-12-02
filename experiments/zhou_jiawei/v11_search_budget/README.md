# V11 search-budget evaluation

**Contribution owner** Jiawei Zhou (`@zhoujiawei-1234`), MSDM5002 Group 10.

This contribution adds a headless benchmark, tactical fixtures, and replayable evidence for a proposed time-budget adjustment. It evaluates the group's [V11 implementation at `14c1153`](../../../project_V11.py). The recommendation for the competition is to use the original V11 budgets.

## Experiment

The experiment cut the crisis and active-tactics MCTS windows by 25%, from 380/450 to 285/337.5 ms and from 160/130 to 120/97.5 ms (Black/White). Tactical logic, other time windows, iteration caps, and early stopping were held constant. The benchmark loads `best_move` from the group source. It substitutes the four budget constants in memory for the trial and uses budget probes only for the paired-position measurements.

Each of eight board seeds was played twice with colors swapped. The two games for a seed use identical edge maps to control for board geometry locally. The harness times `best_move`, checks move legality and input immutability, and validates completed game replays against the exact-five and full-board rules. White receives the round on a full board without an exact five. Both variants also passed the six fixed tactical fixtures.

## Results

| Cohort or measure | Original V11 | Shorter search |
| --- | ---: | ---: |
| Initial cohort wins | 4/8 | 4/8 |
| Initial mean move time | 50.0 ms | 46.7 ms |
| Follow-up cohort wins | 5/8 | 3/8 |
| Follow-up mean move time | 32.3 ms | 33.4 ms |
| Largest observed move time | 366.3 ms | 368.4 ms |

On 30 shared snapshots that reached the same high-pressure tier, the shorter budget saved a paired median of 6.3 ms and selected the same move on 29. The initial game-time improvement did not repeat in the follow-up cohort. Ten of 16 games reached a full board and were scored for White. The evidence comes from one machine and head-to-head play against the original implementation. Wall-clock stopping can change moves and outcomes on reruns, and agreement between moves does not establish their quality.

## Reproduce and review

Each timing snapshot can be reconstructed by applying its `stones` moves from the first replay with the same `seed`. The result file stores its color to move and both agent decisions.

Run from the repository root with Python 3.10+ and NumPy. The checked-in run used Python 3.14.6 and NumPy 2.5.4 on Windows 11.

```bash
python experiments/zhou_jiawei/v11_search_budget/benchmark_v11.py --cohort initial --output initial_rerun.json --traces initial_rerun.jsonl
python experiments/zhou_jiawei/v11_search_budget/benchmark_v11.py --cohort follow_up --output follow_up_rerun.json --traces follow_up_rerun.jsonl
```

- [Benchmark and tactical fixtures](benchmark_v11.py)
- [Initial summary and position-level metrics](initial_results.json) and [full game replays](initial_replays.jsonl)
- [Follow-up summary and position-level metrics](follow_up_results.json) and [full game replays](follow_up_replays.jsonl)
