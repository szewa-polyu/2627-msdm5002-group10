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

`ai.js` follows the V14 `best_move` structure: exact-five checks, color-specific scoring, tactical-first move selection, bounded VCF/VCT searches, and UCT-based MCTS-Solver with forced-reply resolution and heuristic leaf evaluation. It also checks proven four-three and double-live-three threats before MCTS, performs VCT candidate scans from tracked stone locations, and uses an early-stop check when the leading root move is unlikely to be overtaken. Like Python V14, it does not play random moves all the way to the end of a rollout.

It is a V14 strategy port, not a line-for-line or move-for-move translation. In particular:

- **Evaluation caching:** Python V14 keeps a per-cell cache of local bitmask evaluations with its edge-keyed geometry and shares it between moves and search phases. The browser similarly keeps per-cell local-position caches on the geometry object (with a 2,048-entry limit per cell), so worker self-play can reuse them across turns on the same board layout. Browser cache keys are local occupancy signatures rather than Python integer bitmasks, and geometry is retained for the current layout rather than using Python's function-level geometry cache.
- **Tactical searches:** Both implementations search forcing fours and live threes, cache failed VCF/VCT positions, and check critical replies. Python V14 additionally updates four-move lists incrementally using dependency masks and bitboards. The browser recomputes some of these threat lists and simplifies portions of the defence verification, so its tactical proofs are not identical.
- **Candidate pruning and MCTS stopping:** Both versions prioritize wins, blocks, forks, and forcing moves, apply White's constrained endgame window-destruction rule, and use projected visit counts for an early MCTS stop. Python V14's deeper tree can retain up to a 20-move candidate cap in some tiers; the browser caps deeper candidates to its configured `treeWidth` (3–6). This can change which alternatives MCTS explores even when both use the same search tier.
- **Scoring and runtime settings:** Python V14 inlines per-side scoring into its window scan; the browser retains the equivalent scoring helper for readability. Python uses a fixed 3.5-second per-move hard deadline, while the browser preserves the Easy/Medium/Hard presets described below and uses the selected preset's deadline and tier budgets.
- **Random boards:** A browser seed reproduces the same browser board, but the browser's seeded random generator is different from NumPy's generator. The same numeric seed will not produce the same connections as Python.
- **Overall time ceiling:** The browser uses the selected difficulty's per-move cap (1, 3, or 4 seconds). The Python version uses a 3.5-second per-move deadline.

These differences mean the two versions may choose different moves even on equivalent positions. See [`project_V14.py`](../project_V14.py) for the Python implementation and [`ai.js`](./ai.js) for its browser counterpart.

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
