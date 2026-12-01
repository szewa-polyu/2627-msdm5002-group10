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

    t_start = time.perf_counter()
    # Seconds of search per move (must stay below 5). White searches longer:
    # a full board is White's win, so its defence must hold. Black rarely
    # wins either way, and a 1-1 match goes to the side that thought less.
    TIME_LIMIT = {+1: 1.0, -1: 3.0}[int(color)]
    ROOT_K = 15      # children kept at the root after heuristic pruning
    TOP_K = 10       # children kept per deeper tree node
    C_UCT = 0.9      # exploration constant of UCT
    ROLLOUT_DEPTH = 40 # plies simulated before a rollout is cut off
    CUTOFF_BLACK = 0.4 # value of an unfinished rollout for Black; a full
                       # board counts as White's win, so White gets 0.6
    VCF_DEPTH = 12     # max fours in a VCF sequence
    VCF_TIME = 0.4     # seconds for each of our and the opponent's VCF search
    VCT_TIME = {+1: 0.6, -1: 0.3} # seconds for our VCT search; Black must
                                  # attack (a full board is White's win)
    OPP_VCT_TIME = 0.3 # seconds for searching the opponent's VCT
    VCT_DEPTH = 10     # max threat moves (fours and threes) in a VCT
    VCT_THREES = 3     # max threes in a VCT
    VCT_THREES_K = 8   # threes tried per VCT node, best first
    VCT_COUNTER = 2    # defender counter-fours followed per three
    DEFEND_TIME = 0.8  # seconds for checking defences against a VCF

    board0, edgeH, edgeV = state
    R, C = board0.shape
    N = R * C
    me = int(color)
    b0 = [int(v) for v in board0.flatten()] # private copy, never board0

    # --- Board geometry --------------------------------------------------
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
                    linked = True # diagonals are always connected
                if linked:
                    nxt[d][r * C + c] = rr * C + cc

    def ring(radius):
        """Neighbour lists within Chebyshev distance `radius`."""
        out = []
        for r in range(R):
            for c in range(C):
                out.append([rr * C + cc
                            for rr in range(max(0, r - radius),
                                            min(R, r + radius + 1))
                            for cc in range(max(0, c - radius),
                                            min(C, c + radius + 1))
                            if (rr, cc) != (r, c)])
        return out
    nb1, nb2 = ring(1), ring(2)

    # --- Fast local rules (only look at lines through one cell) ----------
    def wins(b, e, col):
        """True if placing col on empty cell e makes exactly five."""
        for a in range(4):
            n = 1
            j = nxt[2*a][e]
            while j >= 0 and b[j] == col:
                n += 1
                j = nxt[2*a][j]
            j = nxt[2*a+1][e]
            while j >= 0 and b[j] == col:
                n += 1
                j = nxt[2*a+1][j]
            if n == 5:
                return True
        return False

    def new_threats(b, i, col):
        """Winning points for col created by its stone at i. Such a point
        must be the first empty cell reached from i through col's stones."""
        out = []
        for d in range(8):
            j = nxt[d][i]
            while j >= 0 and b[j] == col:
                j = nxt[d][j]
            if j >= 0 and b[j] == 0 and wins(b, j, col):
                out.append(j)
        return out

    def valid(b, pts, col):
        return [e for e in pts if b[e] == 0 and wins(b, e, col)]

    WEIGHT = {1: (0, 2, 6), 2: (0, 20, 120), 3: (0, 150, 2500),
              4: (0, 3000, 20000)}
    def score(b, e, col):
        """Static value of playing col at e: own lines + blocked lines."""
        s = 0
        for who, w in ((col, 1.0), (-col, 0.8)):
            for a in range(4):
                n, ends = 1, 0
                for d in (2*a, 2*a+1):
                    j = nxt[d][e]
                    while j >= 0 and b[j] == who:
                        n += 1
                        j = nxt[d][j]
                    if j >= 0 and b[j] == 0:
                        ends += 1
                if n == 5:
                    s += 1e6 * w
                elif n < 5:
                    s += WEIGHT[n][ends] * w
        return s

    def double_threat_points(b, col, cells):
        """Cells where col would create two or more winning points."""
        out = []
        for e in cells:
            b[e] = col
            if len(set(new_threats(b, e, col))) >= 2:
                out.append(e)
            b[e] = 0
        return out

    def near_empty(b, nb):
        return [e for e in range(N) if b[e] == 0
                and any(b[j] != 0 for j in nb[e])]

    def to_rc(i):
        return int(i // C), int(i % C)

    # --- VCF: victory by continuous fours --------------------------------
    def reach_cells(b, col, steps):
        """Empty cells up to `steps` steps from a stone of col along a
        connected line made only of empty cells."""
        cells = set()
        for s in range(N):
            if b[s] == col:
                for d in range(8):
                    j, k = nxt[d][s], 0
                    while j >= 0 and b[j] == 0 and k < steps:
                        cells.add(j)
                        j, k = nxt[d][j], k + 1
        return cells

    def four_moves(b, col):
        """[(e, winning points)] for every e where col makes a four.
        e is next to a stone of col, or two steps away across an empty
        cell (as in X X X _ e), along a connected line."""
        out = []
        for e in reach_cells(b, col, 2):
            b[e] = col
            th = set(new_threats(b, e, col))
            b[e] = 0
            if th:
                out.append((e, th))
        return out

    # Set when a VCF/VCT search stops at its deadline, so that "no win
    # found" can be told apart from "no win exists".
    timed_out = [False]

    def vcf(b, att, deadline):
        """Search a sequence of fours that forces a win for att, assuming
        att is to move and the defender has no winning point. Returns
        [(four, forced_block), ...] ending with (double_four, -1), or None.
        A defender block that creates its own winning point ends a line."""
        failed = set()
        placed = []

        def search(depth):
            if time.perf_counter() > deadline:
                timed_out[0] = True
                return None
            key = frozenset(placed)
            if key in failed:
                return None
            fours = four_moves(b, att)
            for e, th in fours:
                if len(th) >= 2:
                    return [(e, -1)]
            if depth > 0:
                fours.sort(key=lambda f: -score(b, f[0], att))
                for e, th in fours:
                    w = next(iter(th))
                    b[e], b[w] = att, -att
                    placed.extend(((e, att), (w, -att)))
                    res = None
                    if not new_threats(b, w, -att):
                        res = search(depth - 1)
                    del placed[-2:]
                    b[e] = b[w] = 0
                    if res is not None:
                        return [(e, w)] + res
            failed.add(key)
            return None

        return search(VCF_DEPTH)

    # --- VCT: victory by continuous threats (fours and threes) -----------
    def win_points(b, col):
        """Winning points of col (always next to one of its stones)."""
        out = set()
        for s in range(N):
            if b[s] == col:
                for d in range(8):
                    j = nxt[d][s]
                    if j >= 0 and b[j] == 0 and wins(b, j, col):
                        out.add(j)
        return out

    def threats_if(b, e, col):
        """Distinct winning points col would get by playing e."""
        b[e] = col
        th = set(new_threats(b, e, col))
        b[e] = 0
        return th

    def line_cells(b, e, col):
        """Empty cells within four steps of e on its connected lines."""
        out = []
        for d in range(8):
            j, k = nxt[d][e], 0
            while j >= 0 and k < 4 and b[j] != -col:
                if b[j] == 0:
                    out.append(j)
                j, k = nxt[d][j], k + 1
        return out

    def three_moves(b, col, four_cells):
        """Cells (other than fours) after which col has a double-four
        point, i.e. moves that threaten an unstoppable four."""
        out = []
        for e in reach_cells(b, col, 3):
            if e in four_cells:
                continue
            b[e] = col
            if any(len(threats_if(b, x, col)) >= 2
                   for x in line_cells(b, e, col)):
                out.append(e)
            b[e] = 0
        return out

    def vct(b, att, deadline):
        """Search a forced win for att made of fours and threes, where a
        three threatens a double four on the next move. Returns att's first
        move or -1. Assumes att is to move and nobody has a winning point.

        Against a three the defender may take a double-four point or one of
        the winning points it would create (the only cells that stop it),
        or play counter-fours, which att must block. A defence that is also
        a four, or more counter-fours than VCT_COUNTER, counts as a refutation,
        so a reported win is never based on an unchecked defence."""
        dfn = -att
        failed = {}
        placed = []

        def att_node(depth, threes):
            if time.perf_counter() > deadline:
                timed_out[0] = True
                return -1
            key = frozenset(placed)
            if failed.get(key, (-1, -1)) >= (depth, threes):
                return -1
            fours = four_moves(b, att)
            for e, th in fours:
                if len(th) >= 2:
                    return e
            if depth > 0:
                fours.sort(key=lambda f: -score(b, f[0], att))
                for e, th in fours:
                    w = next(iter(th))
                    b[e], b[w] = att, dfn
                    placed.extend(((e, att), (w, dfn)))
                    ok = (not new_threats(b, w, dfn)
                          and att_node(depth - 1, threes) >= 0)
                    del placed[-2:]
                    b[e] = b[w] = 0
                    if ok:
                        return e
                if threes > 0:
                    tries = three_moves(b, att, {e for e, th in fours})
                    tries.sort(key=lambda e: -score(b, e, att))
                    for e in tries[:VCT_THREES_K]:
                        b[e] = att
                        placed.append((e, att))
                        ok = def_node(depth - 1, threes - 1, VCT_COUNTER)
                        placed.pop()
                        b[e] = 0
                        if ok:
                            return e
            failed[key] = (depth, threes)
            return -1

        def def_node(depth, threes, counters):
            """Defender to move after a three. True if att still wins."""
            if time.perf_counter() > deadline:
                timed_out[0] = True
                return False
            if win_points(b, dfn):
                return False
            att_wins = win_points(b, att)
            if len(att_wins) >= 2:
                return True
            if att_wins:
                # The defender must block att's four first.
                w = att_wins.pop()
                b[w] = dfn
                placed.append((w, dfn))
                ok = (not new_threats(b, w, dfn)
                      and att_node(depth, threes) >= 0)
                placed.pop()
                b[w] = 0
                return ok
            dbl = [(e, th) for e, th in four_moves(b, att) if len(th) >= 2]
            if not dbl:
                return False
            counter = four_moves(b, dfn)
            if counter and (counters == 0
                            or any(len(th) >= 2 for e, th in counter)):
                return False
            replies = set()
            for e, th in dbl:
                replies.add(e)
                replies |= th
            for x in replies:
                b[x] = dfn
                placed.append((x, dfn))
                if new_threats(b, x, dfn):
                    ok = False # the defence is also a four
                elif any(b[e] == 0 and len(threats_if(b, e, att)) >= 2
                         for e, th in dbl):
                    ok = True  # x did not stop every double four
                else:
                    ok = att_node(depth, threes) >= 0
                placed.pop()
                b[x] = 0
                if not ok:
                    return False
            for f, th in counter:
                w = next(iter(th))
                b[f], b[w] = dfn, att
                placed.extend(((f, dfn), (w, att)))
                ok = def_node(depth, threes, counters - 1)
                del placed[-2:]
                b[f] = b[w] = 0
                if not ok:
                    return False
            return True

        return att_node(VCT_DEPTH, VCT_THREES)

    # --- Rules applied before searching ----------------------------------
    if all(v == 0 for v in b0):
        return R // 2, C // 2

    cand0 = near_empty(b0, nb2)
    if not cand0:
        cand0 = [e for e in range(N) if b0[e] == 0]
    my_wins = [e for e in cand0 if wins(b0, e, me)]
    if my_wins:                                  # rule 1: win now
        return to_rc(my_wins[0])
    opp_wins = [e for e in cand0 if wins(b0, e, -me)]
    if opp_wins:                                 # rule 2: block a five
        return to_rc(max(opp_wins, key=lambda e: score(b0, e, me)))
    my_double = double_threat_points(b0, me, cand0)
    if my_double:                                # rule 3: unstoppable four
        return to_rc(max(my_double, key=lambda e: score(b0, e, me)))

    my_vcf = vcf(b0, me, t_start + VCF_TIME)
    if my_vcf:                                   # rule 4: forced win by fours
        return to_rc(my_vcf[0][0])
    my_vct = vct(b0, me, time.perf_counter() + VCT_TIME[me])
    if my_vct >= 0:                              # rule 5: by fours and threes
        return to_rc(my_vct)

    # Rule 6: if the opponent threatens a double four, a VCF or a VCT,
    # search only the critical cells after which that threat is gone.
    opp_double = double_threat_points(b0, -me, cand0)
    opp_vcf = vcf(b0, -me, time.perf_counter() + VCF_TIME)
    opp_vct = -1
    if not opp_double and not opp_vcf:
        opp_vct = vct(b0, -me, time.perf_counter() + OPP_VCT_TIME)
    root_moves = None
    if opp_double or opp_vcf or opp_vct >= 0:
        critical = set(opp_double)
        for e, w in opp_vcf or []:
            critical.add(e)
            if w >= 0:
                critical.add(w)
        opp_fours = four_moves(b0, -me)
        for e, th in opp_fours:
            critical.add(e)
            critical |= th
        if opp_vct >= 0:
            # Against threes: the opponent's three points and the cells
            # around the first move of its VCT.
            critical.add(opp_vct)
            critical |= set(line_cells(b0, opp_vct, -me))
            critical |= set(three_moves(b0, -me, {e for e, th in opp_fours}))
        critical = sorted(critical, key=lambda e: -score(b0, e, me))
        safe, unknown = [], []
        defend_end = time.perf_counter() + DEFEND_TIME
        for e in critical:
            if time.perf_counter() > defend_end:
                break
            b0[e] = me
            # Our own fours are left out: they only delay the threat.
            if not new_threats(b0, e, me):
                check_end = min(defend_end, time.perf_counter() + 0.1)
                timed_out[0] = False
                if me == -1:
                    # White must hold (a full board is its win), so it
                    # checks for both a VCF and a VCT, and a check that ran
                    # out of time makes the move only "unknown", not safe.
                    refuted = (not vcf(b0, -me, check_end)
                               and vct(b0, -me, check_end) < 0)
                elif opp_vct >= 0:
                    refuted = vct(b0, -me, check_end) < 0
                else:
                    refuted = not vcf(b0, -me, check_end)
                if refuted:
                    (unknown if me == -1 and timed_out[0] else safe).append(e)
            b0[e] = 0
        if safe:
            root_moves = safe
        elif unknown:
            root_moves = unknown
        elif opp_vct >= 0:
            root_moves = critical[:ROOT_K]
        elif opp_double:
            # No clean defence found: block the double four or counter
            # with our own fours, and let the search choose.
            my_fours = [e for e, th in four_moves(b0, me)]
            root_moves = list(dict.fromkeys(opp_double + my_fours))
    if root_moves is not None and len(root_moves) == 1:
        return to_rc(root_moves[0])

    # --- Monte Carlo tree search -----------------------------------------
    # Node layout: [move, parent, children, untried, visits, wins,
    #               player_just_moved, terminal_winner]
    MOVE, PARENT, KIDS, UNTRIED, VISITS, WINS, PJM, TERM = range(8)

    root_thr = {+1: [e for e in cand0 if wins(b0, e, +1)],
                -1: [e for e in cand0 if wins(b0, e, -1)]}
    root_cand = near_empty(b0, nb1)
    root_pos = [-1] * N
    for k, e in enumerate(root_cand):
        root_pos[e] = k
    root_empty = sum(1 for v in b0 if v == 0)

    rng = np.random.default_rng() # leaves the global NumPy RNG untouched
    def random_stream():
        while True:
            yield from rng.random(1 << 15).tolist()
    rand = random_stream().__next__

    def gen_moves(b, cand, thr, col):
        """Children of a tree node, best last (they are popped)."""
        mine = valid(b, thr[col], col)
        if mine:
            return [mine[0]]
        theirs = valid(b, thr[-col], -col)
        if theirs:
            return list(dict.fromkeys(theirs))
        cells = cand[:] or [e for e in range(N) if b[e] == 0]
        cells.sort(key=lambda e: score(b, e, col))
        return cells[-TOP_K:]

    # The root looks further (distance 2) and keeps more children than
    # deeper nodes, which use the distance-1 candidates kept by play().
    if root_moves is None:
        root_moves = sorted(cand0, key=lambda e: score(b0, e, me))[-ROOT_K:]
    else:
        root_moves.sort(key=lambda e: score(b0, e, me))
    root = [None, None, [], root_moves, 0, 0.0, -me, None]

    log = np.log
    iterations = 0
    while True:
        if iterations & 31 == 0:
            elapsed = time.perf_counter() - t_start
            if elapsed > TIME_LIMIT:
                break
            # Stop early once the most visited move cannot be overtaken.
            kids = root[KIDS]
            if (iterations > 200 and not root[UNTRIED]
                    and len(kids) >= 2):
                v = sorted(k[VISITS] for k in kids)
                rate = iterations / max(elapsed, 1e-6)
                if v[-1] - v[-2] > rate * (TIME_LIMIT - elapsed):
                    break
        iterations += 1

        b = b0[:]
        cand = root_cand[:]
        pos = root_pos[:]
        thr = {+1: root_thr[+1][:], -1: root_thr[-1][:]}
        empty = [root_empty]

        def play(i, col):
            """Place col at i, update helpers, return True if col wins."""
            b[i] = col
            empty[0] -= 1
            p = pos[i]
            if p >= 0:
                last = cand.pop()
                if last != i:
                    cand[p] = last
                    pos[last] = p
                pos[i] = -1
            for j in nb1[i]:
                if b[j] == 0 and pos[j] < 0:
                    pos[j] = len(cand)
                    cand.append(j)
            ends = []
            for a in range(4):
                n = 1
                da, db = nxt[2*a], nxt[2*a+1]
                j1 = da[i]
                while j1 >= 0 and b[j1] == col:
                    n += 1
                    j1 = da[j1]
                j2 = db[i]
                while j2 >= 0 and b[j2] == col:
                    n += 1
                    j2 = db[j2]
                if n == 5:
                    return True
                if n < 5:
                    ends.append((j1, da, n))
                    ends.append((j2, db, n))
            # An end cell becomes a winning point if filling it joins this
            # run with the stones beyond it into exactly five.
            t = thr[col]
            for j, dd, n in ends:
                if j >= 0 and b[j] == 0:
                    k = dd[j]
                    while k >= 0 and b[k] == col:
                        n += 1
                        k = dd[k]
                    if n == 4:
                        t.append(j)
            return False

        # Selection and expansion
        node, col, winner = root, me, None
        while True:
            if node[TERM] is not None:
                winner = node[TERM]
                break
            if node[UNTRIED] is None:
                node[UNTRIED] = gen_moves(b, cand, thr, col)
            if node[UNTRIED]:
                mv = node[UNTRIED].pop()
                child = [mv, node, [], None, 0, 0.0, col, None]
                node[KIDS].append(child)
                if play(mv, col):
                    child[TERM] = col
                elif empty[0] == 0:
                    child[TERM] = -1 # a full board counts as White's win
                node = child
                winner = child[TERM]
                col = -col
                break
            if not node[KIDS]:
                winner = -1
                break
            logn = log(node[VISITS])
            best, best_v = None, -1.0
            for k in node[KIDS]:
                v = (k[WINS] / k[VISITS]
                     + C_UCT * (logn / k[VISITS]) ** 0.5)
                if v > best_v:
                    best, best_v = k, v
            node = best
            if node[TERM] is None:
                play(node[MOVE], col)
            col = -col

        # Rollout: win if possible, block if necessary, else random nearby.
        # A rollout cut off after ROLLOUT_DEPTH plies scores CUTOFF_BLACK.
        if winner is None:
            depth = 0
            while True:
                depth += 1
                if depth > ROLLOUT_DEPTH:
                    winner = 0
                    break
                mv = -1
                if thr[col]:
                    thr[col] = valid(b, thr[col], col)
                    if thr[col]:
                        mv = thr[col][0]
                if mv < 0 and thr[-col]:
                    thr[-col] = valid(b, thr[-col], -col)
                    if thr[-col]:
                        mv = thr[-col][0]
                if mv < 0:
                    if cand:
                        mv = cand[int(rand() * len(cand))]
                    else:
                        mv = next(e for e in range(N) if b[e] == 0)
                if play(mv, col):
                    winner = col
                    break
                if empty[0] == 0:
                    winner = -1
                    break
                col = -col

        # Backpropagation
        while node is not None:
            node[VISITS] += 1
            if node[PJM] == winner:
                node[WINS] += 1.0
            elif winner == 0:
                node[WINS] += (CUTOFF_BLACK if node[PJM] == 1
                               else 1 - CUTOFF_BLACK)
            node = node[PARENT]

    if root[KIDS]:
        pick = max(root[KIDS], key=lambda k: k[VISITS])[MOVE]
    elif root[UNTRIED]:
        pick = root[UNTRIED][-1]
    else:
        pick = max(cand0, key=lambda e: score(b0, e, me))
    r, c = to_rc(pick)

    ###########################################################################
    return r, c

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
    # 0 marks an empty point; Black (+1) will take the first turn.
    board = np.zeros((NUM_OF_ROWS, NUM_OF_COLS)).astype(int)

    # Randomly decide which neighboring grid points are connected.
    random = np.random.random
    edgeH = random((NUM_OF_ROWS, NUM_OF_COLS-1)) < CONNECTIVITY_HORIZONTAL
    edgeV = random((NUM_OF_ROWS-1, NUM_OF_COLS)) < CONNECTIVITY_VERTICAL

    # Keep the board and its fixed connections together as the game state.
    state = (board, edgeH, edgeV)
    surface = draw_board(state)
    
    running = True # turns False once you try to close the game window
    gameover = False # turns True once the game has ended
    congratulated = False # turns True once the game result is printed
    
    previous_move = None # after the first move, it stores the position
                         # (r, c) at which a stone has just been placed
    
    ###########################################################################   

    # Black starts; the clock limits how often the main loop runs.
    turn = +1
    clock = pg.time.Clock()
    # Only +1 (Black) or -1 (White) identifies a valid human player.
    if human_color not in (+1, -1):
        running = False

    def place_stone(r, c):
        nonlocal previous_move, gameover, congratulated, turn
        # Record the move, unhighlight the old move, and highlight this one.
        board[r, c] = turn
        if previous_move is not None:
            pr, pc = previous_move
            draw_stone(surface, pr, pc, int(board[pr, pc]), highlight=False)
        draw_stone(surface, r, c, turn, highlight=True)
        previous_move = (r, c)
        # Check for an exact-five win or a full-board end after every move.
        gameover, winning_line = check_result(state)
        if gameover and not congratulated:
            winner = 0
            if winning_line[0, 0] >= 0:
                # A nonnegative first coordinate means a winning line exists.
                wr, wc = winning_line[0]
                winner = int(board[wr, wc])
                for wr, wc in winning_line:
                    draw_stone(surface, int(wr), int(wc), winner, highlight=True)
            print_result(surface, winner)
            congratulated = True
        # Alternate to the other player, including after the final move.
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
                # Convert the clicked pixel location to the nearest grid point.
                x, y = event.pos
                r = int(round((y - PAD_y) / SEP_y))
                c = int(round((x - PAD_x) / SEP_x))
                # Ignore clicks outside the board or on an occupied point.
                if (0 <= r < board.shape[0] and 0 <= c < board.shape[1]
                        and board[r, c] == 0):
                    place_stone(r, c)
                    # One event batch may contain several clicks. Only one
                    # human move is accepted before the computer's reply.
                    break
        else:
            # Ask the strategy to choose a move for the current player.
            r, c = best_move(state, turn)
            events = pg.event.get()
            if any(event.type == pg.QUIT for event in events):
                running = False
                break
            # Discard clicks made while the computer was thinking.
            r, c = int(r), int(c)
            # Guard against an invalid or occupied move from the strategy.
            if not (0 <= r < board.shape[0] and 0 <= c < board.shape[1]
                    and board[r, c] == 0):
                empty = np.argwhere(board == 0)
                if len(empty) == 0:
                    # No legal move remains; finish the game as a draw.
                    gameover = True
                    if not congratulated:
                        print_result(surface, 0)
                        congratulated = True
                    continue
                # Keep the game moving by using the first available point.
                r, c = map(int, empty[0])
            place_stone(r, c)
        clock.tick(60)

    ###########################################################################
    
    pg.quit()
    return state

if __name__ == '__main__':
    
    SEED = 5002 # used to initalize board; you can change it
    WINDOW_CAPTION += f' (seed: {SEED})'
    
    np.random.seed(SEED)
    state = main(human_color=+1)