# Monte Carlo Tree Search for Five-in-a-Row

**MSDM5002 Fall 2026 — Final Project Report**  
**Name:** WONG Sze Wa  
**Student ID:** 21413822

## 1. Project and strategy overview

The project is an interactive version of five-in-a-row on a 17-by-13 board. Black moves first, and a player wins by making an unbroken line of **exactly** five stones; a longer line is not a win. Horizontal and vertical connections are randomly generated, while diagonal connections are always present. If the board fills, White is treated as the winner. These rules make the game different from ordinary Gomoku: a winning line depends on the board's connected edges, and filling the board is not a neutral draw.

The computer's move-selection function, `best_move(state, color)`, uses a hybrid strategy. It first handles immediate wins and urgent threats, then searches with Monte Carlo tree search (MCTS). Tactical checks include winning immediately, blocking an opponent's immediate win, creating a double threat, and searching for forcing sequences of fours or threes. When no such check settles the move, MCTS compares a limited set of candidate moves through repeated simulated games. This combination is suited to the assignment's requirement that the strategy relate to MCTS while allowing additional tactics.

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

MCTS is useful when exhaustive search is impractical and a reasonable simulation can be run. Its estimates are not guarantees: a tactical refutation may be missed if the sampled continuations do not encounter it. Search limits and rollout quality therefore affect move quality.

## 3. How the strategy implements MCTS

### 3.1 Representing the position and narrowing moves

The implementation copies the board into a private list and precomputes connected neighbors in eight directions. Horizontal and vertical neighbors are linked only when the corresponding `edgeH` or `edgeV` entry is true; diagonal neighbors are always linked. This lets both tactical checks and simulated games follow the assignment's unusual connectivity rules.

To keep branching manageable, the agent generally considers empty cells near existing stones rather than every empty point. At the root, candidates are collected within a local radius of two; during deeper search, the candidate set is updated around each played move. If there are no nearby candidates, the implementation can fall back to empty cells. A static line score favors moves that build the agent's own lines and block the opponent's. This score is used to order and prune candidates; it is not the final rollout value.

Before MCTS, `best_move` checks immediate wins, immediate blocks, double threats, and forcing VCF/VCT sequences. It also examines critical replies when the opponent has a forcing threat. If these checks do not determine a single move, they may still restrict the root candidates to plausible defences. Thus the tree search operates after a tactical safety layer, rather than treating every position as an undifferentiated random-search problem.

### 3.2 Selection and expansion in the code

Each tree node stores its move, parent, children, untried moves, visit count, accumulated wins, the player who made the move, and any terminal winner. During selection, the algorithm first expands an untried child. Once a node has no untried moves, it selects among its children with a UCT-style expression:

```text
child win value / child visits
    + 0.9 * sqrt( ln(parent visits) / child visits )
```

The exploration constant is `0.9`. The stored value is from the perspective of the player who just made the child move. Since turns alternate, this lets the player choosing a move at a parent compare its own child moves using their associated results.

Root and deeper nodes use different candidate limits. The root keeps up to 15 heuristic-ranked moves; deeper nodes keep up to 10. Move generation prioritizes an available immediate win, then a move that blocks an opponent's winning point, and otherwise retains high-scoring nearby cells. These limits reduce the number of branches and help the search spend its time on relevant alternatives.

### 3.3 Simulation, backpropagation, and stopping

The rollout policy is partly tactical and partly random. At each simulated turn it takes an available immediate win; if there is none, it blocks a detected opponent win; otherwise it selects a random nearby candidate. This is more informed than a uniformly random move at every turn, but it remains an approximation of how the game might continue.

A simulation stops when a player makes exactly five, when the board fills (a win for White under the project rules), or when the rollout reaches 40 plies. A rollout cut off at that limit is not counted as a definite win or loss: it is assigned a value of 0.4 for Black and 0.6 for White. On backpropagation, each node's visit count increases, and its win total is updated according to the simulated winner or this cutoff value.

The search uses a one-second limit for Black and a three-second limit for White, checking elapsed time periodically. White receives more search time because the game's full-board rule favors White. When the search ends, the implementation chooses the root child with the most visits, not simply the child with the highest raw win rate. This makes the final decision depend on both repeated evidence and the exploration process.

## 4. Discussion

The strategy combines MCTS's ability to compare multiple possible continuations with explicit checks for immediate and forcing threats. Local candidate generation and heuristic ordering reduce the effective branching factor, while tactical rollouts can make the simulated games more relevant than completely random play. The separate handling of connectivity and exact-five wins also keeps the search aligned with the assignment's rules.

There are trade-offs. Limiting the candidate set can exclude a useful move, and a rollout of at most 40 plies may stop before a position is resolved. The cutoff values are estimates rather than observed terminal outcomes. Further, the rollout policy and static score are approximations: they help guide search but do not prove that a move is best. These limitations are characteristic of bounded sampling methods; more or better-directed simulations can improve estimates, but cannot ensure that every critical line is found.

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
3. Group implementation, `project.py`, especially `best_move` (board representation, tactical checks, candidate generation, MCTS, rollout, and backpropagation).