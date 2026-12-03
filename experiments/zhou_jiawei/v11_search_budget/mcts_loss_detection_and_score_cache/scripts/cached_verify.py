"""Check V11 cache values and search traces against the original implementation."""

import argparse
import ast
import copy
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from ab_compare import BASELINE, ROOT, fixed_positions, load_source


VARIANT = ROOT / 'versions/project_V11_cached_scores.py'
TRACE_POSITIONS = ((5002, 4), (5002, 7), (5002, 12), (5002, 25),
                   (6121, 4), (6121, 15))


def best_move_ast(path):
    source = ast.parse(path.read_text(encoding='utf-8-sig'), filename=str(path))
    return next(node for node in source.body
                if isinstance(node, ast.FunctionDef) and node.name == 'best_move')


def compile_functions(nodes, scope, filename):
    module = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
    exec(compile(module, str(filename), 'exec'), scope)


def bitboards(board):
    return tuple(sum(1 << cell for cell, value in enumerate(board) if value == side)
                 for side in (1, -1))


def original_leaf_ast(baseline_ast):
    leaf = next(node for node in baseline_ast.body if isinstance(node, ast.FunctionDef)
                and node.name == 'quick_leaf_black_prob')
    reference = copy.deepcopy(leaf)
    reference.name = '_reference_leaf'
    return reference


class RecordReturns(ast.NodeTransformer):
    def __init__(self, method, context):
        self.method = method
        self.context = context

    def visit_Return(self, node):
        wrapped = ast.parse(f'_event({self.method!r}, {self.context}, None)', mode='eval').body
        wrapped.args[-1] = node.value
        node.value = wrapped
        return node

    def visit_Assign(self, node):
        if self.method == 'rollout' and ast.unparse(node.targets[0]) == 'b[e]':
            return [node, ast.parse('_forced_steps += 1').body[0]]
        return node


def instrument_player(path, baseline_ast, cached, limit):
    fn = best_move_ast(path)
    body = fn.body
    insertion = next(i for i, node in enumerate(body)
                     if isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == 'root')
    body[insertion:insertion] = ast.parse(f'max_iters = min(max_iters, {limit})').body
    body[-1:-1] = ast.parse('_finish(root, iters)').body

    position = next(node for node in body if isinstance(node, ast.ClassDef) and node.name == 'Position')
    contexts = {'moves': 'col', 'play': '(e, col)', 'rollout': '_forced_steps'}
    for method in position.body:
        if not isinstance(method, ast.FunctionDef) or method.name not in contexts:
            continue
        RecordReturns(method.name, contexts[method.name]).visit(method)
        if method.name == 'rollout':
            method.body[1:1] = ast.parse('_forced_steps = 0').body
        if method.name == 'moves' and cached:
            method.body[1:1] = ast.parse('_verify_bits(self.board, self.black_bits, self.white_bits)').body

    if cached:
        candidate = next(node for node in body if isinstance(node, ast.FunctionDef)
                         and node.name == 'cached_eval_cell')
        candidate.body[-1:-1] = ast.parse('''
_verify_value('move_scores', result, eval_cell(b, e, col))
''').body
        idx = next(i for i, node in enumerate(body) if isinstance(node, ast.FunctionDef)
                   and node.name == 'quick_leaf_black_prob')
        body[idx].name = '_cached_leaf'
        body[idx + 1:idx + 1] = [original_leaf_ast(baseline_ast), *ast.parse('''
def quick_leaf_black_prob(b, r1_list, col_to_move, black_bits, white_bits):
    _verify_bits(b, black_bits, white_bits)
    actual = _cached_leaf(b, r1_list, col_to_move, black_bits, white_bits)
    _verify_value('leaf_values', actual, _reference_leaf(b, r1_list, col_to_move))
    return actual
''').body]

    trace = []
    stats = Counter()
    clock = 0.0

    def event(method, context, value):
        trace.append((method, context, tuple(value) if method == 'moves' else value))
        return value

    def finish(root, iters):
        children = tuple((child.move, child.visits, child.value, child.result) for child in root.children)
        trace.append(('root', iters, root.visits, root.value, root.result, children))

    def verify_value(name, actual, expected):
        stats[name] += 1
        assert actual == expected, (name, actual, expected)

    def verify_bits(board, black, white):
        verify_value('bitboards', (black, white), bitboards(board))

    def tick():
        nonlocal clock
        clock += 0.0001
        return clock

    scope = {'np': np, 'time': SimpleNamespace(perf_counter=tick), '_event': event,
             '_finish': finish, '_verify_value': verify_value, '_verify_bits': verify_bits}
    compile_functions([fn], scope, path)

    def run(state, side):
        nonlocal clock
        clock = 0.0
        trace.clear()
        stats.clear()
        initial_state = [array.copy() for array in state]
        point = scope['best_move'](state, side)
        assert all(np.array_equal(initial, after) for initial, after in zip(initial_state, state))
        assert state[0][point] == 0
        return point, trace[:], stats.copy()

    return run


