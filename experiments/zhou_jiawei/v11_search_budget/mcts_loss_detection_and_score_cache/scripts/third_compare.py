"""Compare V11, widened candidates, and forced replies on matched positions."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from ab_compare import (
    BASELINE,
    ENDGAMES,
    ROOT,
    SEEDS,
    evaluate,
    fixed_positions,
    load_source,
    play_match,
    read_endgames,
)


WIDEN = ROOT / 'versions/project_V11_solver_widen.py'
FORCED = ROOT / 'versions/project_V11_solver_forced.py'


def median_ms(rows, name):
    return round(median(row[name]['ms'] for row in rows), 3)


def run(games, repetitions):
    paths = {'v11': BASELINE, 'widen': WIDEN, 'forced': FORCED}
    scopes = {name: load_source(path) for name, path in paths.items()}
    players = {name: scope['best_move'] for name, scope in scopes.items()}
    rules = scopes['v11']['check_result']
    names = list(players)
    endgames = {
        name: read_endgames({'baseline': players[name], 'widen': players['v11']}, ENDGAMES)
        for name in names
    }
    results = {
        'source': {name: {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
                   for name, path in paths.items()},
        'endgames': {
            name: {'passed': sum(row['baseline']['pass'] for row in rows), 'total': len(rows)}
            for name, rows in endgames.items()
        },
    }
    print('Endgames:', results['endgames'], flush=True)
    positions = []
    for seed in SEEDS:
        for ply, state, turn in fixed_positions(seed, rules):
            offset = len(positions) % len(names)
            order = names[offset:] + names[:offset]
            row = {name: evaluate(players[name], state, turn) for name in order}
            positions.append(dict(seed=seed, ply=ply, turn=turn, **row))
    results['positions'] = positions
    results['position_summary'] = {
        'count': len(positions),
        'legal': {name: sum(row[name]['legal'] for row in positions) for name in names},
        'median_ms': {name: median_ms(positions, name) for name in names},
        'forced_move_changes': {name: sum(row['forced']['move'] != row[name]['move'] for row in positions)
                                for name in ('v11', 'widen')},
        'median_paired_delta_ms': {
            name: round(median(row['forced']['ms'] - row[name]['ms'] for row in positions), 3)
            for name in ('v11', 'widen')
        },
    }
    print('Matched positions:', results['position_summary'], flush=True)
    _, state, side = next(item for item in fixed_positions(6121, rules) if item[0] == 30)
    target_trials = []
    for repeat in range(repetitions):
        offset = repeat % len(names)
        order = names[offset:] + names[:offset]
        target_trials.append({name: evaluate(players[name], state, side) for name in order})
    results['target_6121_ply30'] = target_trials
    results['target_summary'] = {
        'repeat': repetitions,
        'median_ms': {name: median_ms(target_trials, name) for name in names},
        'moves': {name: sorted(set(row[name]['move'] for row in target_trials)) for name in names},
    }
    print('Target position:', results['target_summary'], flush=True)
    matches = []
    for i, seed in enumerate(games):
        for forced_color in ((1, -1) if i % 2 == 0 else (-1, 1)):
            match = play_match({'baseline': players['widen'], 'widen': players['forced']}, rules,
                               seed, forced_color)
            match['forced_color'] = match.pop('widen_color')
            for move in match['moves']:
                move['version'] = 'forced' if move['version'] == 'widen' else 'widen'
            matches.append(match)
            print('Game:', seed, 'forced color', forced_color, 'winner', match['winner'],
                  'moves', len(match['moves']), flush=True)
    results['games'] = matches
    results['games_summary'] = {
        'count': len(matches),
        'forced_wins': sum(match['forced_color'] == match['winner'] for match in matches),
        'white_wins': sum(match['winner'] == -1 for match in matches),
    }
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--games', type=int, nargs='*', default=())
    parser.add_argument('--repeat', type=int, default=9)
    parser.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()
    options.out.write_text(json.dumps(run(options.games, options.repeat), indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
