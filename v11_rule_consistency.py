"""Cross-check V11 game rules and geometry cache against a direct rule oracle.

Usage: python v11_rule_consistency.py path/to/project_V11.py
Coordinates are zero-based (row, column). No Pygame window is needed.
"""

import argparse
import ast
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np


DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
NO_LINE = np.full((5, 2), -1, dtype=int)


def load_functions(path):
    module = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    defs = {node.name: node for node in module.body if isinstance(node, ast.FunctionDef)}
    position = next(node for node in defs['best_move'].body
                    if isinstance(node, ast.ClassDef) and node.name == 'Position')
    play = next(node for node in position.body
                if isinstance(node, ast.FunctionDef) and node.name == 'play')
    terminal_probe = compile(ast.Module(body=[play], type_ignores=[]), str(path), 'exec')
    namespace = {'np': np, 'time': time}
    public = ast.Module(body=[defs['best_move'], defs['check_result']], type_ignores=[])
    exec(compile(public, str(path), 'exec'), namespace)

    # Expose the actual nested helpers after geometry initialization. The
    # separate namespace gives the probe its own copy of best_move's cache.
    probe = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    best = next(node for node in probe.body
                if isinstance(node, ast.FunctionDef) and node.name == 'best_move')
    end = next(i for i, node in enumerate(best.body)
               if isinstance(node, ast.FunctionDef) and node.name == 'line_result')
    best.body = best.body[:end + 1] + ast.parse('return wins, line_result').body
    compiled = ast.fix_missing_locations(ast.Module(body=[best], type_ignores=[]))
    probe_namespace = {'np': np, 'time': time}
    exec(compile(compiled, str(path), 'exec'), probe_namespace)
    return namespace['best_move'], namespace['check_result'], probe_namespace['best_move'], terminal_probe


def blank(rows, cols, linked=True):
    return (np.zeros((rows, cols), dtype=int),
            np.full((rows, cols - 1), linked, dtype=bool),
            np.full((rows - 1, cols), linked, dtype=bool))


def exact_lines(state, move):
    """Find maximal exact-five lines through an already placed stone."""
    board, h, v = state
    rows, cols = board.shape
    row, col = move
    side = board[move]
    lines = set()
    for dr, dc in DIRECTIONS:
        run = {move}
        for sign in (-1, 1):
            r, c = row, col
            while True:
                nr, nc = r + sign * dr, c + sign * dc
                if not (0 <= nr < rows and 0 <= nc < cols) or board[nr, nc] != side:
                    break
                if dr == 0 and not h[r, min(c, nc)]:
                    break
                if dc == 0 and not v[min(r, nr), c]:
                    break
                run.add((nr, nc))
                r, c = nr, nc
        if len(run) == 5:
            lines.add(frozenset(run))
    return lines


def expected_followups(state, move, side):
    """Try a second stone on each collinear empty point within four steps."""
    board = state[0]
    rows, cols = board.shape
    r, c = move
    result = set()
    for dr, dc in DIRECTIONS:
        for step in (-4, -3, -2, -1, 1, 2, 3, 4):
            rr, cc = r + dr * step, c + dc * step
            if not (0 <= rr < rows and 0 <= cc < cols) or board[rr, cc] != 0:
                continue
            board[rr, cc] = side
            try:
                if any(move in line for line in exact_lines(state, (rr, cc))):
                    result.add((rr, cc))
            finally:
                board[rr, cc] = 0
    return result


def check_move(state, move, side, helpers, check_result, *, win=None, followups=None):
    board, h, v = state
    wins, line_result = helpers
    after = board.copy()
    after[move] = side
    child = after, h, v
    cols = board.shape[1]
    i = move[0] * cols + move[1]
    lines = exact_lines(child, move)
    expected = bool(lines)
    if win is not None:
        assert expected == win, ('fixture win', move, side, win, lines)
    simulated = wins(board.ravel().tolist(), i, side)
    local, points = line_result(after.ravel().tolist(), i, side)
    assert bool(simulated) == expected, ('wins', move, side, expected, simulated)
    assert bool(local) == expected, ('line_result', move, side, expected, local)

    gameover, winning_line = check_result(child)
    has_followups = False
    if expected:
        actual_line = frozenset(map(tuple, winning_line))
        assert gameover and actual_line in lines, ('check_result winning line', move, actual_line, lines)
    else:
        assert bool(gameover) == (not np.any(after == 0)), ('check_result gameover', move)
        assert np.array_equal(winning_line, NO_LINE), ('check_result sentinel', move, winning_line)
        want_points = expected_followups(child, move, side)
        if followups is not None:
            assert want_points == followups, ('fixture followups', move, followups, want_points)
        actual_points = {divmod(point, cols) for point in points}
        assert actual_points == want_points, ('line_result followups', move, side, actual_points, want_points)
        has_followups = bool(want_points)
    assert board[move] == 0
    return expected, has_followups


