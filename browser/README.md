# Browser version

The GitHub Pages entry point is the repository-root `index.html`; its styles and
scripts are loaded from this folder using relative paths.

Serve the repository root locally (or use the deployed GitHub Pages site):

```powershell
python -c "import http.server,mimetypes; mimetypes.add_type('text/javascript','.js'); http.server.test(HandlerClass=http.server.SimpleHTTPRequestHandler,port=8000)"
```

Then open `http://localhost:8000/`. Serving the page lets the game run its search
in a Web Worker so the board and thinking spinner remain responsive. Opening
`index.html` directly with `file://` uses a main-thread fallback, which can pause
the page during a search.

Choose a side, difficulty, and seed, then select **Start / reset game**. The
selected difficulty's search limits are shown below the selector and apply to
the next AI move. The turn clock stays pinned to the top-right while scrolling,
shows elapsed time as `mm:ss` for either player, and resets when the turn changes
or a game restarts. Choose **AI vs AI (self-play)** to have both colors play
autonomously; the same selected difficulty is used for both, with at least two
seconds between stone placements. The same seed recreates the same randomized
horizontal and vertical connections.

## Strategy-port notes

`ai.js` preserves the board rules, exact-five checks, color-specific scoring profile, tactical-first move selection, bounded VCF/VCT-style searches, and UCT-based MCTS with forced-reply resolution and heuristic leaf evaluation. Like the Python version, it does not play random moves all the way to the end of each rollout: it resolves forced replies and evaluates the resulting position.

It is a strategy port, not a line-for-line or move-for-move translation. In particular:

- **Caching:** Python caches geometry using the edge arrays and uses dependency/bit-mask caches to reuse local board evaluations and update four-move lists incrementally. The browser builds geometry once when a game starts and reuses it for that game; it caches root evaluations, but recomputes many tactical and leaf evaluations during the tree search.
- **Tactical proof searches:** Python's VCF/VCT code has more specialized incremental updates, failed-position caching, and detailed checks of defensive replies and counter-fours. The browser reimplements bounded four searches and a narrower VCT search, but simplifies parts of Python's defence filtering and threat verification. A move returned by the browser should not be assumed to have exactly the same proof status as a Python move.
- **Move pruning and MCTS stopping:** Both versions prioritize wins, blocks, forks, and forcing moves. Python has additional candidate filters and endgame logic, and can stop MCTS early when the leading root move's visit-count advantage is unlikely to be overtaken. The browser does not implement that projected-visit early stop. Its deeper move generator keeps at most the selected `treeWidth` (3–6) candidates, while Python's separate candidate cap is usually 12 or 20. These differences can change which moves reach MCTS and how the remaining budget is used.
- **Random boards:** A browser seed reproduces the same browser board, but the browser's seeded random generator is different from NumPy's generator. The same numeric seed will not produce the same connections as Python.
- **Overall time ceiling:** The browser uses the selected difficulty's per-move cap (1, 3, or 4 seconds). The Python version uses a 3.5-second per-move deadline.

These differences mean the two versions may choose different moves even on equivalent positions. See [`project_V13.py`](../project_V13.py) for the original strategy and [`ai.js`](./ai.js) for its browser counterpart.

## Difficulty and search budgets

The three presets are defined in [`ai.js`](./ai.js) and are also used by the
selector's settings display. VCF and VCT are bounded tactical searches; defence
limits apply while checking candidate replies. MCTS chooses one position tier
for each move. Each tier entry is **milliseconds / iteration cap**; the overall
deadline limits the combined work.

| Difficulty | Overall cap | VCF / VCT | Defence total / per check | Crisis MCTS Black / White | Tactical MCTS Black / White | Clear MCTS Black / White | Other MCTS Black / White |
|---|---:|---:|---:|---:|---:|---:|---:|
| Easy | 1,000 ms | 40 / 25 ms | 75 / 8 ms | 180 / 200 · 220 / 220 | 90 / 120 · 80 / 110 | 25 / 24 · 25 / 24 | 30 / 35 · 30 / 35 |
| Medium | 3,000 ms | 65 / 40 ms | 150 / 12 ms | 380 / 360 · 450 / 400 | 160 / 180 · 130 / 150 | 25 / 24 · 25 / 24 | 35 / 40 · 35 / 40 |
| Hard | 4,000 ms | 100 / 60 ms | 200 / 16 ms | 700 / 600 · 800 / 650 | 300 / 320 · 260 / 300 | 50 / 50 · 50 / 50 | 100 / 120 · 100 / 120 |

Within each MCTS cell, the Black and White values are written as
`budget in ms / iteration cap`. The own VCF gets a color-specific share of the
VCF allowance; an opponent VCF may use the full allowance. The MCTS tier also
sets root width, tree width, and leaf depth. MCTS stops when it reaches its
tier's time budget, iteration cap, or the overall deadline.

### Allowing more search

Edit the matching difficulty entry in `SEARCH_PRESETS` in [`ai.js`](./ai.js).
Raise its `hardLimitMs` and the relevant tactical or tier budgets; increase
`maxIters` as well if that cap would stop search first. These values are in
milliseconds; the Python code expresses its corresponding time values in
seconds.

The deadline is cooperative, not a hard interrupt, so preprocessing can make
actual move time exceed the configured cap slightly. Leave timing margin and
keep measured move time below the assignment's five-second move limit. Hosted
and locally served pages use a Web Worker; a `file://` page uses the main-thread
fallback and may pause while thinking. More time does not guarantee stronger
play, so compare settings over the same seeds and both player colours.

If the AI reports an error, check the browser console.

Run the focused strategy checks from the repository root with:

```powershell
node --test .\browser\ai.test.cjs
```
