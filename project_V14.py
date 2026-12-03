import pygame as pg
import numpy as np
import time

#%% Constants that may be modified during tests ###############################

COLOR_EDGE  = [209, 139,  71] # dark  brown
COLOR_BOARD = [255, 206, 158] # light brown
COLOR_STONE  = {+1: [  0,   0,   0], # black
                -1: [255, 255, 255]} # white
COLOR_BORDER = {+1: [ 75,  75,  75], # dark  grey
                -1: [235, 235, 235]} # light grey
COLOR_HIGHLIGHT = [255,   0,   0] # red

WINDOW_WIDTH  = 640
WINDOW_HEIGHT = 720
WINDOW_CAPTION = 'Five-in-a-row'

NUM_OF_ROWS = 17 # N_R
NUM_OF_COLS = 13 # N_C

PAD_x = WINDOW_WIDTH  / NUM_OF_COLS
PAD_y = WINDOW_HEIGHT / NUM_OF_ROWS

SEP_x = (WINDOW_WIDTH -2*PAD_x) / (NUM_OF_COLS-1) # separation between columns
SEP_y = (WINDOW_HEIGHT-2*PAD_y) / (NUM_OF_ROWS-1) # separation between rows

STONE_RADIUS = min(SEP_x, SEP_y) * 0.3

CONNECTIVITY_HORIZONTAL = .85 # C_H = P(a horizontal edge exists)
CONNECTIVITY_VERTICAL   = .7  # C_V = P(a vertical   edge exists)

#%% Utility functions that you can use ########################################

def draw_board(state):
    """ This function draws an empty board in the game window.
    """
    board, edgeH, edgeV = state
    
    surface = pg.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))
    surface.fill(COLOR_BOARD)

    def draw_line(xy1, xy2, thickness):
        pg.draw.line(surface, COLOR_EDGE, xy1, xy2, thickness)
    
    for r in range(NUM_OF_ROWS):
        for c in range(NUM_OF_COLS):
            x = PAD_x + c * SEP_x
            y = PAD_y + r * SEP_y
            pg.draw.circle(surface, COLOR_EDGE, (x, y), STONE_RADIUS/2)
            if c > 0: draw_line((x-SEP_x, y), (x, y), 3*edgeH[r, c-1])
            if r > 0: draw_line((x, y-SEP_y), (x, y), 3*edgeV[r-1, c])
                        
    pg.display.set_caption(WINDOW_CAPTION)
    pg.display.update()
    return surface

def draw_stone(surface, r, c, color, highlight=False):
    """ This function draws a stone in the rth row and cth column of
        the game board (0 <= r < NUM_OF_ROWS and 0 <= c < NUM_OF_COLS).
        
        If color = +1, the stone is black.
        If color = -1, the stone is white.
        If highlight = True, the stone has a highlighted border.
    """
    x = PAD_x + c * SEP_x
    y = PAD_y + r * SEP_y

    def draw_circle(color, width=0):
        pg.draw.circle(surface, color, [x, y], STONE_RADIUS, width)
    
    draw_circle(COLOR_STONE[color])
    draw_circle(COLOR_BORDER[color], 2)
    if highlight: draw_circle(COLOR_HIGHLIGHT, 3)
    pg.display.update()

def print_result(surface, winner):
    """ The function prints the game result
        in the upper left corner of the game window.
    """
    if   winner ==  0: msg, c = 'Draw!'      , COLOR_EDGE
    elif winner == +1: msg, c = 'Black wins!', COLOR_STONE[+1]
    elif winner == -1: msg, c = 'White wins!', COLOR_STONE[-1]
    
    font = pg.font.Font('freesansbold.ttf', 32)
    text = font.render(msg, True, c)
    textRect = text.get_rect()
    textRect.topleft = (0, 0)
    surface.blit(text, textRect)
    pg.display.update()

#%% Functions that you need to complete #######################################

