# Monte Carlo Tree Search for Five-in-a-Row

**MSDM5002 Fall 2026 — Final Project Report**  
**Name:** WONG Sze Wa  
**Student ID:** 21413822  
**Group 10 Teammates:** WANG Haoran, YU Ruihan, ZHOU Jiawei  

## 1. Project and strategy overview

The project is an interactive version of five-in-a-row on a 17-by-13 board. Black moves first, and a player wins by making an unbroken line of **exactly** five stones; a longer line is not a win. On the borad, hsorizontal and vertical connections are randomly generated, while diagonal connections are always present. If the board fills without a winning line, the Pygame interface reports a draw, while `best_move`'s internal search scores a full board as a White win. A winning line also depends on the board's connected edges, making the game different from ordinary Gomoku.

The V14 computer strategy is implemented in `best_move(state, color)`. It first checks immediate wins, blocks, forks, and bounded forcing sequences; when those checks do not determine the move, it runs a time-limited MCTS-Solver search over a narrowed set of candidate moves. V14 retains V13's high-level strategy: deterministic heuristic evaluation and forced-reply resolution rather than fully random simulations to the end of a game. Its main changes optimize repeated evaluation and threat-search work, allowing the same search strategy to operate with less redundant computation.

## 2. Understanding Monte Carlo tree search

### 2.1 Game trees and sampling

A game tree represents possible play from the current position. Each node is a game state, and each edge is a legal move leading to another state. Even a modest board can have too many possible move sequences to examine exhaustively. Monte Carlo methods address this by sampling: rather than search every continuation, an algorithm explores selected lines and uses the outcomes of repeated trials to estimate which choices are promising.

In game-playing MCTS, a trial is a **playout** (or rollout) from a selected position. The result updates statistics for the moves and positions that led to it. Over many trials, these estimates guide the search toward promising moves, while the search still gives some attention to less-explored alternatives.

```text
                         Current position
                       /        |         \
                  Move A      Move B      Move C
                  /    \       /   \       /   \
              replies  ...  replies ...  replies ...
                 |              |             |
             playouts        playouts      playouts
```

### 2.2 The four MCTS steps

Each MCTS iteration follows four linked steps:

1. **Selection:** Start at the current position (the root) and follow child moves through the existing tree until reaching a node that can be expanded or a terminal position.
2. **Expansion:** Add a child for a move that has not yet been explored from that node. Usually one new child is added in an iteration.
3. **Simulation:** Continue from the new position with a playout policy until the game ends or a chosen limit is reached.
4. **Backpropagation:** Carry the result back through the visited path, updating each node's visit count and outcome estimate.

```text
Root state
   |
   +-- Selection through existing tree
            |
            +-- Expand one new move
                     |
                     +-- Simulate a continuation
                              |
                              +-- Result updates path back to root
```

Selection must balance **exploitation** and **exploration**. Exploitation means choosing moves with a strong average result so far. Exploration means giving moves with fewer trials a chance, because their estimates are less certain. A common selection rule is the Upper Confidence Bound for Trees (UCT):

```text
UCT(child) = estimated value(child)
             + c * sqrt( ln(parent visits) / child visits )
```

The first term favors moves with good observed results. The second gives a bonus to under-visited moves; `c` controls the strength of exploration. In a two-player, alternating-turn game, the value must be interpreted consistently for the player choosing at each node. A final move is commonly selected using accumulated search evidence, such as the number of visits.

MCTS is useful when exhaustive search is impractical and a reasonable simulation or evaluation can be run. Its estimates are not guarantees: a tactical refutation may be missed if the explored continuations do not encounter it. Search limits, move generation, and the quality of leaf evaluation therefore affect move quality. V14 uses the MCTS tree and UCT selection, but replaces a conventional random playout with forced-reply resolution and heuristic leaf evaluation, described below.

## 3. How the strategy implements MCTS

### 3.1 Position representation, evaluation, and tactical checks

