"""Measure V11's exact evaluation cache on matched non-terminal positions."""

import argparse
import ast
import hashlib
import json
import platform
import time
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

from ab_compare import BASELINE, ROOT, evaluate, fixed_positions, load_source, play_match


CACHED = ROOT / 'versions/project_V11_cached_scores.py'
SEEDS = (22571, 34127, 46261, 54907)
NAMES = ('v11', 'cached')


def names_in(node):
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def wall_clock_sensitive(check):
    if not isinstance(check, ast.If):
        return False
    names = names_in(check.test)
    return {'now', 'move_end'} <= names or ('rem' in names and 'iters' in names)


def remove_clock_stops(loop):
    """Keep deterministic proof/branch stops and use each position's native tier cap."""
    check_every_16 = loop.body[0]
    assert isinstance(check_every_16, ast.If)
    assert 'iters' in names_in(check_every_16.test)
    clock_checks = [node for node in ast.walk(check_every_16) if wall_clock_sensitive(node)]
    assert len(clock_checks) == 3
    deterministic_checks = [
        node for node in check_every_16.body
        if isinstance(node, ast.If) and {'live_root', 'len', 'root'} <= names_in(node.test)
        and len(node.body) == 1 and isinstance(node.body[0], ast.Break)
    ]
    assert len(deterministic_checks) == 1
    live_root_assignment = next(node for node in check_every_16.body
                                if isinstance(node, ast.Assign)
                                and node.targets[0].id == 'live_root')
    check_every_16.body = [live_root_assignment, *deterministic_checks]


def load_instrumented(path, mode):
    module = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    best_move = next(node for node in module.body
                     if isinstance(node, ast.FunctionDef) and node.name == 'best_move')
    loop_index, mcts_loop = next((index, node) for index, node in enumerate(best_move.body)
                                if isinstance(node, ast.While)
                                and {'iters', 'max_iters', 'root'} <= names_in(node.test))
    assert best_move.body[loop_index - 2].targets[0].id == 'mcts_start'
    assert best_move.body[loop_index - 1].targets[0].id == 'iters'
    if mode == 'fixed':
        remove_clock_stops(mcts_loop)
    calls_before = ast.parse('''
record_start(root.untried, root_width, tree_width, rollout_depth, max_iters,
             c_uct, init_visits, tree_cap, cutoff_black)
''').body
    calls_after = ast.parse('''
mcts_end = time.perf_counter()
record_end(mcts_start, mcts_end, iters, root)
''').body
    best_move.body[loop_index + 1:loop_index + 1] = calls_after
    best_move.body[loop_index - 2:loop_index - 2] = calls_before
    ast.fix_missing_locations(best_move)
    trace = {}

    def record_start(moves, *configuration):
        trace.update(root_moves=tuple(moves), config=configuration)

    def record_end(start, end, iterations, root):
        trace.update(ms=(end - start) * 1000, iterations=iterations, root=root)

    scope = dict(np=np, time=time, record_start=record_start, record_end=record_end)
    exec(compile(ast.Module(body=[best_move], type_ignores=[]), str(path), 'exec'), scope)
    return scope['best_move'], trace


def tree_digest(root):
    """Keep tree traversal and hashing out of both measured timing intervals."""
    rows = []
    pending = [root]
    while pending:
        node = pending.pop()
        rows.append((node.move, node.visits, node.value.hex(), node.result,
                     node.untried, len(node.children)))
        pending.extend(reversed(node.children))
    return hashlib.sha256(repr(rows).encode('ascii')).hexdigest()


def evaluate_with_trace(player, trace, state, turn, digest):
    trace.clear()
    result = evaluate(player, state, turn)
    phase = None
    if trace:
        root = trace.pop('root')
        phase = dict(trace)
        if digest:
            phase['tree_digest'] = tree_digest(root)
    result['mcts'] = phase
    return result


def compare_positions(paths, positions, mode, repetitions):
    players = {name: load_instrumented(path, mode) for name, path in paths.items()}
    results = []
    for repeat in range(repetitions):
        for index, (seed, ply, state, turn) in enumerate(positions):
            order = NAMES[::-1] if (index + repeat) % 2 else NAMES
            row = {name: evaluate_with_trace(*players[name], state, turn, digest=mode == 'fixed')
                   for name in order}
            results.append(dict(seed=seed, ply=ply, turn=turn, repeat=repeat, **row))
    return results


def consistent_mcts(row):
    original = row['v11']['mcts']
    cached = row['cached']['mcts']
    if original is None or cached is None:
        return False
    return all(original[key] == cached[key] for key in ('root_moves', 'config'))