### TODO
def best_move(state, color):
    """ Given the current state=(board, edgeH, edgeV), 
        this function uses your designed strategy,
        which must be related to Monte Carlo tree search (MCTS),
        to select and return the best point (r, c) to place a stone at.
        
        If color = +1, the stone is black.
        If color = -1, the stone is white.
        
        Keep in mind that this function does not change board[r, c].
        
        You can write between the two rows of #.
    """
    ###########################################################################

    start = time.perf_counter()
    me = int(color)
    # Per-move hard safety cap well under the 5s competition limit.
    hard_end = start + 3.5

    # V14 Generalized Turbo MCTS-Solver:
    # - Builds on V13's exact-equivalence speedups (single-pass `eval_bundle`,
    #   changed-bits root fast-path, monotonic incremental four-move tracking)
    #   by persisting the edge-keyed local bitmask cache in `_geometry`,
    #   inlining per-side scoring, and sharing cached/stone-indexed scans across
    #   root exits, VCF, Anti-Fork Shield, VCT, and MCTS.
    # - Zero opponent-pace assumptions, deterministic value-evaluated MCTS
    #   with forced-chain resolution and Solver backpropagation.
    PROFILE = {
        +1: {
            'def_w': 1.10,
            'diag_w': 1.18,
            'own_fork2': 1800.0,
            'opp_fork2': 1250.0,
            'c_uct': 0.95,
            'own_vcf_share': 0.60,
        },
        -1: {
            'def_w': 1.45,
            'diag_w': 1.05,
            'own_fork2': 900.0,
            'opp_fork2': 1400.0,
            'c_uct': 0.75,
            'own_vcf_share': 0.40,
        },
    }
    cfg_b = PROFILE[+1]
    cfg_w = PROFILE[-1]
    my_cfg = PROFILE[me]
    vcf_time = 0.065
    vct_time = 0.040
    vcf_depth = 12

    board, edgeH, edgeV = state
    R, C = board.shape
    N = R * C
    b0 = board.ravel().tolist()

    # Cache immutable geometry by edge content, including in-place changes.
    def build_geometry():
        # nxt[d][i] is the cell after i in direction d if the two are connected,
        # otherwise -1. Directions 2a and 2a+1 are opposite along axis a:
        # axis 0 horizontal, 1 vertical, 2 diagonal \, 3 diagonal /.
        steps = ((0, 1), (0, -1), (1, 0), (-1, 0),
                 (1, 1), (-1, -1), (1, -1), (-1, 1))
        nxt = [[-1] * N for _ in range(8)]
        for r in range(R):
            for c in range(C):
                for d, (dr, dc) in enumerate(steps):
                    rr, cc = r + dr, c + dc
                    if not (0 <= rr < R and 0 <= cc < C):
                        continue
                    if dr == 0:
                        linked = edgeH[r, min(c, cc)]
                    elif dc == 0:
                        linked = edgeV[min(r, rr), c]
                    else:
                        linked = True  # diagonals are always connected
                    if linked:
                        nxt[d][r * C + c] = rr * C + cc

        # Precompute connected 5-cell windows containing each cell e across the
        # 4 axes: (axis_offset_idx, before, o0, o1, o2, o3, after), where o0..o3
        # are the 4 other cells in the window besides e, and before/after are the
        # cells immediately outside the window (for exact-5 overline checks).
        # idx >= 20 identifies diagonal windows (/ and \), which are 100% linked.
        win5 = [[] for _ in range(N)]
        total_win5 = 0
        for a in range(4):
            d, rev = 2 * a, 2 * a + 1
            for i in range(N):
                c0 = i
                c1 = nxt[d][c0]
                if c1 < 0:
                    continue
                c2 = nxt[d][c1]
                if c2 < 0:
                    continue
                c3 = nxt[d][c2]
                if c3 < 0:
                    continue
                c4 = nxt[d][c3]
                if c4 < 0:
                    continue
                total_win5 += 1
                before = nxt[rev][c0]
                after = nxt[d][c4]
                cells = (c0, c1, c2, c3, c4)
                for idx_in_cells, e in enumerate(cells):
                    others = cells[:idx_in_cells] + cells[idx_in_cells + 1:]
                    win5[e].append((a * 10 + (4 - idx_in_cells), before,
                                    others[0], others[1], others[2], others[3],
                                    after))
        for e in range(N):
            win5[e].sort(key=lambda x: x[0])
            win5[e] = tuple(win5[e])

        def ring(radius):
            """Neighbour tuples within Chebyshev distance `radius`."""
            out = []
            for r in range(R):
                for c in range(C):
                    out.append(tuple(rr * C + cc
                                     for rr in range(max(0, r - radius),
                                                     min(R, r + radius + 1))
                                     for cc in range(max(0, c - radius),
                                                     min(C, c + radius + 1))
                                     if (rr, cc) != (r, c)))
            return out

        line_nb2 = []
        for e in range(N):
            seen = set()
            for step in nxt:
                j = step[e]
                if j >= 0:
                    seen.add(j)
                    j2 = step[j]
                    if j2 >= 0:
                        seen.add(j2)
            line_nb2.append(tuple(sorted(seen)))

        log_tbl = [0.0] + np.log(np.arange(1, 4096)).tolist()
        black_windows = tuple(
            (e, before, i, j, k, l, after)
            for e, windows in enumerate(win5)
            for idx, before, i, j, k, l, after in windows
            if idx % 10 == 0)
        cell_bits = tuple(1 << cell for cell in range(N))
        score_dependencies = []
        win_peers = []
        for windows in win5:
            mask = 0
            peers = set()
            for window in windows:
                for cell in window[1:]:
                    if cell >= 0:
                        mask |= cell_bits[cell]
                for cell in window[2:6]:
                    peers.add(cell)
            score_dependencies.append(mask)
            win_peers.append(tuple(sorted(peers)))
        cell_cache = [{} for _ in range(N)]
        return (nxt, win5, total_win5, ring(1), ring(2), line_nb2, log_tbl,
                black_windows, cell_bits, tuple(score_dependencies),
                tuple(win_peers), cell_cache)

    key = (R, C, edgeH.astype(bool, copy=False).tobytes(),
           edgeV.astype(bool, copy=False).tobytes())
    cached = getattr(best_move, '_geometry', None)
    if cached is None or cached[0] != key:
        cached = key, build_geometry()
        best_move._geometry = cached
    (nxt, win5, total_win5, nb1, nb2, line_nb2, log_tbl,
     black_windows, cell_bits, score_dependencies, win_peers,
     cell_cache) = cached[1]
    nxt_pairs = ((nxt[0], nxt[1]), (nxt[2], nxt[3]),
                 (nxt[4], nxt[5]), (nxt[6], nxt[7]))

    def wins(b, e, col):
        """Whether a stone at e would complete an exact five."""
        for _, before, i, j, k, l, after in win5[e]:
            if (b[i] == b[j] == b[k] == b[l] == col
                    and (before < 0 or b[before] != col)
                    and (after < 0 or b[after] != col)):
                return True
        return False

    def line_result(b, e, col):
        """Return an exact-five flag and new winning points through e."""
        points = set()
        for forward, backward in nxt_pairs:
            n = 1
            left = forward[e]
            while left >= 0 and b[left] == col:
                n += 1
                left = forward[left]
            right = backward[e]
            while right >= 0 and b[right] == col:
                n += 1
                right = backward[right]
            if n == 5:
                return True, points
            if n < 5:
                if left >= 0 and b[left] == 0:
                    count = n + 1
                    j = forward[left]
                    while j >= 0 and b[j] == col:
                        count += 1
                        j = forward[j]
                    if count == 5:
                        points.add(left)
                if right >= 0 and b[right] == 0:
                    count = n + 1
                    j = backward[right]
                    while j >= 0 and b[j] == col:
                        count += 1
                        j = backward[j]
                    if count == 5:
                        points.add(right)
        return False, points

    b_def_w = cfg_b['def_w']
    b_diag_w = cfg_b['diag_w']
    b_own_f2 = cfg_b['own_fork2']
    b_opp_f2 = cfg_b['opp_fork2']
    w_def_w = cfg_w['def_w']
    w_diag_w = cfg_w['diag_w']
    w_own_f2 = cfg_w['own_fork2']
    w_opp_f2 = cfg_w['opp_fork2']

    def eval_bundle(b, e):
        """Single-pass window scan returning (ev_black, ev_white, leaf_feat)."""
        b_w4 = bf = bl3 = bl2 = b_c3 = b_d3 = b_c2 = b_d2 = b_c1 = b_d1 = 0
        w_w4 = wf = wl3 = wl2 = w_c3 = w_d3 = w_c2 = w_d2 = w_c1 = w_d1 = 0
        b_dl3 = b_dl2 = w_dl3 = w_dl2 = False
        b_pk2 = b_pk1 = w_pk2 = w_pk1 = -99
        b_l3u = b_l2u = w_l3u = w_l2u = -1
        for idx, before, o0, o1, o2, o3, after in win5[e]:
            v0, v1, v2, v3 = b[o0], b[o1], b[o2], b[o3]
            is_diag = idx >= 20
            if v0 != -1 and v1 != -1 and v2 != -1 and v3 != -1:
                if (before < 0 or b[before] != 1) and (after < 0 or b[after] != 1):
                    kb = v0 + v1 + v2 + v3
                    if kb == 0:
                        b_c1 += 1
                        if is_diag:
                            b_d1 += 1
                    elif kb == 1:
                        b_c2 += 1
                        if is_diag:
                            b_d2 += 1
                        if idx == b_pk1 + 1 and idx > b_l2u:
                            bl2 += 1
                            if is_diag:
                                b_dl2 = True
                            b_l2u = idx + 3
                        b_pk1 = idx
                    elif kb == 2:
                        b_c3 += 1
                        if is_diag:
                            b_d3 += 1
                        if idx - b_pk2 <= 2 and idx > b_l3u:
                            bl3 += 1
                            if is_diag:
                                b_dl3 = True
                            b_l3u = idx + 3
                        b_pk2 = idx
                    elif kb == 3:
                        bf += 1
                    else:
                        b_w4 += 1
            if v0 != 1 and v1 != 1 and v2 != 1 and v3 != 1:
                if (before < 0 or b[before] != -1) and (after < 0 or b[after] != -1):
                    kw = -(v0 + v1 + v2 + v3)
                    if kw == 0:
                        w_c1 += 1
                        if is_diag:
                            w_d1 += 1
                    elif kw == 1:
                        w_c2 += 1
                        if is_diag:
                            w_d2 += 1
                        if idx == w_pk1 + 1 and idx > w_l2u:
                            wl2 += 1
                            if is_diag:
                                w_dl2 = True
                            w_l2u = idx + 3
                        w_pk1 = idx
                    elif kw == 2:
                        w_c3 += 1
                        if is_diag:
                            w_d3 += 1
                        if idx - w_pk2 <= 2 and idx > w_l3u:
                            wl3 += 1
                            if is_diag:
                                w_dl3 = True
                            w_l3u = idx + 3
                        w_pk2 = idx
                    elif kw == 3:
                        wf += 1
                    else:
                        w_w4 += 1

        # Exact inline equivalent of side_score for Black & White.
        sb_self = b_w4 * 1e7
        if bf or bl3 or bl2:
            if bf >= 2:
                sb_self += 40000.0 + 2000.0 * (bf - 2)
            elif bf == 1:
                if bl3 >= 1:
                    sb_self += 15000.0
                elif bl2 >= 1:
                    sb_self += 5000.0 + 800.0 * (bl2 - 1)
                else:
                    sb_self += 2800.0
            elif bl3 >= 2:
                sb_self += 9500.0
            elif bl3 == 1:
                d_mul = b_diag_w if b_dl3 else 1.0
                sb_self += ((5200.0 * d_mul + 600.0 * (bl2 - 1))
                            if bl2 >= 1 else 2600.0 * d_mul)
            if bl2 >= 2:
                d_mul = b_diag_w if b_dl2 else 1.0
                sb_self += (b_own_f2 + 350.0 * (bl2 - 2)) * d_mul
            elif bl2 == 1:
                sb_self += 120.0 * (b_diag_w if b_dl2 else 1.0)
        sb_self += (((b_c3 - b_d3) + b_d3 * b_diag_w) * 120.0
                    + ((b_c2 - b_d2) + b_d2 * b_diag_w) * 18.0
                    + ((b_c1 - b_d1) + b_d1 * b_diag_w) * 3.0)

        sb_opp = w_w4 * 1e6
        if wf or wl3 or wl2:
            if wf >= 2:
                sb_opp += (20000.0 + 2000.0 * (wf - 2)) * b_def_w
            elif wf == 1:
                sb_opp += (12000.0 if wl3 >= 1 else (3000.0 + 500.0 * wl2)) * b_def_w
            elif wl3 >= 2:
                sb_opp += 8000.0 * b_def_w
            elif wl3 == 1:
                d_mul = b_diag_w if w_dl3 else 1.0
                sb_opp += (2500.0 * d_mul + (1300.0 if wl2 >= 1 else 0.0)) * b_def_w
            if wl2 >= 2:
                sb_opp += (b_opp_f2 + 350.0 * (wl2 - 2)) * b_def_w
            elif wl2 == 1:
                sb_opp += (120.0 * (b_diag_w if w_dl2 else 1.0)) * b_def_w
        sb_opp += ((((w_c3 - w_d3) + w_d3 * b_diag_w) * 120.0
                    + ((w_c2 - w_d2) + w_d2 * b_diag_w) * 18.0
                    + ((w_c1 - w_d1) + w_d1 * b_diag_w) * 3.0) * b_def_w)
        sb = sb_self + sb_opp

        sw_self = w_w4 * 1e7
        if wf or wl3 or wl2:
            if wf >= 2:
                sw_self += 40000.0 + 2000.0 * (wf - 2)
            elif wf == 1:
                sw_self += 15000.0 if wl3 >= 1 else (3000.0 + 500.0 * wl2)
            elif wl3 >= 2:
                sw_self += 9000.0
            elif wl3 == 1:
                d_mul = w_diag_w if w_dl3 else 1.0
                sw_self += 2500.0 * d_mul + (1300.0 if wl2 >= 1 else 0.0)
            if wl2 >= 2:
                d_mul = w_diag_w if w_dl2 else 1.0
                sw_self += (w_own_f2 + 350.0 * (wl2 - 2)) * d_mul
            elif wl2 == 1:
                sw_self += 120.0 * (w_diag_w if w_dl2 else 1.0)
        sw_self += (((w_c3 - w_d3) + w_d3 * w_diag_w) * 120.0
                    + ((w_c2 - w_d2) + w_d2 * w_diag_w) * 18.0
                    + ((w_c1 - w_d1) + w_d1 * w_diag_w) * 3.0)

        sw_opp = b_w4 * 1e6
        if bf or bl3 or bl2:
            if bf >= 2:
                sw_opp += (20000.0 + 2000.0 * (bf - 2)) * w_def_w
            elif bf == 1:
                sw_opp += (12000.0 if bl3 >= 1 else (3000.0 + 500.0 * bl2)) * w_def_w
            elif bl3 >= 2:
                sw_opp += 8000.0 * w_def_w
            elif bl3 == 1:
                d_mul = w_diag_w if b_dl3 else 1.0
                sw_opp += (2500.0 * d_mul + (1300.0 if bl2 >= 1 else 0.0)) * w_def_w
            if bl2 >= 2:
                sw_opp += (w_opp_f2 + 350.0 * (bl2 - 2)) * w_def_w
            elif bl2 == 1:
                sw_opp += (120.0 * (w_diag_w if b_dl2 else 1.0)) * w_def_w
        sw_opp += ((((b_c3 - b_d3) + b_d3 * w_diag_w) * 120.0
                    + ((b_c2 - b_d2) + b_d2 * w_diag_w) * 18.0
                    + ((b_c1 - b_d1) + b_d1 * w_diag_w) * 3.0) * w_def_w)
        sw = sw_self + sw_opp

        if bf >= 2:
            bs = 9000.0
        elif bf == 1:
            bs = 7000.0 if bl3 >= 1 else (1600.0 + 400.0 * bl2)
        elif bl3 >= 2:
            bs = 6000.0
        elif bl3 == 1:
            bs = 2000.0 + (900.0 if bl2 >= 1 else 0.0)
        elif bl2 >= 2:
            bs = 1100.0
        elif bl2 == 1:
            bs = 120.0
        else:
            bs = 0.0

        if wf >= 2:
            ws = 9000.0
        elif wf == 1:
            ws = 7000.0 if wl3 >= 1 else (1600.0 + 400.0 * wl2)
        elif wl3 >= 2:
            ws = 6000.0
        elif wl3 == 1:
            ws = 2000.0 + (900.0 if wl2 >= 1 else 0.0)
        elif wl2 >= 2:
            ws = 1100.0
        elif wl2 == 1:
            ws = 120.0
        else:
            ws = 0.0

        return ((sb, bf, wf, bl3, wl3, bl2, wl2),
                (sw, wf, bf, wl3, bl3, wl2, bl2),
                (b_w4 > 0, w_w4 > 0, bs, ws))

    def room(e, col):
        return sum(-col not in (b0[i], b0[j], b0[k], b0[l])
                   for _, _, i, j, k, l, _ in win5[e])

    def off_centre(e):
        return abs(e // C - R // 2) + abs(e % C - C // 2)

    def scan_black_windows():
        """Single root scan of surviving Black 5-windows (counts, max stones,
        and greedy destruction scores for White's endgame window extinction)."""
        total = 0
        max_k = 0
        active = []
        for e, before, i, j, k, l, after in black_windows:
            if b0[e] == -1 or b0[i] == -1 or b0[j] == -1 or b0[k] == -1 or b0[l] == -1:
                continue
            if ((before >= 0 and b0[before] == 1)
                    or (after >= 0 and b0[after] == 1)):
                continue
            cnt = b0[e] + b0[i] + b0[j] + b0[k] + b0[l]
            total += 1
            if cnt > max_k:
                max_k = cnt
            if total <= 25:
                active.append((cnt, (e, i, j, k, l)))
        destroy = None
        if 0 < total <= 25:
            destroy = {}
            for cnt, cells in active:
                wt = 10 if cnt >= 2 else (3 if cnt == 1 else 1)
                for c_idx in cells:
                    if b0[c_idx] == 0:
                        destroy[c_idx] = destroy.get(c_idx, 0) + wt
        return total, max_k, destroy

    empties = [e for e, value in enumerate(b0) if value == 0]
    if not empties:
        return -1, -1
    stones = N - len(empties)
    if stones == 0:
        centre = (R // 2) * C + C // 2
        return divmod(max([centre] + list(nb2[centre]),
                          key=lambda e: (room(e, me), -off_centre(e))), C)
    if stones == 1:
        stone = next(i for i, value in enumerate(b0) if value)
        return divmod(max((e for e in nb1[stone] if b0[e] == 0),
                          key=lambda e: (room(e, me) + room(e, -me),
                                         -off_centre(e))), C)

    root_black_bits = 0
    root_white_bits = 0
    for e, color_value in enumerate(b0):
        if color_value == 1:
            root_black_bits |= cell_bits[e]
        elif color_value == -1:
            root_white_bits |= cell_bits[e]

    me_slot = 0 if me == 1 else 1
    root_bundles = [None] * N

    def lookup_bundle(b, e, black_bits, white_bits):
        dep = score_dependencies[e]
        local_board = black_bits & dep, white_bits & dep
        pc = cell_cache[e]
        bundle = pc.get(local_board)
        if bundle is None:
            if len(pc) >= 2048:
                pc.clear()
            bundle = eval_bundle(b, e)
            pc[local_board] = bundle
        return bundle

    def root_bundle_at(e):
        bundle = root_bundles[e]
        if bundle is None:
            bundle = lookup_bundle(b0, e, root_black_bits, root_white_bits)
            root_bundles[e] = bundle
        return bundle

    nearby = {e for e in empties if any(b0[j] != 0 for j in line_nb2[e])}
    my_wins = [e for e in empties if wins(b0, e, me)]
    if my_wins:
        return divmod(my_wins[0], C)
    opp_wins = [e for e in empties if wins(b0, e, -me)]
    if opp_wins:
        return divmod(max(opp_wins, key=lambda e: root_bundle_at(e)[me_slot][0]), C)

    b_win_cnt, b_max_k, b_destroy = scan_black_windows()
    if b_win_cnt == 0:
        return divmod(max(nearby or empties,
                          key=lambda e: root_bundle_at(e)[me_slot][0]), C)

    def threat_ring(b, col):
        """Empty cells within 2 connected collinear steps of any `col` stone."""
        seen = set()
        for e, value in enumerate(b):
            if value == col:
                for j in line_nb2[e]:
                    if b[j] == 0:
                        seen.add(j)
        return sorted(seen)

    def four_moves(b, col, forced=None):
        """Find moves making a four, including broken fours."""
        cells = (forced,) if forced is not None else threat_ring(b, col)
        fours = []
        for e in cells:
            won, points = line_result(b, e, col)
            if won or points:
                fours.append((e, won, points))
        return fours

    def next_fours_after_pair(parent_fours, att, e_att, e_opp):
        """Exact incremental update of `att` four-moves after b0[e_att]=att
        and b0[e_opp]=-att (rechecks only dirty dependencies + win_peers[e_att])."""
        dirty = cell_bits[e_att] | cell_bits[e_opp]
        kept = {}
        recheck = set()
        for x, wx, px in parent_fours:
            if x == e_att or x == e_opp:
                continue
            if score_dependencies[x] & dirty:
                recheck.add(x)
            else:
                kept[x] = (x, wx, px)
        for x in win_peers[e_att]:
            if b0[x] == 0 and x not in kept:
                recheck.add(x)
        for x in recheck:
            w2, p2 = line_result(b0, x, att)
            if w2 or p2:
                kept[x] = (x, w2, p2)
        return [kept[x] for x in sorted(kept)]

    def filter_opp_fours_quiet(parent_fours, e_me):
        """Exact monotonic update of `-me` four-moves after placing `me` at `e_me`
        (adding `me` cannot create any new `-me` fours)."""
        ebit = cell_bits[e_me]
        out = []
        for x, wx, px in parent_fours:
            if x == e_me:
                continue
            if score_dependencies[x] & ebit:
                w2, p2 = line_result(b0, x, -me)
                if w2 or p2:
                    out.append((x, w2, p2))
            else:
                out.append((x, wx, px))
        return out

    def update_opp_fours_counter(parent_fours, e_me1, blk_opp, e_me2):
        """Exact incremental update of `-me` four-moves after placing `me` at
        e_me1, `-me` at blk_opp, and `me` at e_me2."""
        dirty = cell_bits[e_me1] | cell_bits[blk_opp] | cell_bits[e_me2]
        kept = {}
        recheck = set()
        for x, wx, px in parent_fours:
            if x == e_me1 or x == blk_opp or x == e_me2:
                continue
            if score_dependencies[x] & dirty:
                recheck.add(x)
            else:
                kept[x] = (x, wx, px)
        for x in win_peers[blk_opp]:
            if b0[x] == 0 and x not in kept:
                recheck.add(x)
        for x in recheck:
            w2, p2 = line_result(b0, x, -me)
            if w2 or p2:
                kept[x] = (x, w2, p2)
        return [kept[x] for x in sorted(kept)]

    own_fours = four_moves(b0, me)
    forks = [e for e, _, points in own_fours if len(points) >= 2]
    if forks:
        return divmod(max(forks, key=lambda e: root_bundle_at(e)[0 if me == 1 else 1][0]), C)

    def vcf(att, first_fours, deadline, init_b_bits, init_w_bits):
        """Return (winning_line, timed_out) for this bounded four search."""
        for e, won, points in first_fours:
            if won or len(points) >= 2:
                return (e, {e} | points), False
        if not first_fours:
            return None, False
        placed = []
        failed = {}
        timed_out = False
        att_slot = 0 if att == 1 else 1
        cur_b = init_b_bits
        cur_w = init_w_bits

        def search(depth, fours, forced):
            nonlocal timed_out, cur_b, cur_w
            if time.perf_counter() >= deadline:
                timed_out = True
                return None
            for e, won, points in fours:
                if won or len(points) >= 2:
                    return e, {e} | points
            if depth <= 1 or not fours:
                return None
            tkey = (frozenset(placed), forced)
            if failed.get(tkey, 0) >= depth:
                return None
            ordered = (fours if len(fours) == 1
                       else sorted(
                           fours,
                           key=lambda f: -lookup_bundle(
                               b0, f[0], cur_b, cur_w)[att_slot][0]))
            for e, _, points in ordered:
                if time.perf_counter() >= deadline:
                    timed_out = True
                    return None
                block = next(iter(points))
                b0[e], b0[block] = att, -att
                ebit = cell_bits[e]
                bbit = cell_bits[block]
                if att == 1:
                    cur_b ^= ebit
                    cur_w ^= bbit
                else:
                    cur_w ^= ebit
                    cur_b ^= bbit
                placed.append((e, att))
                placed.append((block, -att))
                won, counters = line_result(b0, block, -att)
                continuation = None
                if not won and len(counters) <= 1:
                    nxt_forced = next(iter(counters), None)
                    nxt_fours = (four_moves(b0, att, nxt_forced)
                                 if nxt_forced is not None
                                 else next_fours_after_pair(fours, att, e, block))
                    continuation = search(depth - 1, nxt_fours, nxt_forced)
                del placed[-2:]
                if att == 1:
                    cur_b ^= ebit
                    cur_w ^= bbit
                else:
                    cur_w ^= ebit
                    cur_b ^= bbit
                b0[e] = b0[block] = 0
                if continuation is not None:
                    return e, {e} | points | continuation[1]
                if timed_out:
                    return None
            failed[tkey] = depth
            return None

        for limit in (2, 3, 4, 6, 8, vcf_depth):
            line = search(limit, first_fours, None)
            if line is not None or timed_out:
                return line, timed_out
        return None, False

    vcf_start = time.perf_counter()
    vcf_end = min(hard_end, vcf_start + vcf_time)
    own_vcf_end = min(vcf_end, vcf_start + vcf_time * my_cfg['own_vcf_share'])
    own_vcf, _ = vcf(me, own_fours, own_vcf_end, root_black_bits, root_white_bits)
    if own_vcf:
        return divmod(own_vcf[0], C)
    opp_fours = four_moves(b0, -me)
    opp_forks = [(e, points) for e, _, points in opp_fours if len(points) >= 2]
    opp_vcf = None
    root_cells = None
    root_prio = {}

    def filter_defences(cands):
        """Fast 1-pass VCF filter over candidate defences.
        Safe here means no refutation found within the tactical check."""
        filter_end = min(hard_end, time.perf_counter() + 0.045)
        verified_safe = set()
        unchecked = set()
        refuted = set()

        def check_opponent_vcf(e, init_opp_fours, b_bits, w_bits):
            line, timed_out = vcf(-me, init_opp_fours,
                                  min(filter_end, time.perf_counter() + 0.015),
                                  b_bits, w_bits)
            if timed_out:
                unchecked.add(e)
            elif line is not None:
                refuted.add(e)
            else:
                verified_safe.add(e)

        for e in sorted(cands, key=lambda x: -root_bundle_at(x)[me_slot][0]):
            if time.perf_counter() >= filter_end:
                unchecked.add(e)
                continue
            b0[e] = me
            ebit = cell_bits[e]
            b1 = root_black_bits | ebit if me == 1 else root_black_bits
            w1 = root_white_bits if me == 1 else root_white_bits | ebit
            _, own_pts = line_result(b0, e, me)
            if own_pts:
                blk = next(iter(own_pts))
                b0[blk] = -me
                won_opp, c_pts = line_result(b0, blk, -me)
                if won_opp or len(c_pts) >= 2:
                    refuted.add(e)
                elif len(c_pts) == 1:
                    cw = next(iter(c_pts))
                    b0[cw] = me
                    won2, own2 = line_result(b0, cw, me)
                    if won2 or own2:
                        verified_safe.add(e)
                    else:
                        bbit = cell_bits[blk]
                        cbit = cell_bits[cw]
                        if me == 1:
                            b2, w2 = b1 | cbit, w1 | bbit
                        else:
                            b2, w2 = b1 | bbit, w1 | cbit
                        check_opponent_vcf(
                            e, update_opp_fours_counter(opp_fours, e, blk, cw),
                            b2, w2)
                    b0[cw] = 0
                else:
                    # Ply 3 is me's turn: leave for MCTS-Solver to handle.
                    verified_safe.add(e)
                b0[blk] = 0
            else:
                check_opponent_vcf(
                    e, filter_opp_fours_quiet(opp_fours, e), b1, w1)
            b0[e] = 0
        return verified_safe, unchecked, refuted

    if opp_forks:
        # A quiet reply has to remove every immediate fork. Against exactly
        # two winning points it can also take either endpoint; against three
        # or more it has to take the fork's move itself.
        blocks = set(empties)
        for e, points in opp_forks:
            blocks.intersection_update({e} | (points if len(points) == 2 else set()))
        v_blk, u_blk, _ = filter_defences(blocks) if blocks else (set(), set(), set())
        if v_blk:
            # Verified safe direct blocks exist (keep any timed-out unchecked
            # blocks at lower priority): avoid unrelated external counter-fours.
            root_cells = v_blk | u_blk
            for e in v_blk:
                root_prio[e] = 2
            for e in u_blk:
                root_prio[e] = 1
        else:
            ext_fours = {e for e, _, _ in own_fours} - blocks
            v_four, u_four, _ = (filter_defences(ext_fours)
                                 if ext_fours else (set(), set(), set()))
            viable = u_blk | v_four | u_four
            if viable:
                root_cells = viable
                for e in v_four:
                    root_prio[e] = 2
                for e in u_blk | u_four:
                    root_prio.setdefault(e, 1)
            elif blocks or ext_fours:
                root_cells = blocks | ext_fours
                for e in blocks:
                    root_prio[e] = 1
            else:
                # Unstoppable multiple forks with no counter-fours: resist on the
                # fork squares instead of wasting iterations on distant corners.
                union = set()
                for e, points in opp_forks:
                    union.add(e)
                    union |= points
                root_cells = union
    else:
        opp_vcf, _ = vcf(-me, opp_fours, vcf_end, root_black_bits, root_white_bits)
        if opp_vcf:
            direct = opp_vcf[1]
            v_dir, u_dir, _ = (filter_defences(direct)
                               if direct else (set(), set(), set()))
            if v_dir:
                root_cells = v_dir | u_dir
                for e in v_dir:
                    root_prio[e] = 2
                for e in u_dir:
                    root_prio[e] = 1
            else:
                ext_fours = {e for e, _, _ in own_fours} - direct
                v_four, u_four, _ = (filter_defences(ext_fours)
                                     if ext_fours else (set(), set(), set()))
                viable = u_dir | v_four | u_four
                if viable:
                    root_cells = viable
                    for e in v_four:
                        root_prio[e] = 2
                    for e in u_dir | u_four:
                        root_prio.setdefault(e, 1)
                else:
                    root_cells = direct | ext_fours
                    for e in direct:
                        root_prio[e] = 1

    # Single root feature scan over nearby (pre-warms root_bundles for MCTS!).
    scan_pool = nearby or set(empties)
    root_evals = {}
    max_mf = max_of = max_ml3 = max_ol3 = max_ml2 = max_ol2 = 0
    my_has_43 = opp_has_43 = opp_has_32 = False
    opp_l3_cells = 0
    opp_killers = []
    for e in scan_pool:
        ev = root_bundle_at(e)[me_slot]
        root_evals[e] = ev
        if ev[1] > max_mf: max_mf = ev[1]
        if ev[2] > max_of: max_of = ev[2]
        if ev[3] > max_ml3: max_ml3 = ev[3]
        if ev[4] > max_ol3: max_ol3 = ev[4]
        if ev[5] > max_ml2: max_ml2 = ev[5]
        if ev[6] > max_ol2: max_ol2 = ev[6]
        if ev[1] >= 1 and ev[3] >= 1: my_has_43 = True
        if ev[2] >= 1 and ev[4] >= 1: opp_has_43 = True
        if ev[4] >= 1:
            opp_l3_cells += 1
            if ev[6] >= 1:
                opp_has_32 = True
        if ev[2] >= 2 or ev[4] >= 2 or (ev[2] >= 1 and ev[4] >= 1):
            opp_killers.append(e)

    # White endgame greedy window extinction: once Black has <= 25 surviving
    # 5-windows, at most 2 stones per window, and no live-3/double-live-2
    # threat, White destroys the most remaining Black windows immediately.
    if (me == -1 and not opp_forks and not opp_vcf
            and b_destroy and b_max_k <= 2
            and max_ol3 == 0 and max_ol2 < 2):
        pick = max(b_destroy,
                   key=lambda e: (b_destroy[e],
                                  root_evals[e][0] if e in root_evals
                                  else root_bundle_at(e)[me_slot][0]))
        return divmod(pick, C)

    # Sound narrow Threat-Space VCT (Four + Live-3 combinations) for Black.
    def live3_threats(b, e, att):
        """Assuming b[e] == att (not a win or four), return (has_threat, blocks)
        where `blocks` is the exact set of quiet cells neutralizing all new
        1-move live-4/double-4 threats through e (empty set => double live-3)."""
        cand_f = set()
        opp = -att
        for _, before, o0, o1, o2, o3, after in win5[e]:
            if b[o0] == opp or b[o1] == opp or b[o2] == opp or b[o3] == opp:
                continue
            if ((before >= 0 and b[before] == att)
                    or (after >= 0 and b[after] == att)):
                continue
            if (b[o0] + b[o1] + b[o2] + b[o3]) * att == 2:
                if b[o0] == 0: cand_f.add(o0)
                if b[o1] == 0: cand_f.add(o1)
                if b[o2] == 0: cand_f.add(o2)
                if b[o3] == 0: cand_f.add(o3)
        if not cand_f:
            return False, None
        blocks = None
        for f in cand_f:
            b[f] = att
            wf, pf = line_result(b, f, att)
            b[f] = 0
            if wf or len(pf) >= 2:
                req = {f} | (pf if len(pf) == 2 else set())
                blocks = req if blocks is None else (blocks & req)
        if blocks is None:
            return False, None
        return True, blocks

    # Universal 1-move Four-Three / Double-Live-3 instant killer for both
    # colors and all plies (avoids full own_crisis MCTS on proven 1-move kills).
    if not opp_forks and not opp_vcf and (my_has_43 or max_ml3 >= 2):
        kill_cands = [e for e, ev in root_evals.items()
                      if (ev[1] >= 1 and ev[3] >= 1) or ev[3] >= 2]
        kill_cands.sort(
            key=lambda e: (1 if (root_evals[e][1] >= 1 and root_evals[e][3] >= 1) else 0,
                           root_evals[e][0]),
            reverse=True)
        for e in kill_cands:
            ev = root_evals[e]
            b0[e] = me
            if ev[1] >= 1 and ev[3] >= 1:
                _, own_pts = line_result(b0, e, me)
                if len(own_pts) == 1:
                    blk = next(iter(own_pts))
                    b0[blk] = -me
                    d_won, d_pts = line_result(b0, blk, -me)
                    proven = (not d_won and not d_pts
                              and any(wf or len(pf) >= 2
                                      for _, wf, pf in four_moves(b0, me)))
                    b0[blk] = 0
                    if proven:
                        b0[e] = 0
                        return divmod(e, C)
            elif ev[3] >= 2:
                has_l3, blocks = live3_threats(b0, e, me)
                if has_l3 and not blocks and not four_moves(b0, -me):
                    b0[e] = 0
                    return divmod(e, C)
            b0[e] = 0

    def vct(att, deadline):
        """Iterative-deepening narrow VCT (depth 2..4 attacker plies, width 6
        at root and 4 below) with exact live-3 blocks, defender counter-four
        soundness checks, and transposition caching. Returns proven winning
        first move or None."""
        placed = []
        failed = {}
        att_slot = 0 if att == 1 else 1
        opp_slot = 1 - att_slot
        cur_b = root_black_bits
        cur_w = root_white_bits
        att_stones = [i for i, v in enumerate(b0) if v == att]
        opp_stones = [i for i, v in enumerate(b0) if v == -att]

        def place_att(e):
            nonlocal cur_b, cur_w
            b0[e] = att
            att_stones.append(e)
            ebit = cell_bits[e]
            if att == 1:
                cur_b ^= ebit
            else:
                cur_w ^= ebit

        def unplace_att(e):
            nonlocal cur_b, cur_w
            b0[e] = 0
            att_stones.pop()
            ebit = cell_bits[e]
            if att == 1:
                cur_b ^= ebit
            else:
                cur_w ^= ebit

        def place_opp(e):
            nonlocal cur_b, cur_w
            b0[e] = -att
            opp_stones.append(e)
            ebit = cell_bits[e]
            if att == 1:
                cur_w ^= ebit
            else:
                cur_b ^= ebit

        def unplace_opp(e):
            nonlocal cur_b, cur_w
            b0[e] = 0
            opp_stones.pop()
            ebit = cell_bits[e]
            if att == 1:
                cur_w ^= ebit
            else:
                cur_b ^= ebit

        def ring_of(stones_list):
            seen = set()
            for s in stones_list:
                for j in line_nb2[s]:
                    if b0[j] == 0:
                        seen.add(j)
            return sorted(seen)

        def vct_fours(col, stones_list):
            out = []
            for e in ring_of(stones_list):
                won, points = line_result(b0, e, col)
                if won or points:
                    out.append((e, won, points))
            return out

        def forcing_cands(forced, width):
            if forced is not None:
                won, pts = line_result(b0, forced, att)
                return [(None, forced, won, pts)]
            cands = []
            at_root = not placed
            for e in ring_of(att_stones):
                won, pts = line_result(b0, e, att)
                if won or len(pts) >= 2:
                    return [(None, e, won, pts)]
                ev = (root_bundle_at(e)[att_slot]
                      if at_root else lookup_bundle(b0, e, cur_b, cur_w)[att_slot])
                if pts or ev[3] >= 1:
                    # Rank by attacker's own offensive forcing power (4-3,
                    # double-3, live-3/four with live-2 springboards) so
                    # unrelated defensive bonuses never evict real killers.
                    key = (1 if (pts and ev[3] >= 1) else 0,
                           1 if ev[3] >= 2 else 0,
                           ev[3] + (1 if pts else 0),
                           ev[5],
                           ev[0])
                    cands.append((key, e, False, pts))
            cands.sort(reverse=True)
            if len(cands) > width:
                del cands[width:]
            return cands

        def search(depth, forced):
            if time.perf_counter() >= deadline:
                return None
            tkey = (frozenset(placed), forced)
            if failed.get(tkey, 0) >= depth:
                return None
            cands = forcing_cands(forced, 6 if not placed else 4)
            if not cands:
                failed[tkey] = depth
                return None
            for _, e, won, pts in cands:
                if won or len(pts) >= 2:
                    return e
            timed = False
            for _, e, _, pts in cands:
                if time.perf_counter() >= deadline:
                    timed = True
                    break
                if pts:
                    # Forcing four: single exact reply by defender.
                    if depth <= 1:
                        continue
                    blk = next(iter(pts))
                    place_att(e)
                    place_opp(blk)
                    placed.append((e, att))
                    placed.append((blk, -att))
                    d_won, d_pts = line_result(b0, blk, -att)
                    ok = False
                    if not d_won and len(d_pts) <= 1:
                        nxt_f = next(iter(d_pts), None)
                        ok = search(depth - 1, nxt_f) is not None
                    del placed[-2:]
                    unplace_opp(blk)
                    unplace_att(e)
                    if ok:
                        return e
                    if time.perf_counter() >= deadline:
                        timed = True
                        break
                else:
                    # Candidate live-3 threat (or forced reply to a defender
                    # counter-four): verify exact live-4 threats and check ALL
                    # quiet blocks + ALL defender counter-fours.
                    place_att(e)
                    has_l3, blocks = live3_threats(b0, e, att)
                    if forced is not None:
                        surv = None
                        for f_cell, wf, pf in vct_fours(att, att_stones):
                            if wf or len(pf) >= 2:
                                req = ({f_cell} if wf else
                                       {f_cell} | (pf if len(pf) == 2 else set()))
                                surv = req if surv is None else (surv & req)
                        if surv is not None:
                            blocks = surv if not has_l3 else (blocks & surv)
                            has_l3 = True
                    if not has_l3:
                        unplace_att(e)
                        continue
                    opp_f = vct_fours(-att, opp_stones)
                    if any(ow or len(op) >= 2 for _, ow, op in opp_f):
                        unplace_att(e)
                        continue
                    def_moves = blocks | {ce for ce, _, _ in opp_f}
                    if not def_moves:
                        # Unblockable double live-3 with zero counter-fours!
                        unplace_att(e)
                        return e
                    if depth <= 1 or len(def_moves) > 6:
                        unplace_att(e)
                        continue
                    placed.append((e, att))
                    ordered_defs = sorted(
                        def_moves,
                        key=lambda d: (d not in blocks,
                                       -lookup_bundle(b0, d, cur_b, cur_w)[opp_slot][0]))
                    all_beaten = True
                    for d in ordered_defs:
                        if time.perf_counter() >= deadline:
                            timed = True
                            all_beaten = False
                            break
                        place_opp(d)
                        placed.append((d, -att))
                        d_won, d_pts = line_result(b0, d, -att)
                        if d_won or len(d_pts) >= 2:
                            beat = False
                        elif len(d_pts) == 1:
                            nxt_f = next(iter(d_pts))
                            beat = search(depth - 1, nxt_f) is not None
                        else:
                            beat = search(depth - 1, None) is not None
                        placed.pop()
                        unplace_opp(d)
                        if not beat:
                            if time.perf_counter() >= deadline:
                                timed = True
                            all_beaten = False
                            break
                    placed.pop()
                    unplace_att(e)
                    if all_beaten:
                        return e
            if not timed:
                failed[tkey] = depth
            return None

        for limit in (2, 3, 4):
            if time.perf_counter() >= deadline:
                break
            res = search(limit, None)
            if res is not None:
                return res
        return None

    if (me == 1 and not opp_forks and not opp_vcf
            and stones >= 6
            and (max_ml3 >= 1 or (stones <= 50 and max_mf >= 1))):
        vct_res = vct(me, min(hard_end, time.perf_counter() + vct_time))
        if vct_res is not None:
            return divmod(vct_res, C)

    # Dynamic root-computed rollout base value (draw = White win).
    if me == 1:
        b_ratio = b_win_cnt / max(1, total_win5)
        cutoff_black = 0.24 + 0.18 * min(1.0, b_ratio)
    else:
        cutoff_black = 0.40
    c_uct = my_cfg['c_uct']

    # --- Root candidate ordering, anti-fork shield & immediate exits -----
    if root_cells is None:
        root_untried = sorted(scan_pool, key=lambda e: (root_evals[e][0], -e))
        if not root_untried:
            return divmod(empties[0], C)
        if len(root_untried) == 1 or root_evals[root_untried[-1]][0] == 0.0:
            return divmod(root_untried[-1], C)
        # Monotonic 1-ply Anti-Fork Shield (skipped when opp_killers is empty):
        # placing `me` cannot create new opponent threats, so re-evaluating
        # only `opp_killers` separates true direct blocks (even those that also
        # make a counter-four) from unrelated corner dead fours.
        if opp_killers:
            top_cands = root_untried[-20:]
            top_set = set(top_cands)
            for x in opp_killers:
                if x not in top_set:
                    top_cands.append(x)
            direct_safe = []
            four_only = []
            for e in top_cands:
                e_bit = cell_bits[e]
                b_e = root_black_bits | e_bit if me == 1 else root_black_bits
                w_e = root_white_bits if me == 1 else root_white_bits | e_bit
                b0[e] = me
                blocks_all = True
                for x in opp_killers:
                    if x == e:
                        continue
                    if not (score_dependencies[x] & e_bit):
                        blocks_all = False
                        break
                    ev_x = lookup_bundle(b0, x, b_e, w_e)[me_slot]
                    if (ev_x[2] >= 2 or ev_x[4] >= 2
                            or (ev_x[2] >= 1 and ev_x[4] >= 1)):
                        blocks_all = False
                        break
                if blocks_all:
                    direct_safe.append(e)
                else:
                    _, own_pts = line_result(b0, e, me)
                    if own_pts:
                        ev_e = root_evals.get(e)
                        clean_43 = False
                        if (ev_e is not None and ev_e[1] >= 1 and ev_e[3] >= 1
                                and len(own_pts) == 1):
                            blk = next(iter(own_pts))
                            b0[blk] = -me
                            d_won, d_pts = line_result(b0, blk, -me)
                            b0[blk] = 0
                            clean_43 = (not d_won and not d_pts)
                        if clean_43:
                            direct_safe.append(e)
                        else:
                            four_only.append(e)
                b0[e] = 0
            if direct_safe:
                if len(direct_safe) == 1:
                    return divmod(direct_safe[0], C)
                root_untried = sorted(
                    direct_safe, key=lambda e: (root_evals[e][0], -e))
            elif four_only:
                pool_s = set(four_only) | set(opp_killers)
                root_untried = sorted(
                    pool_s, key=lambda e: (root_evals[e][0], -e))
        if len(root_untried) == 1:
            return divmod(root_untried[0], C)
        s1 = root_evals[root_untried[-1]][0]
        s2 = root_evals[root_untried[-2]][0] if len(root_untried) >= 2 else 0.0
    else:
        if len(root_cells) == 1:
            return divmod(next(iter(root_cells)), C)
        root_untried = sorted(
            root_cells,
            key=lambda e: (root_prio.get(e, 0),
                           root_evals[e][0] if e in root_evals
                           else root_bundle_at(e)[me_slot][0], -e))
        s1 = s2 = 0.0

    # --- Four-tier Pulse MCTS Control ------------------------------------
    opp_crisis = bool(opp_forks or opp_vcf or max_ol3 >= 2 or opp_has_43)
    own_crisis = bool(max_ml3 >= 2 or my_has_43)
    if opp_crisis or own_crisis:
        root_width, tree_width, rollout_depth = 12, 6, 16
        max_iters = 400 if me == -1 else 360
        budget = 0.45 if me == -1 else 0.38
    else:
        is_tactical = (
            (stones >= 6 and (max_ml3 >= 1
                              or (stones <= 38 and max_ml2 >= 2)
                              or opp_has_32 or max_ol2 >= 2))
            if me == 1 else
            (stones >= 6 and (max_ol2 >= 2 or opp_has_32 or opp_l3_cells >= 4)))
        if (not is_tactical and max_ol3 == 0 and max_ol2 < 2
                and s1 >= 1.8 * max(s2, 1.0)):
            root_width, tree_width, rollout_depth = 3, 3, 10
            max_iters = 24
            budget = 0.025
        elif is_tactical:
            root_width, tree_width, rollout_depth = 10, 5, 14
            max_iters = 180 if me == 1 else 150
            budget = 0.16 if me == 1 else 0.13
        else:
            root_width, tree_width, rollout_depth = 6, 4, 12
            max_iters = 40
            budget = 0.035
    move_end = min(hard_end, time.perf_counter() + budget)
    init_visits = 1 if max_iters <= 80 else 2
    tree_cap = 20 if max_iters > 40 else max(tree_width + 4, 12)

    root_r1 = [e for e in empties if any(b0[j] != 0 for j in nb1[e])]
    root_p1 = [-1] * N
    for idx_r1, e in enumerate(root_r1):
        root_p1[e] = idx_r1
        if root_bundles[e] is None:
            root_bundles[e] = lookup_bundle(
                b0, e, root_black_bits, root_white_bits)

    def quick_leaf_black_prob(b, r1_list, col_to_move,
                              black_bits, white_bits, changed_bits):
        """Aggregate leaf tactical scores using changed-bits root fast-path
        and the unified per-cell local bitmask cache."""
        if not r1_list:
            return cutoff_black
        b_wins = w_wins = 0
        b_max = w_max = 0.0
        b_tot = w_tot = 0.0
        deps = score_dependencies
        rb = root_bundles
        cc = cell_cache
        for e in r1_list:
            dep = deps[e]
            if not (changed_bits & dep):
                bundle = rb[e]
                if bundle is None:
                    bundle = lookup_bundle(b, e, root_black_bits, root_white_bits)
                    rb[e] = bundle
            else:
                local_board = black_bits & dep, white_bits & dep
                pc = cc[e]
                bundle = pc.get(local_board)
                if bundle is None:
                    if len(pc) >= 2048:
                        pc.clear()
                    bundle = eval_bundle(b, e)
                    pc[local_board] = bundle
            e_bwin, e_wwin, bs, ws = bundle[2]
            if e_bwin:
                b_wins += 1
            if e_wwin:
                w_wins += 1
            if bs > 0.0:
                b_tot += bs
                if bs > b_max:
                    b_max = bs
            if ws > 0.0:
                w_tot += ws
                if ws > w_max:
                    w_max = ws

        if col_to_move == 1:
            if b_wins >= 1:
                return 0.97
            if w_wins >= 2:
                return 0.03
            tb, tw = 1.25, 1.0
        else:
            if w_wins >= 1:
                return 0.03
            if b_wins >= 2:
                return 0.97
            tb, tw = 1.0, 1.25

        diff = tb * (b_max + 0.25 * b_tot) - tw * (w_max + 0.25 * w_tot)
        t = diff / (2600.0 + abs(diff))
        if t >= 0.0:
            return cutoff_black + (0.95 - cutoff_black) * t
        return cutoff_black + (cutoff_black - 0.05) * t

    class Node:
        __slots__ = ('move', 'untried', 'children', 'visits', 'value', 'result')
        def __init__(self, move, untried=None, prior=0.5):
            self.move = move
            self.untried = untried
            self.children = []
            self.visits = init_visits
            self.value = self.visits * prior
            self.result = None

    def r1_place(r1, p1, b, e):
        """Incrementally update the O(1)-indexed 1-ring empty list after placing at e."""
        pos_e = p1[e]
        if pos_e >= 0:
            last = r1.pop()
            if last != e:
                r1[pos_e] = last
                p1[last] = pos_e
            p1[e] = -1
        for j in nb1[e]:
            if b[j] == 0 and p1[j] < 0:
                p1[j] = len(r1)
                r1.append(j)

    class Position:
        __slots__ = ('board', 'nearby', 'r1', 'p1', 'remaining', 'forced',
                     'black_bits', 'white_bits', 'changed_bits')
        def __init__(self):
            self.board = b0[:]
            self.nearby = nearby.copy()
            self.r1 = root_r1[:]
            self.p1 = root_p1[:]
            self.remaining = len(empties)
            self.forced = None
            self.black_bits = root_black_bits
            self.white_bits = root_white_bits
            self.changed_bits = 0

        def play(self, e, col):
            """Apply a tree move (updates collinear line_nb2 tree pool and nb1 leaf pool)."""
            b = self.board
            b[e] = col
            self.remaining -= 1
            won, points = line_result(b, e, col)
            if won:
                return col
            if self.remaining == 0:
                return -1
            if self.forced is not None and e != self.forced:
                return -col
            if len(points) >= 2:
                return col
            ebit = cell_bits[e]
            if col == 1:
                self.black_bits |= ebit
            else:
                self.white_bits |= ebit
            self.changed_bits |= ebit
            self.forced = next(iter(points), None)
            nb_set = self.nearby
            nb_set.discard(e)
            for j in line_nb2[e]:
                if b[j] == 0:
                    nb_set.add(j)
            r1_place(self.r1, self.p1, b, e)
            return None

        def moves(self, col):
            """Threat-aware move ordering capped to tree_cap candidates."""
            if self.forced is not None:
                return [self.forced]
            b = self.board
            pool = self.nearby
            if not pool:
                return [e for e, value in enumerate(b) if value == 0]
            scored = []
            my_dbl = None
            my_dbl_s = -1.0
            has_opp_dbl = False
            slot = 0 if col == 1 else 1
            bbits = self.black_bits
            wbits = self.white_bits
            cbits = self.changed_bits
            deps = score_dependencies
            rb = root_bundles
            cc = cell_cache
            for e in pool:
                dep = deps[e]
                if not (cbits & dep):
                    bundle = rb[e]
                    if bundle is None:
                        bundle = lookup_bundle(
                            b, e, root_black_bits, root_white_bits)
                        rb[e] = bundle
                else:
                    local_board = bbits & dep, wbits & dep
                    pc = cc[e]
                    bundle = pc.get(local_board)
                    if bundle is None:
                        if len(pc) >= 2048:
                            pc.clear()
                        bundle = eval_bundle(b, e)
                        pc[local_board] = bundle
                s, mf, of, _, _, _, _ = bundle[slot]
                if mf >= 2 and s > my_dbl_s:
                    my_dbl, my_dbl_s = e, s
                if of >= 2:
                    has_opp_dbl = True
                scored.append((s, -e, e, mf, of))
            if my_dbl is not None:
                return [my_dbl]
            if has_opp_dbl:
                # Opponent has an active live three: narrow strictly to exact
                # blocking squares (of >= 1) and counter-fours (mf >= 1).
                crit = [item for item in scored if item[3] >= 1 or item[4] >= 1]
                if crit:
                    crit.sort()
                    return [item[2] for item in crit[-tree_cap:]]
            scored.sort()
            return [item[2] for item in scored[-tree_cap:]]

        def rollout(self, col):
            """Resolve any immediate forced reply chain first (eliminating
            dead-four score inflation), then directly evaluate the resulting
            quiet leaf with quick_leaf_black_prob."""
            b = self.board
            r1 = self.r1
            p1 = self.p1
            rem = self.remaining
            forced = self.forced
            steps_left = rollout_depth
            black_bits = self.black_bits
            white_bits = self.white_bits
            changed_bits = self.changed_bits
            while forced is not None and steps_left > 0:
                e = forced
                b[e] = col
                ebit = cell_bits[e]
                if col == 1:
                    black_bits |= ebit
                else:
                    white_bits |= ebit
                changed_bits |= ebit
                rem -= 1
                steps_left -= 1
                won, points = line_result(b, e, col)
                if won:
                    return 1.0 if col == 1 else 0.0
                if rem == 0:
                    return 0.0
                if len(points) >= 2:
                    return 1.0 if col == 1 else 0.0
                forced = next(iter(points), None)
                r1_place(r1, p1, b, e)
                col = -col
            return quick_leaf_black_prob(
                b, r1, col, black_bits, white_bits, changed_bits)

    root = Node(None, root_untried)
    mcts_start = time.perf_counter()
    iters = 0
    while root.result is None and iters < max_iters:
        if (iters & 15) == 0 and iters > 0:
            now = time.perf_counter()
            if now >= move_end:
                break
            live_root = [c for c in root.children if c.result != -me]
            if len(live_root) == 1 and not root.untried:
                break
            if (len(live_root) >= 2
                    and (len(root.children) >= root_width
                         or not root.untried)):
                v1 = v2 = 0
                q1 = q2 = 0.0
                for c in live_root:
                    v = c.visits
                    q = c.value / v
                    if v > v1 or (v == v1 and q > q1):
                        v2, q2 = v1, q1
                        v1, q1 = v, q
                    elif v > v2 or (v == v2 and q > q2):
                        v2, q2 = v, q
                rate = iters / max(now - mcts_start, 1e-6)
                rem = min(max_iters - iters,
                          int(rate * max(0.0, move_end - now)))
                if iters >= 32 and v1 - v2 > rem:
                    break
                if (iters >= 64 and v1 - v2 > 0.70 * rem
                        and q1 >= q2 - 0.02):
                    break
        iters += 1

        pos = Position()
        node, col = root, me
        path = [(node, col)]
        while node.result is None:
            if node.untried is None:
                node.untried = pos.moves(col)
            live = [child for child in node.children if child.result != -col]
            width = root_width if node is root else tree_width
            if node.untried and (len(node.children) < width or not live):
                # Widen when the explored candidates all lose. Delay the
                # solver's loss result until no viable replies are left.
                span = min(width, len(node.children) + len(node.untried))
                rank = min(len(node.children), span - 1)
                prior = 0.5 + 0.15 * (1 - 2 * rank / max(1, span - 1))
                child = Node(node.untried.pop(), prior=prior)
                node.children.append(child)
                child.result = pos.play(child.move, col)
                node, col = child, -col
                path.append((node, col))
                break
            if not live:
                node.result = -col
                break
            nv = node.visits
            log_visits = log_tbl[nv] if nv < 4096 else float(np.log(nv))
            best_child = None
            best_uct = -1.0
            for k in live:
                u = k.value / k.visits + c_uct * (log_visits / k.visits) ** 0.5
                if u > best_uct:
                    best_uct = u
                    best_child = k
            if best_child.result is None:
                pos.play(best_child.move, col)
            node, col = best_child, -col
            path.append((node, col))

        if node.result is not None:
            black_prob = 1.0 if node.result == 1 else 0.0
        else:
            black_prob = pos.rollout(col)
        for node, col in reversed(path):
            if node.result is None and node.children:
                if any(child.result == col for child in node.children):
                    node.result = col
                elif not node.untried and all(child.result == -col for child in node.children):
                    node.result = -col
            node.visits += 1
            node.value += black_prob if col == -1 else (1.0 - black_prob)

    if not root.children:
        pick = root.untried[-1] if root.untried else empties[0]
    else:
        live = [c for c in root.children if c.result != -me]
        if live:
            pick = max(live, key=lambda c: (c.result == me, c.visits)).move
        else:
            # Every tried root move is proven lost: prefer any remaining untried
            # candidate before falling back to the toughest lost child.
            pick = (root.untried[-1] if root.untried else
                    max(root.children, key=lambda c: (c.visits, c.value)).move)

    r, c = divmod(pick, C)
    ###########################################################################
    return r, c

### TODO
def check_result(state):
    """ Given the current state=(board, edgeH, edgeV),
        this function checks if a player has already won the game.
        
        This function returns (gameover, winning_line).
        
        gameover: bool
            * True if a player has won or the game ends in a draw.
            * False if the game has not yet ended.
        
        winning_line: a 5*2 NumPy array
            * The positions (r, c) of the five stones that make a player win.
            * If no one wins (yet), its 10 elements are all -1.
            
        You can write between the two rows of #.
    """
    ###########################################################################

    board, edgeH, edgeV = state
    rows, cols = board.shape
    no_line = np.full((5, 2), -1, dtype=int)

    def connected(r, c, nr, nc):
        if r == nr:
            return bool(edgeH[r, min(c, nc)])
        if c == nc:
            return bool(edgeV[min(r, nr), c])
        return True  # Both diagonal directions are always connected.

    for r in range(rows):
        for c in range(cols):
            color = board[r, c]
            if color == 0:
                continue
            for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                pr, pc = r - dr, c - dc
                # Only start at the beginning of a maximal connected run.
                if (0 <= pr < rows and 0 <= pc < cols
                        and board[pr, pc] == color
                        and connected(pr, pc, r, c)):
                    continue
                length = 1
                nr, nc = r, c
                while True:
                    rr, cc = nr + dr, nc + dc
                    if not (0 <= rr < rows and 0 <= cc < cols):
                        break
                    if board[rr, cc] != color or not connected(nr, nc, rr, cc):
                        break
                    length += 1
                    nr, nc = rr, cc
                if length == 5:
                    line = np.array([(r + k * dr, c + k * dc)
                                     for k in range(5)], dtype=int)
                    return True, line

    # A win on the final empty point takes precedence over a draw.
    return bool(np.all(board != 0)), no_line

    ###########################################################################
    return False, np.ones((5, 2)) * -1

### TODO
def main(human_color):
    """ This function is the cornerstone of the program.
        In short, it creates a game window, initializes the game,
        and updates the game according to two players' movements.
        
        If human_color = +1, you are Black, and the computer is White.
        If human_color = -1, you are White, and the computer is Black.
        Otherwise, the window is closed.
       (Optionally, it shows a game between the computer and itself.)
        
        The computer places its stones according to best_move(state, color).
        
        Several variables (running, gameover, congratulated, previous_move)
        have been defined for you.
        You must update them according to the progress of the game.
        
        You can write between the two rows of #.
    """
    pg.init()
    board = np.zeros((NUM_OF_ROWS, NUM_OF_COLS)).astype(int)

    random = np.random.random
    edgeH = random((NUM_OF_ROWS, NUM_OF_COLS-1)) < CONNECTIVITY_HORIZONTAL
    edgeV = random((NUM_OF_ROWS-1, NUM_OF_COLS)) < CONNECTIVITY_VERTICAL

    state = (board, edgeH, edgeV)
    surface = draw_board(state)
    
    running = True # turns False once you try to close the game window
    gameover = False # turns True once the game has ended
    congratulated = False # turns True once the game result is printed
    
    previous_move = None # after the first move, it stores the position
                         # (r, c) at which a stone has just been placed
    
    ###########################################################################   

    turn = +1
    clock = pg.time.Clock()
    # Optional task (h): any other human_color shows a game between the
    # computer and itself. Moves are at least SELF_PLAY_PAUSE seconds apart
    # so that the game can be followed; the window can be closed any time.
    self_play = human_color not in (+1, -1)
    SELF_PLAY_PAUSE = 0.4
    next_move_at = 0.0

    def place_stone(r, c):
        nonlocal previous_move, gameover, congratulated, turn
        board[r, c] = turn
        if previous_move is not None:
            pr, pc = previous_move
            draw_stone(surface, pr, pc, int(board[pr, pc]), highlight=False)
        draw_stone(surface, r, c, turn, highlight=True)
        previous_move = (r, c)
        gameover, winning_line = check_result(state)
        if gameover and not congratulated:
            winner = 0
            if winning_line[0, 0] >= 0:
                wr, wc = winning_line[0]
                winner = int(board[wr, wc])
                for wr, wc in winning_line:
                    draw_stone(surface, int(wr), int(wc), winner, highlight=True)
            print_result(surface, winner)
            congratulated = True
        turn = -turn

    while running:
        events = pg.event.get()
        # Closing takes precedence over every queued click or computer move.
        if any(event.type == pg.QUIT for event in events):
            running = False
            break
        if gameover:
            clock.tick(60)
            continue

        if turn == human_color:
            for event in events:
                if event.type != pg.MOUSEBUTTONDOWN or event.button != 1:
                    continue
                x, y = event.pos
                r = int(round((y - PAD_y) / SEP_y))
                c = int(round((x - PAD_x) / SEP_x))
                if (0 <= r < board.shape[0] and 0 <= c < board.shape[1]
                        and board[r, c] == 0):
                    place_stone(r, c)
                    # One event batch may contain several clicks. Only one
                    # human move is accepted before the computer's reply.
                    break
        else:
            if self_play and time.perf_counter() < next_move_at:
                clock.tick(60)
                continue
            r, c = best_move(state, turn)
            events = pg.event.get()
            if any(event.type == pg.QUIT for event in events):
                running = False
                break
            # Discard clicks made while the computer was thinking.
            r, c = int(r), int(c)
            if not (0 <= r < board.shape[0] and 0 <= c < board.shape[1]
                    and board[r, c] == 0):
                empty = np.argwhere(board == 0)
                if len(empty) == 0:
                    gameover = True
                    if not congratulated:
                        print_result(surface, 0)
                        congratulated = True
                    continue
                r, c = map(int, empty[0])
            place_stone(r, c)
            next_move_at = time.perf_counter() + SELF_PLAY_PAUSE
        clock.tick(60)

    ###########################################################################
    
    pg.quit()
    return state

if __name__ == '__main__':
    
    SEED = 5002 # used to initalize board; you can change it
    WINDOW_CAPTION += f' (seed: {SEED})'
    
    np.random.seed(SEED)
    state = main(human_color=+1)