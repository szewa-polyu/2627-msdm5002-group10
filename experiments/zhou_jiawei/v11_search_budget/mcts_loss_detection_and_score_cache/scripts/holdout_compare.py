"""Run a preregistered set of color-swapped matches and matched-position timings."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from ab_compare import BASELINE, evaluate, fixed_positions, load_source, play_match
from third_compare import WIDEN


SEEDS = (17389, 24671, 39017, 50821, 67139, 80273, 91657, 104729)
FORCED = WIDEN.with_name('project_V11_solver_forced.py')
ENGINE_NAMES = ('v11', 'widen', 'forced')


def median_ms(moves):
    return round(median(move['ms'] for move in moves), 3)


def summarize_games(games):
    names = ('v11', 'forced')
    by_engine = {name: [move for game in games for move in game['moves'] if move['version'] == name]
                 for name in names}
    pairs = []
    for seed in SEEDS:
        pair = [game for game in games if game['seed'] == seed]
        if len(pair) != 2:
            continue
        forced_wins = sum(game['forced_color'] == game['winner'] for game in pair)
        totals = {name: sum(game['total_ms'][name] for game in pair) for name in names}
        faster = min(totals, key=totals.get) if totals['v11'] != totals['forced'] else None
        match_winner = 'forced' if forced_wins == 2 else 'v11' if forced_wins == 0 else faster
        pairs.append(dict(seed=seed, forced_wins=forced_wins, thinking_ms=totals,
                          faster=faster, match_winner=match_winner))
    return {
        'games': len(games),
        'forced_wins': sum(game['forced_color'] == game['winner'] for game in games),
        'wins_by_color': Counter(str(game['winner']) for game in games),
        'termination': Counter(game['termination'] for game in games),
        'moves': {name: len(moves) for name, moves in by_engine.items()},
        'legal': {name: sum(move['legal'] for move in moves) for name, moves in by_engine.items()},
        'median_ms': {name: median_ms(moves) for name, moves in by_engine.items() if moves},
        'peak_ms': {name: round(max(move['ms'] for move in moves), 3)
                    for name, moves in by_engine.items() if moves},
        'pair_results': pairs,
    }


def run(seed_count, output):
    paths = dict(v11=BASELINE, widen=WIDEN, forced=FORCED)
    sources = {name: dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
               for name, path in paths.items()}
    scopes = {name: load_source(path) for name, path in paths.items()}
    players = {name: scope['best_move'] for name, scope in scopes.items()}
    rules = scopes['v11']['check_result']
    results = dict(source=sources, scheduled_seeds=SEEDS, run_seeds=SEEDS[:seed_count],
                   games=[], position_seed_set=SEEDS[:4], positions=[])

    def save():
        results['summary'] = summarize_games(results['games'])
        temporary = output.with_suffix('.partial.json')
        temporary.write_text(json.dumps(results, indent=2), encoding='utf-8')
        temporary.replace(output)

    for index, seed in enumerate(SEEDS[:seed_count]):
        colors = (1, -1) if index % 2 == 0 else (-1, 1)
        for color in colors:
            final_line = None

            def rule_with_terminal(state):
                nonlocal final_line
                result = rules(state)
                if result[0]:
                    final_line = result[1]
                return result

            game = play_match(dict(baseline=players['v11'], widen=players['forced']),
                              rule_with_terminal, seed, color)
            game['forced_color'] = game.pop('widen_color')
            for move in game['moves']:
                move['version'] = 'forced' if move['version'] == 'widen' else 'v11'
            game['termination'] = 'full_board' if int(final_line[0, 0]) < 0 else 'exact_five'
            game['total_ms'] = {name: sum(move['ms'] for move in game['moves'] if move['version'] == name)
                                for name in ('v11', 'forced')}
            results['games'].append(game)
            save()
            print('Game', seed, 'forced color', color, 'winner color', game['winner'],
                  game['termination'], 'moves', len(game['moves']), 'total ms',
                  {name: round(total, 1) for name, total in game['total_ms'].items()}, flush=True)
        if index == 3:
            print('First four pairs:', json.dumps(results['summary']), flush=True)

    positions = results['positions']
    for seed in SEEDS[:4]:
        for ply, state, turn in fixed_positions(seed, rules):
            offset = len(positions) % len(ENGINE_NAMES)
            order = ENGINE_NAMES[offset:] + ENGINE_NAMES[:offset]
            row = {name: evaluate(players[name], state, turn) for name in order}
            positions.append(dict(seed=seed, ply=ply, turn=turn, **row))
    results['position_summary'] = {
        'count': len(positions),
        'legal': {name: sum(row[name]['legal'] for row in positions) for name in ENGINE_NAMES},
        'median_ms': {name: median_ms([row[name] for row in positions]) for name in ENGINE_NAMES},
        'peak_ms': {name: round(max(row[name]['ms'] for row in positions), 3) for name in ENGINE_NAMES},
        'move_changes_vs_v11': {name: sum(row[name]['move'] != row['v11']['move'] for row in positions)
                                for name in ('widen', 'forced')},
        'forced_paired_delta_ms': {
            name: round(median(row['forced']['ms'] - row[name]['ms'] for row in positions), 3)
            for name in ('v11', 'widen')
        },
    }
    save()
    print('Final:', json.dumps(results['summary']), flush=True)
    print('Matched positions:', json.dumps(results['position_summary']), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed-count', choices=(4, 8), type=int, default=8)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    run(args.seed_count, args.out)


if __name__ == '__main__':
    main()
