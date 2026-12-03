"use strict";

importScripts("ai.js");

let cachedEdgesKey = null;
let cachedGeometry = null;

self.addEventListener("message", (event) => {
  const { requestId, state, color, difficulty } = event.data;
  try {
    const edgesKey = JSON.stringify(state.edges);
    if (edgesKey !== cachedEdgesKey) {
      cachedGeometry = GomokuAI.buildGeometry(state.rows, state.cols, state.edges);
      cachedEdgesKey = edgesKey;
    }
    state.geometry = cachedGeometry;
    const move = GomokuAI.bestMove(state, color, { difficulty });
    self.postMessage({ requestId, move });
  } catch (error) {
    self.postMessage({
      requestId,
      error: error instanceof Error ? error.message : String(error),
    });
  }
});