`best_move` receives the NumPy board and the horizontal and vertical edge arrays, then copies the board into a flat list for search. It caches precomputed geometry using the board dimensions and the contents of both edge arrays. The geometry includes connected neighbors in eight directions, every connected five-cell window, nearby-cell lists, and local dependencies used by its evaluation caches. Diagonals are always connected; horizontal and vertical links follow the edge arrays. The five-cell windows also retain the cells immediately outside each window, allowing the code to reject overlines and enforce exact-five wins.

The evaluator scans windows once to build a score bundle for both colors. It counts patterns such as fours, live threes, and live twos, and applies separate Black and White weights for defence, diagonals, and forks. This lets candidate moves be ranked by their offensive and defensive potential. V14's main evaluation optimization is a per-cell cache keyed by the local Black/White occupancy bitmasks that affect that cell's score. Unlike a cache recreated during every call to `best_move`, this cache is stored with the edge-keyed geometry and can be reused across calls when the same geometry remains in the function's cache. A cell cache is cleared at 2,048 entries to bound memory use. V14 also inlines per-side scoring into the single-pass window evaluation rather than calling a separate scoring helper for every side.

The strategy narrows its candidates to empty cells near existing stones and has special opening choices for the first two stones. It then applies tactical checks before MCTS: immediate win, immediate block, own fork, bounded VCF search, opponent-fork/VCF defence filtering, and selected forcing threats. The VCF search deepens through limits up to 12 plies within a 65 ms allowance. A narrow VCT search, limited to Black's forcing positions, searches attacker depths 2–4 within 40 ms. V14's VCT tracks each side's stone locations and scans their connected threat rings, instead of rebuilding a scan from every board cell at each search node. White also has an endgame rule that chooses a move to eliminate Black's remaining winning windows when Black's position is sufficiently constrained. V14 threads cached board bitmasks and shared evaluation lookups through VCF move ordering, defence checks, VCT, root candidate ordering, MCTS move generation, and leaf evaluation. If tactical rules do not settle the move, they can still restrict and prioritize the MCTS root candidates.

### 3.2 Selection and expansion in V14

Each node stores its move, untried moves, children, visit count, accumulated value, and an optional proven result. Selection uses a UCT-style score:

```text
child value / child visits
    + c_uct * sqrt( ln(parent visits) / child visits )
```

The exploration constant is color-specific: 0.95 for Black and 0.75 for White. A child value is stored from the perspective of the player who made that child move, so the player choosing among its children can compare their results consistently. When an untried move is selected, the search expands it and checks whether it produces an exact win, a forced reply, or a double threat. Nodes with proven losing children are excluded from live selection; if all replies are proven losses, the solver can mark the parent as lost.

The root and deeper tree use tier-dependent widths. Crisis positions use root/tree widths of 12/6; tactical positions use 10/5; clear positions use 3/3; and other positions use 6/4. Move generation ranks nearby cells by the combined line evaluator, prioritizes direct wins and blocks, and narrows further when the opponent has multiple immediate four threats, retaining blocking squares or counter-fours. V14's MCTS generator uses the shared cache for these scores, reducing repeated evaluation as the same local patterns recur in different tree branches. The search widths and move-selection approach remain the same as V13; the optimization is in how quickly their evaluations are obtained.

### 3.3 Forced-reply evaluation, backpropagation, and stopping

V14 does not use random terminal playouts. Its rollout resolves a chain of forced replies, up to the selected tier's rollout depth, and returns a terminal result if that chain reaches a win, double threat, or full board. In the search, a full board is scored as a White win, even though the Pygame interface reports a draw when no winning line exists. Otherwise, a quick leaf evaluator examines nearby empty cells, immediate winning points, and the strongest Black and White threat scores. It converts these features into a Black win probability using a cutoff value that depends on the position. The leaf evaluator uses the same local bitmask cache as the tactical and MCTS stages. Thus MCTS iteratively explores and compares tree branches, while the leaf values are deterministic heuristic estimates rather than observed terminal outcomes.

