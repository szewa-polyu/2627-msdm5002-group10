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

`best_move` first prepares the board representation and checks opening and tactical shortcuts. If no check settles the move, it scores and filters root candidates, selects a search budget, and runs MCTS. Within MCTS, a candidate generator supplies moves at each node, UCT selects among expanded branches, and a deterministic evaluation updates the tree. The search does not use random playouts as in pure MCTS.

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
  immediate win/block, forks, VCF/VCT (see Section 3.2)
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

`best_move` receives the NumPy board and horizontal and vertical edge arrays, then copies the board into a flat list for search. It caches precomputed geometry by board dimensions and edge contents. This geometry includes connected neighbors in eight directions, connected five-cell windows, nearby-cell lists, and per-cell bitmasks that identify which stones can affect that cell's score. Neighoring cells' connections are determined by: diagonals are always connected; horizontal and vertical links follow the edge arrays.

The evaluator checks each candidate against connected five-cell windows and scores patterns for both colors. These sketches show common (but not exhaustive) example patterns (`X` is the side being evaluated, `O` is the opponent, and `.` is an empty cell), which the code recognizes:

```text
Four with two winning points:  . X X X X .
                               ^         ^
                         either point completes five

Live three:                    . X X X .
                               can grow into a four threat

Live two:                      . . X X . .
                               room to build a stronger line
```

The evaluator checks the cells around each five-cell window so that it enforces exact-five wins and reject overlines.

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

As for the game opening, the first two placements use simple rules instead of the full tactical search. With an empty board, the first move is chosen from the center and the surrounding area up to two cells away, preferring the point with the most room for future lines and then the one closest to the center. After one stone has been placed, the second move is chosen from the empty cells immediately around it, preferring room for both colors and then closeness to the center.

