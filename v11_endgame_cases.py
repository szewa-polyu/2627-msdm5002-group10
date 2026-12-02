"""Check V11 move quality against an exhaustive oracle on fixed endgames.

Usage: python v11_endgame_cases.py path/to/project_V11.py
Coordinates are zero-based (row, column). B=Black, W=White, .=empty.
"""

import argparse
import ast
import time
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np


class EndgameCase(NamedTuple):
    name: str
    board: tuple[str, ...]
    horizontal: tuple[str, ...]
    vertical: tuple[str, ...]
    turn: int
    winning_moves: frozenset[tuple[int, int]]
    require_no_immediate_win: bool = True


CASES = (
    EndgameCase(
        'Black must find a delayed win',
        ('WW.BWB', 'WBBB.W', 'W.B.BB', 'BWBWWW', 'BBB.W.', 'WBWWBW'),
        ('01111', '11111', '11111', '11111', '11111', '01101'),
        ('110100', '011101', '101100', '111011', '111111'),
        1,
        frozenset({(2, 3)}),
    ),
    EndgameCase(
        'White must choose the only move that avoids defeat',
        ('BB.B.B', 'BW.WWW', 'WBBBWB', 'BBBW.W', 'WWBWBB', 'WW.BWW'),
        ('11111', '10111', '11111', '11111', '11111', '10111'),
        ('111010', '101111', '101101', '101001', '111101'),
        -1,
        frozenset({(1, 2)}),
    ),
    EndgameCase(
        'White has several winning options in a searched position',
        ('W.BB.B', '..BWBW', '.B.BBW', '.BWBW.', 'WBBWBB', 'WW.WWW'),
        ('11111', '11111', '00111', '11011', '10100', '11111'),
        ('111111', '111111', '111110', '111111', '101100'),
        -1,
        frozenset({(0, 1), (0, 4), (1, 1)}),
    ),
    EndgameCase(
        'Black exact five takes precedence on the final empty point',
        ('BBBB.', 'WWBWB', 'WBWBW', 'BWWBW', 'WWBWB'),
        ('1111',) * 5,
        ('11111',) * 4,
        1,
        frozenset({(0, 4)}),
        require_no_immediate_win=False,
    ),
    EndgameCase(
        'Breaking one edge on the same board gives the full-board win to White',
        ('BBBB.', 'WWBWB', 'WBWBW', 'BWWBW', 'WWBWB'),
        ('1101', '1111', '1111', '1111', '1111'),
        ('11111',) * 4,
        1,
        frozenset(),
        require_no_immediate_win=False,
    ),
    EndgameCase(
        'Every legal move in this short endgame still loses for Black',
        ('B.W', '.B.', 'W..'),
        ('11',) * 3,
        ('111',) * 2,
        1,
        frozenset(),
    ),
    EndgameCase(
        'Full board without an exact five has no legal move',
        ('BBW', 'WBB', 'WWB'),
        ('11',) * 3,
        ('111',) * 2,
        -1,
        frozenset(),
    ),
)


def read_best_move(path):
    # V11 only needs NumPy and time for move selection. Load the function
    # without opening a Pygame window or importing GUI dependencies.
    module = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    function = next(node for node in module.body
                    if isinstance(node, ast.FunctionDef) and node.name == 'best_move')
    namespace = {'np': np, 'time': time}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['best_move']


def endgame_outcomes(state, turn, require_no_immediate_win):
    board, edge_h, edge_v = state
    rows, cols = board.shape
    initial = tuple(map(int, board.flat))

    def exact_five(cells, move, side):
        row, col = divmod(move, cols)
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            length = 1
            for sign in (-1, 1):
                r, c = row, col
                while True:
                    nr, nc = r + sign * dr, c + sign * dc
                    if not (0 <= nr < rows and 0 <= nc < cols):
                        break
                    if cells[nr * cols + nc] != side:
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

    def after_move(cells, move, side):
        return cells[:move] + (side,) + cells[move + 1:]

    @lru_cache(maxsize=None)
    def solve(cells, side):
        for move, value in enumerate(cells):
            if value != 0:
                continue
            if outcome(cells, move, side) == side:
                return side
        return -side if 0 in cells else -1

    def outcome(cells, move, side):
        child = after_move(cells, move, side)
        if exact_five(child, move, side):
            return side
        return solve(child, -side)

    for i, stone in enumerate(initial):
        if stone and exact_five(initial, i, stone):
            raise AssertionError('The starting fixture already has a winning line.')

    empty_cells = [i for i, stone in enumerate(initial) if stone == 0]
    if require_no_immediate_win:
        for i in empty_cells:
            for side in (1, -1):
                if exact_five(after_move(initial, i, side), i, side):
                    raise AssertionError('This fixture allows an immediate win.')

    return {divmod(i, cols): outcome(initial, i, turn) for i in empty_cells}


def test_case(best_move, name, state, turn, expected, require_no_immediate_win):
    outcomes = endgame_outcomes(state, turn, require_no_immediate_win)
    winning_moves = {move for move, winner in outcomes.items() if winner == turn}
    if winning_moves != expected:
        raise AssertionError(f'{name}: oracle found {winning_moves}, expected {expected}')

    before = tuple(array.copy() for array in state)
    actual = tuple(map(int, best_move(state, turn)))
    if any(not np.array_equal(a, b) for a, b in zip(state, before)):
        raise AssertionError(f'{name}: best_move modified the input state')

    winner_label = {1: 'Black', -1: 'White'}
    print(f'{name} ({winner_label[turn]} to move)')
    for move, winner in outcomes.items():
        print(f'  {move} -> {winner_label[winner]} wins with optimal play')
    if not outcomes:
        print('  No legal moves; V11 should return its no-move sentinel.')
        passed = actual == (-1, -1)
    elif not winning_moves:
        print('  No forced win; any legal move is accepted.')
        passed = actual in outcomes
    else:
        passed = actual in winning_moves
    print(f'  V11 chose {actual}: {"PASS" if passed else "FAIL"}\n')
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('project', type=Path)
    args = parser.parse_args()
    best_move = read_best_move(args.project)
    results = []

    for name, layout, horizontal, vertical, turn, expected, no_immediate_win in CASES:
        colors = {'B': 1, 'W': -1, '.': 0}
        board = np.array([[colors[ch] for ch in row] for row in layout])
        edge_h = np.array([[ch == '1' for ch in row] for row in horizontal])
        edge_v = np.array([[ch == '1' for ch in row] for row in vertical])
        state = board, edge_h, edge_v
        results.append(test_case(best_move, name, state, turn, expected, no_immediate_win))

        mirrored = tuple(array[:, ::-1].copy() for array in state)
        mirrored_moves = {(r, board.shape[1] - 1 - c) for r, c in expected}
        results.append(test_case(best_move, name + ' (mirrored)', mirrored, turn,
                                 mirrored_moves, no_immediate_win))

    print(f'Passed {sum(results)}/{len(results)} cases.')
    return 0 if all(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