The MCTS-Solver backpropagates those estimates through node values and visits, and propagates proven wins or losses when the children establish them. Search settings vary by position:

| Position type | Root/tree width | Rollout depth | Black budget / iteration cap | White budget / iteration cap |
|---|---:|---:|---:|---:|
| Crisis | 12 / 6 | 16 | 380 ms / 360 | 450 ms / 400 |
| Tactical | 10 / 5 | 14 | 160 ms / 180 | 130 ms / 150 |
| Clear best candidate | 3 / 3 | 10 | 25 ms / 24 | 25 ms / 24 |
| Other positions | 6 / 4 | 12 | 35 ms / 40 | 35 ms / 40 |

These are per-tier limits within an overall 3.5-second per-move safety cap. The loop checks time every 16 iterations, stops at the applicable iteration cap or time budget, and can stop early when one root move is the only proven-live choice or its visit lead is unlikely to be overtaken. These MCTS control rules are carried over from V13. V14's optimizations target the cost of the repeated scoring and tactical checks rather than changing the selection, expansion, rollout depth, or stopping policy. The final choice prefers a root child not proven lost and then the most-visited child; if all tried moves are proven losses, it prefers an untried candidate or the toughest explored loss.

## 4. Discussion

V14 combines MCTS's ability to compare continuations with tactical checks and solver-style propagation of proven results. Compared with V13, its main optimizations are making the local bitmask evaluation cache persistent alongside the edge-keyed geometry, sharing that cache across tactical searches, defence checks, MCTS move ordering, and leaf evaluation, and using stone-indexed threat rings in VCT. Inlining the per-side scoring calculation also reduces overhead in the frequently executed window scan. Exact connected-window checks preserve the assignment's unusual connectivity and exact-five rules. The deterministic leaf evaluator avoids the cost and noise of random playouts, while tiered budgets allocate more computation to crisis positions. These changes aim to reduce redundant work without altering the high-level MCTS strategy.

The strategy still has limits. Candidate pruning can exclude a useful move, and VCF/VCT are bounded by their deadlines and search widths. A quiet leaf's heuristic value is an estimate, not a proof of the eventual result; even MCTS-Solver only proves results within the tree it explores. The 3.5-second cap also restricts how many continuations can be considered, although V14's caching and scoring optimizations reduce repeated work within that limit. There is also a rules-model mismatch: the interface calls a full board with no five a draw, while `best_move` scores it as a White win, potentially biasing its choices in such positions. These trade-offs mean the strategy can miss a critical line despite its tactical layer and caches.

## 5. My contribution to the group

I ported the Python program to a webpage in HTML and Javascript using the same high-level MCTS strategy, so that a human player can test play with an AI player or see two AI players play against each other via a browser on mobile. The webpage is hosted on [GitHub Pages](https://szewa-polyu.github.io/2627-msdm5002-group10/)

## 6. Division of labour in the group

| Teammate | Work |
|---|---:|
| WANG Haoran | Core MCTS-Solver & tactical refinement; systems-level caching & latency optimization; skeleton compliance, self-play GUI & multi-seed benchmarking |
| YU Ruihan | Performed endgame validation and added score caching to the baseline MCTS implementation |
| ZHOU Jiawei | Evaluated the search-time budget with a controlled comparison, prepared the
reproducible benchmark and replay records, and analyzed the competition tiebreak |

## 7. Peer evaluation

| Teammate | Peer evaluation score (0–5) |
|---|---:|
| WANG Haoran | 5 |
| YU Ruihan | 5 |
| ZHOU Jiawei | 5 | 

## References

1. MSDM5002 Fall 2026, *Final project* assignment brief, sections 1–4.
2. MSDM5002, *Lecture 8*, slides 39–46 (Monte Carlo methods, game trees, MCTS, and its limitations).
3. Group implementation, `project_V14.py`, especially `best_move` (persistent local evaluation cache, inlined scoring, VCF/VCT tactical searches, MCTS-Solver, forced-reply resolution, and heuristic leaf evaluation).