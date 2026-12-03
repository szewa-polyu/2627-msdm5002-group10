"""Profile where the forced-reply version spends time on earlier development boards."""

import cProfile
import json
import pstats

from ab_compare import BASELINE, fixed_positions, load_source, SEEDS


ENGINE = BASELINE.with_name('project_V11_solver_forced.py')


def main():
    rules = load_source(BASELINE)['check_result']
    move = load_source(ENGINE)['best_move']
    profiler = cProfile.Profile()
    positions = 0
    for seed in SEEDS:
        for ply, state, color in fixed_positions(seed, rules):
            if ply < 12:
                continue
            profiler.runcall(move, state, color)
            positions += 1

    stats = pstats.Stats(profiler)
    wanted = {'eval_cell', 'quick_leaf_black_prob', 'wins', 'line_result',
              'build_geometry', 'moves', 'play', 'rollout', 'score', 'vcf', 'vct'}
    rows = [dict(function=function, line=line, calls=calls,
                 self_ms=round(1000 * self_time, 3),
                 cumulative_ms=round(1000 * cumulative, 3),
                 self_share=round(self_time / stats.total_tt, 4))
            for (filename, line, function), (_, calls, self_time, cumulative, _) in stats.stats.items()
            if filename == str(ENGINE) and function in wanted]
    rows.sort(key=lambda row: -row['self_ms'])
    print(json.dumps(dict(positions=positions, profiler_total_ms=round(stats.total_tt * 1000, 3),
                          functions=rows), indent=2))


if __name__ == '__main__':
    main()