def compare_ms(rows, *, mcts=False):
    def get_ms(row, name):
        phase = row[name]['mcts'] if mcts else row[name]
        return phase['ms']

    if not rows:
        return None
    baseline = [get_ms(row, 'v11') for row in rows]
    cached = [get_ms(row, 'cached') for row in rows]
    return {
        'median_ms': {'v11': median(baseline), 'cached': median(cached)},
        'sum_ms': {'v11': sum(baseline), 'cached': sum(cached)},
        'median_paired_delta_ms': median(after - before for before, after in zip(baseline, cached)),
        'median_paired_change_pct': median(100 * (after / before - 1)
                                          for before, after in zip(baseline, cached)),
        'cached_faster': sum(after < before for before, after in zip(baseline, cached)),
    }


def summarize(rows, mode):
    stable = [row for row in rows if consistent_mcts(row)]
    same_work = [row for row in stable
                 if row['v11']['mcts']['iterations'] == row['cached']['mcts']['iterations']]
    mcts_changes = defaultdict(list)
    for row in same_work:
        before, after = (row[name]['mcts']['ms'] for name in NAMES)
        mcts_changes[row['seed'], row['ply']].append(100 * (after / before - 1))
    position_changes = [median(changes) for changes in mcts_changes.values()]
    summary = dict(
        pairs=len(rows),
        positions=len({(row['seed'], row['ply']) for row in rows}),
        both_reached_mcts=sum(all(row[name]['mcts'] is not None for name in NAMES) for row in rows),
        matched_mcts_entry=len(stable),
        matched_mcts_entry_same_iters=len(same_work),
        played_same_move=sum(row['v11']['move'] == row['cached']['move'] for row in rows),
        matched_mcts_same_move=sum(row['v11']['move'] == row['cached']['move'] for row in stable),
        legal={name: sum(row[name]['legal'] for row in rows) for name in NAMES},
        total_elapsed_ms=compare_ms(rows),
        matched_mcts_total_elapsed_ms=compare_ms(stable),
        matched_mcts_elapsed_ms=compare_ms(stable, mcts=True),
        matched_mcts_same_iters_elapsed_ms=compare_ms(same_work, mcts=True),
        same_work_unique_positions=len(position_changes),
        same_work_unique_positions_cached_faster=sum(change < 0 for change in position_changes),
        same_work_median_pct_across_positions=median(position_changes) if position_changes else None,
        matched_mcts_iters={name: sum(row[name]['mcts']['iterations'] for row in stable) for name in NAMES},
        matched_mcts_cached_more_iterations=sum(row['cached']['mcts']['iterations'] >
                                                row['v11']['mcts']['iterations'] for row in stable),
    )
    if mode == 'fixed':
        summary['identical_search_tree'] = sum(
            row['v11']['mcts']['tree_digest'] == row['cached']['mcts']['tree_digest']
            for row in stable)
    return summary


def compare_games(paths, check_result, seeds):
    players = {name: load_source(path)['best_move'] for name, path in paths.items()}
    games = []
    for i, seed in enumerate(seeds):
        for color in ((1, -1) if i % 2 == 0 else (-1, 1)):
            match = play_match({'baseline': players['v11'], 'widen': players['cached']},
                               check_result, seed, color)
            match['cached_color'] = match.pop('widen_color')
            for move in match['moves']:
                move['version'] = 'cached' if move['version'] == 'widen' else 'v11'
            games.append(match)
            print('Game:', seed, 'cached color', color, 'winner', match['winner'],
                  'moves', len(match['moves']), flush=True)
    return games


def run(args):
    paths = {'v11': args.baseline, 'cached': args.cached}
    result = dict(
        source={name: dict(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                for name, path in paths.items()},
        environment=dict(python=platform.python_version(), numpy=np.__version__, platform=platform.platform()),
        benchmark_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        position_seeds=args.seeds,
        game_seeds=args.games,
    )
    check_result = load_source(paths['v11'])['check_result']
    positions = [(seed, *pos) for seed in args.seeds for pos in fixed_positions(seed, check_result)]
    for mode in args.mode:
        rows = compare_positions(paths, positions, mode, args.repeat)
        summary = summarize(rows, mode)
        result[mode] = dict(summary=summary, rows=rows)
        args.out.write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(mode, json.dumps(summary, indent=2), flush=True)
    if args.games:
        result['games'] = compare_games(paths, check_result, args.games)
        result['game_wins'] = {name: 0 for name in NAMES}
        for match in result['games']:
            winner = 'cached' if match['cached_color'] == match['winner'] else 'v11'
            result['game_wins'][winner] += 1
        args.out.write_text(json.dumps(result, indent=2), encoding='utf-8')
        print('Game wins:', result['game_wins'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=BASELINE)
    parser.add_argument('--cached', type=Path, default=CACHED)
    parser.add_argument('--seeds', nargs='+', type=int, default=SEEDS)
    parser.add_argument('--games', nargs='*', type=int, default=())
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--mode', nargs='+', choices=('fixed', 'standard'), default=('fixed', 'standard'))
    parser.add_argument('--out', type=Path, required=True)
    run(parser.parse_args())
