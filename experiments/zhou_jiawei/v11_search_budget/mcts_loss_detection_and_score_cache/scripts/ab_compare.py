import argparse
import ast
import json
import runpy
import time
from pathlib import Path
from statistics import median

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / 'versions/project_V11_before_cache.py'
VARIANT = ROOT / 'versions/project_V11_solver_widen.py'
ENDGAMES = ROOT / 'scripts/v11_endgame_cases.py'
SEEDS = (5002, 6121, 9107, 12003)
VERSIONS = ('baseline', 'widen')


def load_source(path):
    tree = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    wanted = {'best_move', 'check_result'}
    functions = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name in wanted]
    scope = {'np': np, 'time': time}
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), 'exec'), scope)
    return scope


def evaluate(player, state, turn):
    pre = tuple(a.copy() for a in state)
    start = time.perf_counter()
    move = tuple(map(int, player(state, turn)))
    duration = time.perf_counter() - start
    if any(not np.array_equal(a, b) for a, b in zip(pre, state)):
        raise AssertionError('best_move modified state')
    board = state[0]
    full = not np.any(board == 0)
    if full:
        legal = move == (-1, -1)
    else:
        row, col = move
        rows, cols = board.shape
        legal = 0 <= row < rows and 0 <= col < cols and board[move] == 0
    return dict(move=move, ms=duration * 1000, legal=bool(legal))


def compare(players, state, turn, reverse=False):
    order = VERSIONS[::-1] if reverse else VERSIONS
    return {version: evaluate(players[version], state, turn) for version in order}


def read_endgames(players, path):
    script = runpy.run_path(str(path))
    results = []
    for name, layout, horizontal, vertical, turn, expected, require_no_immediate in script['CASES']:
        colors = {'B': 1, 'W': -1, '.': 0}
        state = (
            np.array([[colors[ch] for ch in row] for row in layout]),
            np.array([[ch == '1' for ch in row] for row in horizontal]),
            np.array([[ch == '1' for ch in row] for row in vertical]),
        )
        reflected = tuple(array[:, ::-1].copy() for array in state)
        reflected_expected = {(r, state[0].shape[1] - 1 - c) for r, c in expected}
        cases = ((name, state, expected), (name + ' (mirrored)', reflected, reflected_expected))
        for label, fixture, desired in cases:
            oracle = script['endgame_outcomes'](fixture, turn, require_no_immediate)
            winning = {move for move, winner in oracle.items() if winner == turn}
            assert winning == desired
            row = compare(players, fixture, turn, reverse=bool(len(results) % 2))
            for value in row.values():
                value['pass'] = value['legal'] and (not winning or value['move'] in winning)
            results.append(dict(name=label, turn=turn, winning_moves=sorted(winning), **row))
    return results


def seeded_board(seed):
    rows, cols = 17, 13
    # The original program uses the legacy seeded NumPy stream for its lines.
    rng = np.random.RandomState(seed)
    return (np.zeros((rows, cols), dtype=int), rng.random((rows, cols - 1)) < .85,
            rng.random((rows - 1, cols)) < .7)


def fixed_positions(seed, check_result):
    state = seeded_board(seed)
    board = state[0]
    rng = np.random.default_rng(seed + 1)
    snapshots = (4, 7, 12, 15, 20, 25, 30, 35)
    for ply in range(1, snapshots[-1] + 1):
        empties = np.argwhere(board == 0)
        occupied = np.argwhere(board != 0)
        if ply == 1:
            candidates = [(board.shape[0] // 2, board.shape[1] // 2)]
        else:
            nearby = np.min(np.max(np.abs(empties[:, None] - occupied[None, :]), axis=2), axis=1) <= 2
            candidates = [tuple(map(int, empties[i])) for i in rng.permutation(len(empties)) if nearby[i]]
        for move in candidates:
            board[move] = 1 if ply % 2 else -1
            if not check_result(state)[0]:
                break
            board[move] = 0
        else:
            raise AssertionError('could not generate legal non-terminal prefix')
        if ply in snapshots:
            yield ply, tuple(array.copy() for array in state), -1 if ply % 2 else 1


def paired_positions(players, check_result, seeds):
    rows = []
    for seed in seeds:
        for ply, state, turn in fixed_positions(seed, check_result):
            row = compare(players, state, turn, reverse=bool(len(rows) % 2))
            rows.append(dict(seed=seed, ply=ply, turn=turn, **row))
    return rows


def play_match(players, check_result, seed, widen_color):
    state = seeded_board(seed)
    board = state[0]
    turn = 1
    moves = []
    winner = None
    while winner is None:
        version = 'widen' if turn == widen_color else 'baseline'
        value = evaluate(players[version], state, turn)
        moves.append(dict(version=version, turn=turn, **value))
        if not value['legal']:
            raise AssertionError((seed, widen_color, moves[-1]))
        board[value['move']] = turn
        ended, line = check_result(state)
        if ended:
            winner = -1 if line[0, 0] < 0 else int(board[tuple(line[0])])
        turn = -turn
    return dict(seed=seed, widen_color=widen_color, winner=winner, moves=moves)


def report(endgames, positions, games):
    endgame = {version: sum(row[version]['pass'] for row in endgames) for version in VERSIONS}
    changes = sum(row['baseline']['move'] != row['widen']['move'] for row in positions)
    legal = {version: sum(row[version]['legal'] for row in positions) for version in VERSIONS}
    latency = {version: round(median(row[version]['ms'] for row in positions), 3)
               for version in VERSIONS} if positions else {}
    differences = [row['widen']['ms'] - row['baseline']['ms'] for row in positions]
    return dict(
        endgame_passes=endgame, endgame_cases=len(endgames),
        oracle_winning_cases=sum(bool(row['winning_moves']) for row in endgames),
        paired_positions=len(positions), paired_moves_changed=changes, paired_legal=legal,
        paired_median_ms=latency,
        paired_median_difference_ms=round(median(differences), 3) if differences else None,
        games=len(games), widen_wins=sum(game['widen_color'] == game['winner'] for game in games),
        wins_by_color={str(color): sum(game['winner'] == color for game in games) for color in (-1, 1)},
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', type=Path, default=BASELINE)
    parser.add_argument('--variant', type=Path, default=VARIANT)
    parser.add_argument('--endgames', type=Path, default=ENDGAMES)
    parser.add_argument('--pos-seeds', nargs='+', type=int, default=SEEDS)
    parser.add_argument('--games', type=int, nargs='*', default=())
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    baseline, variant = load_source(args.baseline), load_source(args.variant)
    players = dict(baseline=baseline['best_move'], widen=variant['best_move'])
    check_result = baseline['check_result']
    endgames = read_endgames(players, args.endgames)
    print('Endgames:', report(endgames, [], [])['endgame_passes'], flush=True)
    positions = paired_positions(players, check_result, args.pos_seeds)
    games = []
    for i, seed in enumerate(args.games):
        for widen_color in ((1, -1) if i % 2 == 0 else (-1, 1)):
            game = play_match(players, check_result, seed, widen_color)
            games.append(game)
            print('Game:', seed, 'widen color', widen_color, 'winner', game['winner'],
                  'moves', len(game['moves']), flush=True)
    summary = report(endgames, positions, games)
    payload = dict(summary=summary, endgames=endgames, positions=positions, games=games)
    args.out.write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == '__main__':
    main()
