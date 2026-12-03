# Monte Carlo Tree Search for Five-in-a-Row

**MSDM5002 Fall 2026 — Final Project Report**  
**Name:** WONG Sze Wa  
**Student ID:** 21413822

## 1. Project and strategy overview

The project is an interactive version of five-in-a-row on a 17-by-13 board. Black moves first, and a player wins by making an unbroken line of **exactly** five stones; a longer line is not a win. Horizontal and vertical connections are randomly generated, while diagonal connections are always present. The Pygame interface reports a draw if the board fills without a winning line. However, V13's internal search treats a full board as a White win; this difference is discussed in Section 4. A winning line also depends on the board's connected edges, making the game different from ordinary Gomoku.

The V13 computer strategy is implemented in `best_move(state, color)`. It first checks immediate wins, blocks, forks, and bounded forcing sequences; when those checks do not determine the move, it runs a time-limited MCTS-Solver search over a narrowed set of candidate moves. V13 uses deterministic heuristic evaluation and resolves forced replies rather than playing fully random simulations to the end of a game. The tactical layer and the search therefore work together: tactics handle urgent lines directly, while MCTS compares the remaining plausible continuations.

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

MCTS is useful when exhaustive search is impractical and a reasonable simulation or evaluation can be run. Its estimates are not guarantees: a tactical refutation may be missed if the explored continuations do not encounter it. Search limits, move generation, and the quality of leaf evaluation therefore affect move quality. V13 uses the MCTS tree and UCT selection, but replaces a conventional random playout with forced-reply resolution and heuristic leaf evaluation, described below.

## 3. How the strategy implements MCTS

### 3.1 Position representation, evaluation, and tactical checks

`best_move` receives the NumPy board and the horizontal and vertical edge arrays, then copies the board into a flat list for search. It caches precomputed geometry using the board dimensions and the contents of both edge arrays. The geometry includes connected neighbors in eight directions, every connected five-cell window, nearby-cell lists, and local dependencies used by its evaluation caches. Diagonals are always connected; horizontal and vertical links follow the edge arrays. The five-cell windows also retain the cells immediately outside each window, allowing the code to reject overlines and enforce exact-five wins.

The evaluator scans windows once to build a score bundle for both colors. It counts patterns such as fours, live threes, and live twos, and applies separate Black and White weights for defence, diagonals, and forks. This lets candidate moves be ranked by their offensive and defensive potential. V13 also uses cell-local bitmasks and cached evaluations so a changed board only requires recalculating patterns whose dependencies were affected.

The strategy narrows its candidates to empty cells near existing stones and has special opening choices for the first two stones. It then applies tactical checks before MCTS: immediate win, immediate block, own fork, bounded VCF search, opponent-fork/VCF defence filtering, and selected forcing threats. The VCF search deepens through limits up to 12 plies within a 65 ms allowance. A narrow VCT search, limited to Black's forcing positions, searches attacker depths 2–4 within 40 ms. White also has an endgame rule that chooses a move to eliminate Black's remaining winning windows when Black's position is sufficiently constrained. If these rules do not settle the move, they can still restrict and prioritize the MCTS root candidates.

### 3.2 Selection and expansion in V13

Each node stores its move, untried moves, children, visit count, accumulated value, and an optional proven result. Selection uses a UCT-style score:

```text
child value / child visits
    + c_uct * sqrt( ln(parent visits) / child visits )
```

The exploration constant is color-specific: 0.95 for Black and 0.75 for White. A child value is stored from the perspective of the player who made that child move, so the player choosing among its children can compare their results consistently. When an untried move is selected, the search expands it and checks whether it produces an exact win, a forced reply, or a double threat. Nodes with proven losing children are excluded from live selection; if all replies are proven losses, the solver can mark the parent as lost.

The root and deeper tree use tier-dependent widths. Crisis positions use root/tree widths of 12/6; tactical positions use 10/5; clear positions use 3/3; and other positions use 6/4. Move generation ranks nearby cells by the combined line evaluator, prioritizes direct wins and blocks, and narrows further when the opponent has multiple immediate four threats, retaining blocking squares or counter-fours. These limits reduce branching while keeping tactical moves available to the solver.

### 3.3 Forced-reply evaluation, backpropagation, and stopping

V13 does not use random terminal playouts. Its rollout resolves a chain of forced replies, up to the selected tier's rollout depth, and returns a terminal result if that chain reaches a win, double threat, or full board. In the search, a full board is scored as a White win, even though the Pygame interface reports a draw when no winning line exists. Otherwise, a quick leaf evaluator examines nearby empty cells, immediate winning points, and the strongest Black and White threat scores. It converts these features into a Black win probability using a cutoff value that depends on the position. Thus MCTS iteratively explores and compares tree branches, while the leaf values are deterministic heuristic estimates rather than observed terminal outcomes.

The MCTS-Solver backpropagates those estimates through node values and visits, and propagates proven wins or losses when the children establish them. Search settings vary by position:

| Position type | Root/tree width | Rollout depth | Black budget / iteration cap | White budget / iteration cap |
|---|---:|---:|---:|---:|
| Crisis | 12 / 6 | 16 | 380 ms / 360 | 450 ms / 400 |
| Tactical | 10 / 5 | 14 | 160 ms / 180 | 130 ms / 150 |
| Clear best candidate | 3 / 3 | 10 | 25 ms / 24 | 25 ms / 24 |
| Other positions | 6 / 4 | 12 | 35 ms / 40 | 35 ms / 40 |

These are per-tier limits within an overall 3.5-second per-move safety cap. The loop checks time every 16 iterations, stops at the applicable iteration cap or time budget, and can stop early when one root move is the only proven-live choice or its visit lead is unlikely to be overtaken. The final choice prefers a root child not proven lost and then the most-visited child; if all tried moves are proven losses, it prefers an untried candidate or the toughest explored loss.

## 4. Discussion

V13 combines MCTS's ability to compare continuations with tactical checks and solver-style propagation of proven results. Its cached window evaluation, bitmask dependencies, and incremental neighborhood lists support more search within a short move budget. Exact connected-window checks preserve the assignment's unusual connectivity and exact-five rules. The deterministic leaf evaluator avoids the cost and noise of random playouts, while tiered budgets allocate more computation to crisis positions.

The strategy still has limits. Candidate pruning can exclude a useful move, and VCF/VCT are bounded by their deadlines and search widths. A quiet leaf's heuristic value is an estimate, not a proof of the eventual result; even MCTS-Solver only proves results within the tree it explores. The 3.5-second cap also restricts how many continuations can be considered. There is also a rules-model mismatch: the interface calls a full board with no five a draw, while `best_move` scores it as a White win, potentially biasing its choices in such positions. These trade-offs mean the strategy can miss a critical line despite its tactical layer and caches.

## 5. My contribution to the group


## 6. Division of labour in the group


## 7. Peer evaluation

| Group member's name | Peer evaluation score (0–5) |
|---|---:|
| WANG, Haoran | 5 |
| YU, Ruihan | 5 |
| ZHOU, Jiawei | 5 |

## References

1. MSDM5002 Fall 2026, *Final project* assignment brief, sections 1–4.
2. MSDM5002, *Lecture 8*, slides 39–46 (Monte Carlo methods, game trees, MCTS, and its limitations).
3. Group implementation, `project_V13.py`, especially `best_move` (cached geometry and evaluation, VCF/VCT tactical searches, MCTS-Solver, forced-reply resolution, and heuristic leaf evaluation).