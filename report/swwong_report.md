# Monte Carlo Tree Search for Five-in-a-Row

**MSDM5002 Fall 2026 — Final Project Report**  
**Student:** WONG Sze Wa (ID: 21413822; Group: 10)  

## 1. Project and strategy overview

The project is an interactive version of five-in-a-row on a 17-by-13 board. Black moves first, and a player wins by making an unbroken line of **exactly** five stones; a longer line is not a win. On the board, horizontal and vertical connections are randomly generated, while diagonal connections are always present. If the board fills without a winning line, the Pygame interface reports a draw, while `best_move`'s internal search scores a full board as a White win. A winning line also depends on the board's connected edges, making the game different from ordinary Gomoku.

The computer strategy is implemented in `best_move(state, color)`. It checks immediate wins, blocks, forks, and bounded forcing sequences before running a time-limited **Monte Carlo tree search solver (MCTS-Solver)** over a narrowed set of candidates. During search, it resolves forced replies and uses deterministic heuristic evaluation rather than random simulations to the end of a game. Its cached scoring and threat-search routines reduce repeated computation within the move budget.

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

Selection must balance **exploitation** and **exploration**. Exploitation means choosing moves with a strong average result so far. Exploration means giving moves with fewer trials a chance, because their estimates are less certain. A common selection rule is the Upper Confidence Bound for Trees (UCT) [[1]](#ref-kocsis-szepesvari-2006):

```text
UCT(child) = estimated value(child)
             + c * sqrt( ln(parent visits) / child visits )
```

The first term favors moves with good observed results. The second gives a bonus to under-visited moves; `c` controls the strength of exploration. In a two-player, alternating-turn game, the value must be interpreted consistently for the player choosing at each node. A final move is commonly selected using accumulated search evidence, such as the number of visits.

MCTS is useful when exhaustive search is impractical and a reasonable simulation or evaluation can be run. Its estimates are not guarantees: a tactical refutation may be missed if the explored continuations do not encounter it. Search limits, move generation, and the quality of leaf evaluation therefore affect move quality. Our strategy uses the MCTS tree and UCT selection, but replaces a conventional random playout with forced-reply resolution and heuristic leaf evaluation, described below.

## 3. How our strategy implements MCTS

### 3.1 Overall implementation picture

`best_move` first prepares the board representation and checks opening and tactical shortcuts. If no check settles the move, it scores and filters root candidates, selects a search budget, and runs MCTS. Within MCTS, a candidate generator supplies moves at each node, UCT selects among expanded branches, and a deterministic evaluation updates the tree. The search does not use random playouts.

```text
Input board and edge layout
          |
Build or reuse connected-board geometry
          |
Opening position? -------- yes -------> choose opening move and return
          |
          no
          v
Pre-search tactical checks
  immediate win/block, forks, VCF/VCT
          | a check settles the move
          +---------------------------> return that move
          |
          v
Score root candidates and choose a search budget
          |
          v
MCTS iterations
  UCT selection through existing branches
          |
  Generate/rank moves at a node when needed
          |
  Expand one untried candidate
          |
  Resolve forced replies; evaluate a quiet position
          |
  Backpropagate values and proven results
          |
  Repeat until the iteration or time limit
          |
          v
Return the preferred root move
```

The stages have distinct roles: tactical checks handle urgent patterns before the tree search; the move generator supplies and ranks legal candidates; UCT chooses among moves already expanded in the tree; and evaluation provides the result to backpropagate. Sections 3.2–3.4 explain these stages in detail.

### 3.2 Position representation, evaluation, and pre-search tactics

`best_move` receives the NumPy board and horizontal and vertical edge arrays, then copies the board into a flat list for search. It caches precomputed geometry by board dimensions and edge contents. This geometry includes connected neighbors in eight directions, connected five-cell windows, nearby-cell lists, and per-cell bitmasks that identify which stones can affect that cell's score. Diagonals are always connected; horizontal and vertical links follow the edge arrays. Each window also records the cells immediately outside it, allowing the evaluator to enforce exact-five wins and reject overlines.

The evaluator checks each candidate against connected five-cell windows and scores patterns for both colors. These sketches show common examples (`X` is the side being evaluated, `O` is the opponent, and `.` is an empty cell); the code recognizes additional patterns:

```text
Four with two winning points:  . X X X X .
                               ^         ^
                         either point completes five

Live three:                    . X X X .
                               can grow into a four threat

Live two:                      . . X X . .
                               room to build a stronger line
```

These are illustrative patterns, not the full pattern-matching rules. The evaluator checks the cells around a window so an overline is not mistaken for an exact-five win.

The score also reflects defence, diagonal patterns, and forks:

```text
Opponent threat and block:  X X X X .   ->   X X X X O
                                      block the empty winning point

Diagonal pattern:           X . . . .
                            . X . . .
                            . . X . .
                            . . . X .

Fork:                       create threat
                                  |
                            +-----+-----+
                            |           |
                       win at A     win at B
```

**Defence** means giving extra value to moves that prevent the opponent's threats, especially immediate winning points. **Diagonal** patterns follow the same five-in-a-row rule, but some diagonal threat scores receive a side-specific weighting. A **fork** is a move that creates at least two winning points, so the opponent cannot block them both with one move. Black and White use different weights for offensive patterns, defensive threats, and diagonals.

To avoid repeating work, the program caches each candidate's score using the Black and White stone patterns in the cells that affect it. The geometry and per-cell caches are reused when the board dimensions and edge layout match; an individual cell's cache is cleared at 2,048 entries to bound memory use. Both colors are scored in one pass over the windows, and these cached scores are reused by the tactical checks and MCTS.

The first two placements use simple opening rules instead of the full tactical search. With an empty board, the first move is chosen from the center and the surrounding area up to two cells away, preferring the point with the most room for future lines and then the one closest to the center. After one stone has been placed, the second move is chosen from the empty cells immediately around it, preferring room for both colors and then closeness to the center.

After the opening, pre-search checks look for an immediate win, an immediate block, a fork, and forcing sequences. *Victory by Continuous Fours (VCF)* means repeatedly creating a four that threatens an immediate win, forcing the opponent to block. The bounded VCF search allows up to 12 attacker-four/forced-block cycles within its 65 ms search window. The strategy also checks for opponent forks and VCF threats and filters candidate defences. A narrower VCT search examines selected Black forcing positions, while White has an endgame rule for eliminating Black's remaining winning windows. These checks can return a move directly; otherwise, they narrow or prioritize the root candidates passed to MCTS.

### 3.3 Candidate generation, selection, and expansion

When MCTS reaches a node, its move generator prepares a ranked list of nearby empty cells. If its scores flag an active live-three threat for the opponent, it prioritizes blocking moves and moves that create a four for the side to move when such candidates are available; otherwise, it falls back to the highest-ranked candidates. This own-four counterplay is a **counter-four**: it creates a winning-point threat, but is not necessarily a direct or safe block.

Each node stores its move, untried moves, children, visit count, accumulated value, and an optional proven result. Selection uses a UCT-style score:

```text
child value / child visits
    + c_uct * sqrt( ln(parent visits) / child visits )
```

The exploration constant `c_uct` is color-specific: 0.95 for Black and 0.75 for White. A child value is stored from the perspective of the player who made that child move, so the player choosing among its children can compare their results consistently. When an untried move is selected, the search expands it and checks whether it produces an exact win, a forced reply, or a double threat. Nodes with proven losing children are excluded from live selection; if all replies are proven losses, the MCTS-Solver can mark the parent as lost.

The root/tree width pair is the normal progressive-widening threshold: the root can explore that many first moves, while each later position can explore that many replies. The search ranks candidate moves and adds their branches as it runs; the widths are not limits on all legal moves. If every explored child is proven losing, the solver can widen further to look for another reply.

```text
Tier                     root                         later positions
Crisis:       up to 12 first moves  ───────────────>  up to 6 replies each
Tactical:     up to 10 first moves  ───────────────>  up to 5 replies each
Clear*:       up to 3 first moves   ───────────────>  up to 3 replies each
Other:        up to 6 first moves   ───────────────>  up to 4 replies each
```

The position tier comes from the tactical scan, with some thresholds depending on whose turn it is:

- **Crisis:** the opponent has a fork or VCF, at least two live-three threats, or a four-plus-live-three combination; or the current side has at least two live threes or a four-plus-live-three combination.
- **Tactical:** if the position is not a crisis and at least six stones are on the board, the code checks for developing threats. For Black, this includes a live three, two or more live twos in the early game (38 stones or fewer), an opponent live-three-plus-live-two combination, or at least two opponent live twos. For White, it includes at least two opponent live twos, that same live-three-plus-live-two combination, or opponent live-three threats appearing at four or more candidate cells.
- **Clear*:** if neither previous tier applies, the opponent has no live three and fewer than two live twos, and the top candidate's heuristic score is at least 1.8 times the runner-up's (with a minimum denominator of 1).
- **Other:** positions that meet none of the conditions above.

*The “Clear” tier appears unreachable in the current code:* the candidate scores used for its comparison are set only in a branch that also satisfies the crisis condition; otherwise, both scores are initialized to zero, which cannot meet the 1.8-to-1 threshold. The 3/3 width is configured but does not appear to be selected by the current implementation.

The candidate-generation and expansion flow is summarized below; the generator reuses cached scores when local patterns recur in different branches.

```text
MCTS move generator evaluates a node
   |
   v
Score nearby candidate moves
   |
Opponent live-three threat detected?
   +-- no  --> keep the highest-ranked candidates
   |
   +-- yes --> prefer blocks and own-four counterplay
               (fall back to ranked moves if none qualify)
                         |
                         v
                  X X X X .
                        ^ winning point if unanswered
                  counter-four candidate
   |
   v
UCT selects among the retained moves
   |
   v
MCTS expansion
```

### 3.4 Forced-reply evaluation, backpropagation, and stopping

V14 does not use random terminal playouts. Its rollout resolves a chain of forced replies, up to the selected tier's rollout depth, and returns a terminal result if that chain reaches a win, double threat, or full board. In the search, a full board is scored as a White win, even though the Pygame interface reports a draw when no winning line exists. Otherwise, a quick leaf evaluator examines nearby empty cells, immediate winning points, and the strongest Black and White threat scores. It converts these features into a Black win probability using a cutoff value that depends on the position. The leaf evaluator uses the same local bitmask cache as the tactical and MCTS stages. Thus MCTS iteratively explores and compares tree branches, while the leaf values are deterministic heuristic estimates rather than observed terminal outcomes.

The MCTS-Solver backpropagates those estimates through node values and visits, and propagates proven wins or losses when the children establish them. Search settings vary by position:

| Position type | Root/tree width | Rollout depth | Black budget / iteration cap | White budget / iteration cap |
|---|---:|---:|---:|---:|
| Crisis | 12 / 6 | 16 | 380 ms / 360 | 450 ms / 400 |
| Tactical | 10 / 5 | 14 | 160 ms / 180 | 130 ms / 150 |
| Clear best candidate (intended; currently unreachable) | 3 / 3 | 10 | 25 ms / 24 | 25 ms / 24 |
| Other positions | 6 / 4 | 12 | 35 ms / 40 | 35 ms / 40 |

These are per-tier limits within an overall 3.5-second per-move safety cap. The loop checks time every 16 iterations, stops at the applicable iteration cap or time budget, and can stop early when one root move is the only proven-live choice or its visit lead is unlikely to be overtaken. The search therefore spends its bounded time on positions where additional exploration can still affect the decision. The final choice prefers a root child not proven lost and then the most-visited child; if all tried moves are proven losses, it prefers an untried candidate or the toughest explored loss.

## 4. Discussion

V14 combines MCTS's ability to compare continuations with tactical checks and solver-style propagation of proven results. Its local bitmask evaluation cache persists alongside the edge-keyed geometry and is shared across tactical searches, defence checks, MCTS move ordering, and leaf evaluation. Stone-indexed threat rings in VCT avoid scanning every board cell at each search node, while inlined per-side scoring reduces overhead in the frequently executed window scan. Exact connected-window checks preserve the assignment's unusual connectivity and exact-five rules. The deterministic leaf evaluator avoids the cost and noise of random playouts, while tiered budgets allocate more computation to crisis positions. Together, these mechanisms reduce redundant work within a fixed move budget.

The strategy still has limits. Candidate pruning can exclude a useful move, and VCF/VCT are bounded by their deadlines and search widths. A quiet leaf's heuristic value is an estimate, not a proof of the eventual result; even MCTS-Solver only proves results within the tree it explores. The 3.5-second cap also restricts how many continuations can be considered, although V14's caching and scoring optimizations reduce repeated work within that limit. There is also a rules-model mismatch: the interface calls a full board with no five a draw, while `best_move` scores it as a White win, potentially biasing its choices in such positions. These trade-offs mean the strategy can miss a critical line despite its tactical layer and caches.

## 5. My contribution to the group

I ported the Python program to a webpage in HTML and Javascript using the same high-level MCTS strategy, so that a human player can test play with an AI player or see two AI players play against each other via a browser on mobile. The webpage is hosted on [GitHub Pages](https://szewa-polyu.github.io/2627-msdm5002-group10/).

## 6. Division of labour in the group and peer evalutaion

| Teammate | Work | Peer evaluation score (0–5) |
|---|---:|
| WANG Haoran | Core MCTS-Solver & tactical refinement; systems-level caching & latency optimization; skeleton compliance, self-play GUI & multi-seed benchmarking | 5 |
| YU Ruihan | Performed endgame validation and added score caching to the baseline MCTS implementation | 5 |
| ZHOU Jiawei | Evaluated the search-time budget with a controlled comparison, prepared the
reproducible benchmark and replay records, and analyzed the competition tiebreak | 5 |

## References

1. <a id="ref-kocsis-szepesvari-2006"></a> Kocsis, L. and Szepesvári, C. (2006). “Bandit Based Monte-Carlo Planning.” In *Machine Learning: ECML 2006*, Lecture Notes in Computer Science, vol. 4212, pp. 282–293. https://doi.org/10.1007/11871842_29.
