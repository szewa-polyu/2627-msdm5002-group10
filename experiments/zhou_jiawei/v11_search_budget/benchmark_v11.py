"""Compare the original V11 search budgets with shorter high-pressure budgets."""

import argparse
import ast
import hashlib
import json
import platform
import statistics
import time
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
COHORTS = {'initial': [5002, 5003, 5010, 5021],
           'follow_up': [5101, 5102, 5103, 5104]}
BASELINE = 'v11'
REDUCED = 'v11_reduced'
BUDGET_SCALE = 0.75
BLACK, WHITE = 1, -1


def load_agent(source, scale, observe_budget=False):
    # Extract only the competition entry point. The original AST is executed
    # without instrumentation during matches, and Pygame is not needed.
    parsed = ast.parse(source, filename='project_V11.py')
    best_move = next(node for node in parsed.body
                     if isinstance(node, ast.FunctionDef) and node.name == 'best_move')
    budget_constants = [number
                        for node in ast.walk(best_move)
                        if isinstance(node, ast.Assign)
                        and any(isinstance(target, ast.Name) and target.id == 'budget'
                                for target in node.targets)
                        for number in ast.walk(node.value)
                        if isinstance(number, ast.Constant) and isinstance(number.value, float)]
    expected = [0.025, 0.035, 0.13, 0.16, 0.38, 0.45]
    if sorted(number.value for number in budget_constants) != expected:
        raise ValueError('Run this experiment against the V11 baseline documented in the README.')

    actual_to_original = {}
    for number in budget_constants:
        original = number.value
        if original >= 0.13:
            number.value = original * scale
        actual_to_original[number.value] = original

    result = {}
    if observe_budget:
        # Paired snapshots log the tier. Both variants receive the same probe.
        deadline_index = next(index for index, stmt in enumerate(best_move.body)
                              if isinstance(stmt, ast.Assign)
                              and isinstance(stmt.targets[0], ast.Name)
                              and stmt.targets[0].id == 'move_end')
        best_move.body.insert(deadline_index, ast.parse('record_budget(budget)').body[0])

    def record_budget(budget):
        result['original_budget_s'] = actual_to_original[budget]
        result['search_budget_s'] = budget

    namespace = {'np': np, 'time': time, 'record_budget': record_budget}
    module = ast.fix_missing_locations(ast.Module(body=[best_move], type_ignores=[]))
    exec(compile(module, 'project_V11.py', 'exec'), namespace)

    def call(state, color):
        result.clear()
        original = tuple(array.copy() for array in state)
        start = time.perf_counter()
        row, col = namespace['best_move'](state, color)
        elapsed = time.perf_counter() - start
        board = state[0]
        if not (0 <= row < board.shape[0] and 0 <= col < board.shape[1]
                and board[row, col] == 0):
            raise ValueError(f'Illegal move {(row, col)} from color {color}')
        if any(not np.array_equal(before, after) for before, after in zip(original, state)):
            raise ValueError(f'Input state changed after move {(row, col)} from color {color}')
        return {'move': [int(row), int(col)], 'seconds': elapsed, **result}

    return call


def setup(seed):
    rng = np.random.RandomState(seed)
    board = np.zeros((17, 13), dtype=int)
    return board, rng.random_sample((17, 12)) < 0.85, rng.random_sample((16, 13)) < 0.70


def exact_five(state, row, col):
    board, edge_h, edge_v = state
    color = board[row, col]
    rows, cols = board.shape
    for axis in ((0, 1), (1, 0), (1, 1), (1, -1)):
        length = 1
        for sign in (1, -1):
            dr, dc = (axis[0] * sign, axis[1] * sign)
            r, c = row, col
            while 0 <= r + dr < rows and 0 <= c + dc < cols:
                nr, nc = r + dr, c + dc
                if board[nr, nc] != color:
                    break
                if dr == 0 and not edge_h[r, min(c, nc)]:
                    break
                if dc == 0 and not edge_v[min(r, nr), c]:
                    break
                length += 1
                r, c = nr, nc
        if length == 5:
            return True
    return False