After the opening, pre-search checks look for an immediate win, an immediate block, a fork, and forcing sequences. One forcing sequence is known as **Victory by Continuous Fours (VCF)**: the attacker repeatedly creates a four that threatens an immediate win, forcing the opponent to block. The bounded VCF search allows up to 12 attacker-four/forced-block cycles within its 65 ms search window (see also [Table 1](#tab-search-settings) in [Section 3.4](#34-forced-reply-evaluation-backpropagation-and-stopping)). The strategy also checks for opponent forks and VCF threats and filters candidate defences.

**Victory by Continuous Threats (VCT)** is a broader threat-space search: the attacker can combine fours with live-three threats to force replies, rather than relying only on a continuous series of fours. In this implementation, a narrow VCT search checks selected Black-to-move positions, searching 2–4 attacker moves with widths of 6 at the root and 4 below, within a 40 ms budget (see also [Table 1](#tab-search-settings) in [Section 3.4](#34-forced-reply-evaluation-backpropagation-and-stopping)). White also has an endgame rule for eliminating Black's remaining winning windows. These checks can return a move directly; otherwise, they narrow or prioritize the root candidates passed to MCTS.

### 3.3 Candidate generation, selection, and expansion

When MCTS reaches a node, **candidate generation** takes place as the move generator prepares a ranked list of nearby empty cells. If its scores flag an active live-three threat for the opponent, it prioritizes blocking moves and moves that create a four for the side when such candidates are available; otherwise, it falls back to the highest-ranked candidates. This own-four counterplay is known as **counter-four**: it creates a winning-point threat, but is not necessarily a direct or safe block.

Each node stores its move, untried moves, children, visit count, accumulated value, and an optional proven result. Selection uses a UCT-style score:

```text
child value / child visits
    + c_uct * sqrt( ln(parent visits) / child visits )
```

The exploration constant `c_uct` is color-specific: 0.95 for Black and 0.75 for White. A child value is stored from the perspective of the player who made that child move, so the player choosing among its children can compare their results consistently.

**Expansion** happens when the search reaches a node with an untried candidate and room to add a child. It takes one move from the ranked list, creates a child node for that move, links it to the parent, and applies the move to the search position. The move is checked immediately: it may prove a win or double threat, or set a forced reply for the next stage. If it does not settle the result, the search evaluates the new position using the forced-reply and heuristic process described in [Section 3.4](#34-forced-reply-evaluation-backpropagation-and-stopping). The new child stays in the tree so later iterations can select it with UCT. Nodes with proven losing children are excluded from live selection; if all replies are proven losses, the MCTS-Solver can mark the parent as losing.

The candidate generation, selection and expansion flow is summarized in the flow chart below. Note the generator reuses cached scores when local patterns recur in different branches.

```text
[Candidate Generation]
Generate and score nearby empty cells
   |
   +-- Opponent live-three threat?
   |      +-- no  --> keep the highest-ranked candidates
   |      +-- yes --> prefer blocks and own-four counterplay
   |                  (fall back to ranked moves if none qualify)
   |                  X X X X .
   |                        ^ winning point if unanswered
   |                  counter-four candidate
   |
   v
At this node: can an untried candidate be expanded now?
   +-- yes --> [EXPANSION]
   |            Take the next ranked untried move
   |            Create/link its child node, apply the move,
   |            and check the immediate result
   |
   +-- no  --> [SELECTION BY UCT]
                Choose an existing child using its UCT score;
                descend to that child and repeat the process
```

### 3.4 Forced-reply evaluation, backpropagation, and stopping

Our implementation does not use random terminal playouts. Its rollout resolves a chain of forced replies, up to the selected tier's rollout depth, and returns a terminal result if that chain reaches a win, double threat, or full board. Note in the search, a full board with no winning line is scored as a White win. Otherwise, a quick leaf evaluator examines nearby empty cells, immediate winning points, and the strongest Black and White threat scores. It converts these features into a Black win probability using a cutoff value that depends on the position. The leaf evaluator uses the same local bitmask cache as the tactical and MCTS stages. Thus MCTS iteratively explores and compares tree branches, while the leaf values are deterministic heuristic estimates rather than observed terminal outcomes.

The MCTS-Solver backpropagates those estimates through node values and visits, and propagates proven wins or losses when the children establish them. Search settings vary by position.

<a id="tab-search-settings"></a> **Table 1. MCTS-Solver search settings by position tier**

| Position tier | Root/tree width | Rollout depth | Black budget / iteration cap | White budget / iteration cap |
|---|---:|---:|---:|---:|
| Crisis | 12 / 6 | 16 | 380 ms / 360 | 450 ms / 400 |
| Tactical | 10 / 5 | 14 | 160 ms / 180 | 130 ms / 150 |
| Other | 6 / 4 | 12 | 35 ms / 40 | 35 ms / 40 |

The root/tree width pair is the normal progressive-widening threshold: the root can explore that many first moves, while each later position can explore that many replies. The search ranks candidate moves and adds their branches as it runs; the widths are not limits on all legal moves. If every explored child is proven losing, the MCTS-Solver can widen further to look for another reply.

The position tier comes from the tactical scan described in [Section 3.2](#32-position-representation-evaluation-and-pre-search-tactics), with some thresholds depending on whose turn it is:

- **Crisis:** the opponent has a fork or VCF, at least two live-three threats, or a four-plus-live-three combination; or the current side has at least two live threes or a four-plus-live-three combination.
- **Tactical:** if the position is not a crisis and at least six stones are on the board, the code checks for developing threats. For Black, this includes a live three, two or more live twos in the early game (38 stones or fewer), an opponent live-three-plus-live-two combination, or at least two opponent live twos. For White, it includes at least two opponent live twos, that same live-three-plus-live-two combination, or opponent live-three threats appearing at four or more candidate cells.
- **Other:** positions that meet none of the conditions above, which means the opponent has no live three and fewer than two live twos.

Per-tier limits listed in [Table 1](#tab-search-settings) are scoped within an overall 3.5-second per-move safety cap. The loop checks time every 16 iterations, stops at the applicable iteration cap or time budget, and can stop early when one root move is the only proven-live choice or its visit lead is unlikely to be overtaken. The search therefore spends its bounded time on positions where additional exploration can still affect the decision. The final choice prefers a root child not proven lost and then the most-visited child; if all tried moves are proven losses, it prefers an untried candidate or the toughest explored loss.

## 4. Discussion

Our implementation described in [Section 3](#3-how-our-strategy-implements-mcts) combines MCTS's ability to compare continuations with tactical checks and solver-style propagation of proven results. Its local bitmask evaluation cache persists alongside the edge-keyed geometry and is shared across tactical searches, defence checks, MCTS move ordering, and leaf evaluation. Stone-indexed threat rings in VCT (see [Section 3.2](#32-position-representation-evaluation-and-pre-search-tactics)) avoid scanning every board cell at each search node, while inlined per-side scoring reduces overhead in the frequently executed window scan. Exact connected-window checks preserve the project's unusual connectivity and exact-five rules. The deterministic leaf evaluator avoids the cost and noise of random playouts, while tiered budgets allocate more computation to crisis positions. Together, these mechanisms reduce redundant work within a fixed move budget.

The strategy still has limits. Candidate pruning can exclude a useful move, and VCF/VCT (see [Section 3.2](#32-position-representation-evaluation-and-pre-search-tactics)) are bounded by their deadlines and search widths. A quiet leaf's heuristic value is an estimate, not a proof of the eventual result. Moreover, MCTS-Solver only proves results within the tree it explores. The 3.5-second cap also restricts how many continuations can be considered, although our implementation's caching and scoring optimizations reduce repeated work within that limit in all of the trials we performed. These trade-offs mean the strategy can miss a critical line despite its tactical layer and caches.

## 5. My contribution to the group

I ported the Python program to a webpage in HTML and Javascript using the same high-level MCTS strategy, so that my teammates can test play with an AI player or see two AI players play against each other via a browser on mobile, for convenience and intuitive testing and logic check. The webpage is hosted on [GitHub Pages](https://szewa-polyu.github.io/2627-msdm5002-group10/).

## 6. Division of labour in the group and peer evalutaion

| Teammate | Work | Peer evaluation score (0–5) |
|---|---|---:|
| WANG Haoran | Core MCTS-Solver & tactical refinement; systems-level caching & latency optimization; skeleton compliance, self-play GUI & multi-seed benchmarking | 5 |
| YU Ruihan | Performed endgame validation and added score caching to the baseline MCTS implementation | 5 |
| ZHOU Jiawei | Evaluated the search-time budget with a controlled comparison, prepared the reproducible benchmark and replay records, and analyzed the competition tiebreak | 5 |

## References

1. <a id="ref-kocsis-szepesvari-2006"></a> Kocsis, L. and Szepesvári, C. (2006). “Bandit Based Monte-Carlo Planning.” In *Machine Learning: ECML 2006*, Lecture Notes in Computer Science, vol. 4212, pp. 282–293. https://doi.org/10.1007/11871842_29.