def scoring_functions(path, edges, cached):
    fn = best_move_ast(path)
    edge_h, edge_v = edges
    rows, cols = edge_h.shape[0], edge_v.shape[1]
    scope = {'np': np, 'R': rows, 'C': cols, 'N': rows * cols,
             'edgeH': edge_h, 'edgeV': edge_v, 'cutoff_black': 0.4}
    wanted = {'build_geometry', 'eval_cell', 'quick_leaf_black_prob'}
    if cached:
        wanted.update(('cached_eval_cell', 'leaf_cell_features'))
    nodes = [node for node in fn.body if isinstance(node, ast.FunctionDef) and node.name in wanted]
    nodes += [node for node in fn.body if isinstance(node, ast.Assign)
              and ast.unparse(node.targets[0]) in ('PROFILE', 'candidate_cache', 'leaf_cache')]
    compile_functions(nodes, scope, path)
    geometry = scope['build_geometry']()
    scope['win5'] = geometry[1]
    if cached:
        scope['score_dependencies'] = geometry[-1]
    return scope


def verify_boundaries(baseline, variant):
    """Prime a cache with exact five, then change each exterior neighbor and restore it."""
    rows, cols = 9, 11
    all_h = np.ones((rows, cols - 1), dtype=bool)
    all_v = np.ones((rows - 1, cols), dtype=bool)
    checks = 0
    for (boundary_row, boundary_col), includes_boundary in (((4, 2), True), ((4, 8), True), ((4, 8), False)):
        edge_h = all_h.copy()
        if not includes_boundary:
            edge_h[4, 7] = False
        ref = scoring_functions(baseline, (edge_h, all_v), False)
        test = scoring_functions(variant, (edge_h, all_v), True)
        point, boundary = 4 * cols + 5, boundary_row * cols + boundary_col
        for side in (1, -1):
            board = [0] * (rows * cols)
            for c in (3, 4, 6, 7):
                board[4 * cols + c] = side
            samples = []
            for boundary_value in (0, side, -side, 0):
                board[boundary] = boundary_value
                bits = bitboards(board)
                for turn in (side, -side):
                    expected_move = ref['eval_cell'](board, point, turn)
                    actual_move = test['cached_eval_cell'](board, point, turn, *bits)
                    assert actual_move == expected_move, (point, boundary, side, turn, actual_move, expected_move)
                    expected_leaf = ref['quick_leaf_black_prob'](board, [point], turn)
                    actual_leaf = test['quick_leaf_black_prob'](board, [point], turn, *bits)
                    assert actual_leaf == expected_leaf, (point, boundary, side, turn, actual_leaf, expected_leaf)
                    if turn == side:
                        samples.append((actual_move[0], actual_leaf))
                    checks += 2
            immediate_leaf = 0.97 if side == 1 else 0.03
            assert samples[0][0] >= 1e7 and samples[0][1] == immediate_leaf
            if includes_boundary:
                assert samples[1][0] < 1e7 and samples[1][1] != immediate_leaf
            else:
                assert samples[1] == samples[0]
            assert samples[2] == samples[3] == samples[0]
    return checks


def main():
    arg_parser = argparse.ArgumentParser()
    arg_parser.add_argument('--baseline', type=Path, default=BASELINE)
    arg_parser.add_argument('--variant', type=Path, default=VARIANT)
    arg_parser.add_argument('--out', type=Path)
    args = arg_parser.parse_args()

    baseline_ast = best_move_ast(args.baseline)
    original = instrument_player(args.baseline, baseline_ast, False, 32)
    optimized = instrument_player(args.variant, baseline_ast, True, 32)
    rules = load_source(args.baseline)['check_result']
    rows = []
    totals = Counter()
    selected = set(TRACE_POSITIONS)
    for seed in dict.fromkeys(seed for seed, _ in TRACE_POSITIONS):
        for ply, state, side in fixed_positions(seed, rules):
            if (seed, ply) not in selected:
                continue
            expected, expected_trace, _ = original(state, side)
            actual, actual_trace, counts = optimized(state, side)
            assert actual == expected and actual_trace == expected_trace, (seed, ply, actual, expected)
            counts['forced_rollout_steps'] = sum(event[1] for event in actual_trace if event[0] == 'rollout')
            iterations = actual_trace[-1][1] if actual_trace else 0
            rows.append(dict(seed=seed, ply=ply, side=side, move=actual, iterations=iterations, **counts))
            totals.update(counts)
    assert totals['move_scores'] and totals['leaf_values'] and totals['forced_rollout_steps'], rows
    result = dict(boundary_and_cut_edge_comparisons=verify_boundaries(args.baseline, args.variant),
                  comparisons=dict(totals), positions=rows)
    summary = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(summary + '\n', encoding='utf8')
    print(summary)


if __name__ == '__main__':
    main()
