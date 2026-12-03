# Browser version

The GitHub Pages entry point is the repository-root `index.html`; its styles and
scripts are loaded from this folder using relative paths.

Open the root `index.html` directly in a modern browser, or serve the repository
root locally:

```powershell
python -m http.server 8000
```

Then open `http://localhost:8000/`.

Choose a side and seed, then select **Start / reset game**. The same seed recreates the same randomized horizontal and vertical connections.

## Strategy-port notes

`ai.js` keeps the project's board rules, exact-five handling, color-specific line evaluation, tactical-first move selection, bounded four-searches, and UCT-based MCTS with forced-reply resolution and heuristic leaf evaluation. It is a browser-friendly reimplementation rather than a bit-for-bit translation: Python's geometry/score caches and some specialized V13 defence and endgame pruning are simplified. Move choices can therefore differ from `project_V13.py`.

The browser version runs the AI on the main thread. Search budgets are capped to keep a move responsive; use the browser console if the AI reports an error.

Run the focused strategy checks from the repository root with:

```powershell
node --test .\browser\ai.test.cjs
```
