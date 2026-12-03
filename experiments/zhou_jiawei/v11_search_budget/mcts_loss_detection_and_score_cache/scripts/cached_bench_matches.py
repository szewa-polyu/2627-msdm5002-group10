"""Compare the uninstrumented V11 engines on fresh, color-swapped boards."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median

from ab_compare import BASELINE, load_source, play_match
from cached_bench import CACHED, NAMES


SEEDS = (64601, 73181, 88721, 98251)


def elapsed(moves, name):
    return sum(move['ms'] for move in moves if move['version'] == name)


def summarize(games, seeds):
    pairs = []
    for seed in seeds:
        pair = [game for game in games if game['seed'] == seed]
        if len(pair) != 2:
            continue
        cached_wins = sum(game['cached_color'] == game['winner'] for game in pair)
        times = {name: sum(game['total_ms'][name] for game in pair) for name in NAMES}
        faster = min(times, key=times.get) if times['v11'] != times['cached'] else None
        winner = 'cached' if cached_wins == 2 else 'v11' if cached_wins == 0 else faster
        pairs.append(dict(seed=seed, cached_wins=cached_wins, thinking_ms=times,
                          faster=faster, match_winner=winner))
    moves = [move for game in games for move in game['moves']]
    per_engine = {name: [move for move in moves if move['version'] == name] for name in NAMES}
    wins = sum(game['cached_color'] == game['winner'] for game in games)
    return dict(
        games=len(games),
        wins={'v11': len(games) - wins, 'cached': wins},
        wins_by_color={side: sum(game['winner'] == side for game in games) for side in (1, -1)},
        termination={how: sum(game['termination'] == how for game in games)
                     for how in ('exact_five', 'full_board')},
        moves={name: len(per_engine[name]) for name in NAMES},
        legal={name: sum(move['legal'] for move in per_engine[name]) for name in NAMES},
        median_ms={name: median(move['ms'] for move in per_engine[name]) for name in NAMES},
        thinking_ms={name: elapsed(moves, name) for name in NAMES},
        pair_wins={name: sum(pair['match_winner'] == name for pair in pairs) for name in NAMES},
        pairs=pairs,
    )


def compare(paths, seeds, out):
    source = {name: dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
              for name, path in paths.items()}
    scopes = {name: load_source(path) for name, path in paths.items()}
    players = {'baseline': scopes['v11']['best_move'], 'widen': scopes['cached']['best_move']}
    rules = scopes['v11']['check_result']
    benchmark_sha256 = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    games = []
    for index, seed in enumerate(seeds):
        for color in ((1, -1) if index % 2 == 0 else (-1, 1)):
            final_line = None

            def check_result(state):
                nonlocal final_line
                done, line = rules(state)
                if done:
                    final_line = line
                return done, line

            game = play_match(players, check_result, seed, color)
            game['cached_color'] = game.pop('widen_color')
            for move in game['moves']:
                move['version'] = 'cached' if move['version'] == 'widen' else 'v11'
            game['termination'] = 'full_board' if int(final_line[0, 0]) < 0 else 'exact_five'
            game['total_ms'] = {name: elapsed(game['moves'], name) for name in NAMES}
            games.append(game)
            summary = summarize(games, seeds)
            result = dict(source=source, seed_order=seeds, benchmark_sha256=benchmark_sha256,
                          summary=summary, games=games)
            out.write_text(json.dumps(result, indent=2), encoding='utf-8')
            print('Game:', seed, 'cached color', color, 'winner', game['winner'],
                  'moves', len(game['moves']), 'ms', game['total_ms'], flush=True)
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=BASELINE)
    parser.add_argument('--cached', type=Path, default=CACHED)
    parser.add_argument('--seeds', nargs='+', type=int, default=SEEDS)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    compare({'v11': args.baseline, 'cached': args.cached}, args.seeds, args.out)