def run_axis_cases(probe, check_result):
    total = 0
    for vertical in (False, True):
        for side in (1, -1):
            coord = (lambda i: (i, 3)) if vertical else (lambda i: (3, i))
            board, h, v = state = blank(8, 9)
            edges = v if vertical else h
            e = coord(3)
            for i in (1, 2, 4, 5):
                board[coord(i)] = side

            # Same state objects and same last move. Only one edge changes.
            caches = []
            for linked in (True, False, True):
                edges[coord(2)] = linked
                helpers = probe(state, side)
                caches.append(probe._geometry)
                check_move(state, e, side, helpers, check_result, win=linked)
                probe(state, side)
                assert probe._geometry is caches[-1], 'Identical edge content did not reuse cache'
                total += 1
            assert caches[0][0] == caches[2][0] != caches[1][0], 'Edge bits did not change cache key'
            assert caches[0] is not caches[1] and caches[1] is not caches[2], 'Stale geometry after in-place edit'

            # An outside edge can make a contiguous six into a winning five.
            board[coord(6)] = side
            for linked in (True, False, True):
                edges[coord(5)] = linked
                check_move(state, e, side, probe(state, side), check_result, win=not linked)
                total += 1

            # The new stone makes four. One missing edge removes one of the
            # two winning continuations, while the four itself is not a win.
            board.fill(0)
            for i in (2, 4, 5):
                board[coord(i)] = side
            for linked in (True, False):
                edges[coord(5)] = linked
                points = {coord(1), coord(6)} if linked else {coord(1)}
                check_move(state, e, side, probe(state, side), check_result,
                           win=False, followups=points)
                total += 1
    return total


def run_diagonals(probe, check_result):
    total = 0
    for dc in (-1, 1):
        for side in (-1, 1):
            board, _, _ = state = blank(7, 8, linked=False)
            start_c = 6 if dc == -1 else 0
            for i in (0, 1, 3, 4):
                board[1 + i, start_c + i * dc] = side
            move = 3, start_c + 2 * dc
            check_move(state, move, side, probe(state, side), check_result, win=True)
            total += 1
            board[6, start_c + 5 * dc] = side
            check_move(state, move, side, probe(state, side), check_result, win=False)
            total += 1
    return total


def run_public_cache(best_move):
    total = 0
    for vertical in (False, True):
        board, h, v = state = blank(8, 9)
        for r in (1, 5):
            board[r, :4] = 1
        for p in ((0, 8), (1, 7), (2, 5), (3, 8), (4, 6), (5, 8), (6, 5), (7, 7)):
            board[p] = -1
        if vertical:
            state = board.T.copy(), v.T.copy(), h.T.copy()
            edge, index = state[2], (1, 1)
            first, second = (4, 1), (4, 5)
        else:
            edge, index = h, (1, 1)
            first, second = (1, 4), (5, 4)
        for linked, expected in ((True, first), (False, second), (True, first)):
            edge[index] = linked
            before = tuple(array.copy() for array in state)
            move = tuple(map(int, best_move(state, 1)))
            # If both fours are open, either immediate winning point is valid.
            valid_moves = {first, second} if linked else {expected}
            assert move in valid_moves, ('best_move cache', vertical, linked, move, valid_moves)
            assert all(np.array_equal(a, b) for a, b in zip(state, before)), 'best_move changed state'
            total += 1
    return total


def run_full_board(probe, check_result, terminal_probe):
    board, h, _ = state = blank(5, 5)
    colors = {'B': 1, 'W': -1, '.': 0}
    layout = ('BBBB.', 'WWBWB', 'WBWBW', 'BWWBW', 'WWBWB')
    board[:] = [[colors[ch] for ch in row] for row in layout]
    move = (0, 4)
    total = 0
    for linked, expected_winner in ((True, 1), (False, -1)):
        h[0, 2] = linked
        assert not check_result(state)[0], 'Final-point fixture already terminal'
        helpers = probe(state, 1)
        check_move(state, move, 1, helpers, check_result, win=linked)

        # Position.play returns the tournament winner. Only the board and
        # remaining count are needed because both tested moves end the game.
        namespace = {'line_result': helpers[1]}
        exec(terminal_probe, namespace)
        pos = SimpleNamespace(board=board.ravel().tolist(), remaining=1)
        assert namespace['play'](pos, 4, 1) == expected_winner, 'MCTS final-point winner'
        total += 1
    return total


def run_seeded_positions(probe, check_result):
    rng = np.random.default_rng(5002)
    positions = tested_moves = wins = followup_positions = 0
    for rows, cols in ((5, 7), (6, 6), (8, 9), (17, 13)):
        for sample in range(24):
            board, h, v = state = blank(rows, cols)
            p_h, p_v = ((0.85, 0.70), (1.0, 1.0), (0.45, 0.30))[sample % 3]
            h[:] = rng.random(h.shape) < p_h
            v[:] = rng.random(v.shape) < p_v
            side = 1
            target = int(board.size * rng.uniform(0.30, 0.80))
            for move_i in rng.permutation(board.size):
                move = divmod(int(move_i), cols)
                board[move] = side
                if exact_lines(state, move):
                    board[move] = 0
                    continue
                side = -side
                if np.count_nonzero(board) >= target:
                    break

            assert not check_result(state)[0], ('unexpected terminal seed fixture', rows, cols, sample)
            helpers = probe(state, side)
            positions += 1
            for rr, cc in np.argwhere(board == 0):
                move = int(rr), int(cc)
                for color in (-1, 1):
                    won, has_followups = check_move(state, move, color, helpers, check_result)
                    tested_moves += 1
                    if won:
                        wins += 1
                    if has_followups:
                        followup_positions += 1
    return positions, tested_moves, wins, followup_positions


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('project', type=Path)
    best_move, check_result, probe, terminal_probe = load_functions(parser.parse_args().project)
    axis = run_axis_cases(probe, check_result)
    diagonal = run_diagonals(probe, check_result)
    cache = run_public_cache(best_move)
    full_board = run_full_board(probe, check_result, terminal_probe)
    positions, moves, wins, followups = run_seeded_positions(probe, check_result)
    print(f'PASS: {axis} horizontal/vertical variants, {diagonal} diagonal variants, '
          f'{cache} public cache calls, {full_board} full-board terminal cases.')
    print(f'PASS: {positions} seeded boards, {moves} candidate-and-color checks '
          f'({wins} immediate wins, {followups} non-winning moves with winning follow-ups).')


if __name__ == '__main__':
    main()