def tactical_cases():
    def connected():
        board, horizontal, vertical = setup(0)
        horizontal.fill(True)
        vertical.fill(True)
        return board, horizontal, vertical

    board, horizontal, vertical = connected()
    board[8, 3:7], board[8, 2] = BLACK, WHITE
    yield 'one_move_win', (board, horizontal, vertical), BLACK, [8, 7]
    yield 'only_block', (board, horizontal, vertical), WHITE, [8, 7]

    for kind in ('broken_horizontal', 'broken_vertical', 'six_is_not_a_win', 'diagonal'):
        board, horizontal, vertical = connected()
        points = ((10, 5), (11, 6), (12, 7), (13, 8))
        for point in points:
            board[point] = WHITE
        board[9, 4] = BLACK
        if kind == 'broken_horizontal':
            board[2, 3:7], board[2, 2] = WHITE, BLACK
            horizontal[2, 6] = False
        elif kind == 'broken_vertical':
            board[2:6, 3], board[1, 3] = WHITE, BLACK
            vertical[5, 3] = False
        elif kind == 'six_is_not_a_win':
            board[2, [2, 3, 5, 6, 7]] = WHITE
            board[2, [1, 8]] = BLACK
        elif kind == 'diagonal':
            horizontal.fill(False)
            vertical.fill(False)
        yield kind, (board, horizontal, vertical), WHITE, [14, 9]


def play(agents, seed, black, probes):
    state = setup(seed)
    board = state[0]
    white = REDUCED if black == BASELINE else BASELINE
    by_color = {BLACK: black, WHITE: white}
    moves = []
    for ply in range(board.size):
        color = BLACK if ply % 2 == 0 else WHITE
        player = by_color[color]
        if probes is not None and ply in (9, 16, 25, 36, 49, 64):
            probes.append((seed, ply, color, tuple(array.copy() for array in state)))
        move = agents[player](state, color)
        moves.append({'player': player, 'color': color, 'ply': ply + 1, **move})
        row, col = move['move']
        board[row, col] = color
        if exact_five(state, row, col):
            return {'seed': seed, 'black': black, 'white': white,
                    'winner': player, 'reason': 'exact_five', 'moves': moves}
    return {'seed': seed, 'black': black, 'white': white,
            'winner': white, 'reason': 'full_board', 'moves': moves}


def total_time(game, player):
    return sum(move['seconds'] for move in game['moves'] if move['player'] == player)


def summarize(cases, probes, games):
    summary = {}
    for player in (BASELINE, REDUCED):
        moves = [move for game in games for move in game['moves'] if move['player'] == player]
        elapsed = [move['seconds'] for move in moves]
        summary[player] = {
            'tactical_cases_passed': sum(case[player]['move'] == case['expected'] for case in cases),
            'games_won': sum(game['winner'] == player for game in games),
            'games_won_as_black': sum(game['winner'] == game['black'] == player for game in games),
            'games_won_as_white': sum(game['winner'] == game['white'] == player for game in games),
            'mean_seconds_per_move': statistics.mean(elapsed),
            'median_seconds_per_move': statistics.median(elapsed),
            'max_seconds_per_move': max(elapsed),
            'competition_limit_exceeded': sum(seconds > 5 for seconds in elapsed),
            'total_seconds': sum(elapsed),
        }
    pressure = [probe for probe in probes
                if probe[BASELINE].get('original_budget_s', 0) >= 0.13
                and probe[BASELINE].get('original_budget_s') == probe[REDUCED].get('original_budget_s')]
    if pressure:
        summary['paired_high_pressure_positions'] = {
            'count': len(pressure),
            'same_move': sum(probe[BASELINE]['move'] == probe[REDUCED]['move'] for probe in pressure),
            'baseline_median_seconds': statistics.median(p[BASELINE]['seconds'] for p in pressure),
            'reduced_median_seconds': statistics.median(p[REDUCED]['seconds'] for p in pressure),
            'median_paired_seconds_saved': statistics.median(
                p[BASELINE]['seconds'] - p[REDUCED]['seconds'] for p in pressure),
        }
    return summary


def verify_replay(games):
    for game in games:
        state = setup(game['seed'])
        board = state[0]
        for index, move in enumerate(game['moves']):
            color = BLACK if index % 2 == 0 else WHITE
            player = game['black'] if color == BLACK else game['white']
            row, col = move['move']
            if move['player'] != player or move['color'] != color or board[row, col] != 0:
                raise ValueError(f'Invalid replay at seed {game["seed"]}, ply {index + 1}')
            board[row, col] = color
            wins_now = exact_five(state, row, col)
            expected = index == len(game['moves']) - 1 and game['reason'] == 'exact_five'
            if wins_now != expected:
                raise ValueError(f'Terminal rule mismatch at seed {game["seed"]}, ply {index + 1}')
        if game['reason'] == 'full_board':
            if np.any(board == 0) or game['winner'] != game['white']:
                raise ValueError('A full board without five must be scored for White.')
        elif game['winner'] != player:
            raise ValueError('The recorded winner did not make the winning move.')


def compact_games(games):
    for game in games:
        yield {'seed': game['seed'], 'black': game['black'], 'white': game['white'],
               'winner': game['winner'], 'reason': game['reason'], 'plies': len(game['moves']),
               'seconds': {p: total_time(game, p) for p in (BASELINE, REDUCED)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=REPO / 'project_V11.py')
    parser.add_argument('--cohort', choices=COHORTS, default='initial')
    parser.add_argument('--output', type=Path, required=True, help='Summary JSON path')
    parser.add_argument('--traces', type=Path, help='Optional per-game JSON Lines replay')
    parser.add_argument('--seeds', type=int, nargs='+', help='Override the seeds for the cohort')
    args = parser.parse_args()
    seeds = args.seeds or COHORTS[args.cohort]
    if len(seeds) != len(set(seeds)):
        parser.error('Each board seed must be unique within a cohort.')
    source = args.source.read_bytes()
    scales = {BASELINE: 1.0, REDUCED: BUDGET_SCALE}
    agents = {name: load_agent(source, scale) for name, scale in scales.items()}
    cases = [{'case': label, 'expected': expected,
              **{name: agent(state, color) for name, agent in agents.items()}}
             for label, state, color, expected in tactical_cases()]
    for case in cases:
        for name in agents:
            if case[name]['move'] != case['expected']:
                raise ValueError(f'{name} failed tactical case {case["case"]}')
    snapshots = []
    games = []
    for index, seed in enumerate(seeds):
        ordered = (BASELINE, REDUCED) if index % 2 == 0 else (REDUCED, BASELINE)
        for round_num, black in enumerate(ordered):
            game = play(agents, seed, black, snapshots if round_num == 0 else None)
            games.append(game)
            print(f'Seed {seed}, Black {black}, winner {game["winner"]}, '
                  f'{len(game["moves"])} moves, '
                  f'V11 {total_time(game, BASELINE):.2f}s, '
                  f'reduced {total_time(game, REDUCED):.2f}s', flush=True)
    verify_replay(games)
    probe_agents = {name: load_agent(source, scale, observe_budget=True)
                    for name, scale in scales.items()}
    probes = []
    for index, (seed, ply, color, state) in enumerate(snapshots):
        ordered = (BASELINE, REDUCED) if index % 2 == 0 else (REDUCED, BASELINE)
        probes.append({'seed': seed, 'stones': ply, 'color': color,
                       'position': np.argwhere(state[0] != 0).tolist(),
                       'colors': state[0][state[0] != 0].tolist(),
                       **{name: probe_agents[name](state, color) for name in ordered}})
    summary = summarize(cases, probes, games)
    data = {'source_sha256': hashlib.sha256(source).hexdigest(),
            'runtime': {'python': platform.python_version(), 'numpy': np.__version__,
                        'platform': platform.platform()},
            'cohort': args.cohort, 'seeds': seeds, 'high_pressure_budget_scale': BUDGET_SCALE,
            'summary': summary, 'tactical_cases': cases, 'paired_positions': probes,
            'games': list(compact_games(games))}
    args.output.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    if args.traces:
        with args.traces.open('w', encoding='utf-8') as output:
            for game in games:
                output.write(json.dumps(game, separators=(',', ':')) + '\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
