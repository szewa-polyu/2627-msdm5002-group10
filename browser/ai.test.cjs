const test = require("node:test");
const assert = require("node:assert/strict");
require("./ai.js");

const AI = globalThis.GomokuAI;

function openState(size = 7) {
  const rows = size;
  const cols = size;
  const edges = {
    horizontal: Array.from({ length: rows }, () => Array(cols - 1).fill(true)),
    vertical: Array.from({ length: rows - 1 }, () => Array(cols).fill(true)),
  };
  return {
    rows,
    cols,
    edges,
    board: AI.makeBoard(rows, cols),
    geometry: AI.buildGeometry(rows, cols, edges),
  };
}

test("exact five wins, but an overline does not", () => {
  const state = openState();
  for (let col = 0; col < 5; col += 1) state.board[3 * state.cols + col] = 1;
  assert.deepEqual(AI.checkResult(state), { gameover: true, winner: 1 });

  state.board[3 * state.cols + 5] = 1;
  assert.deepEqual(AI.checkResult(state), { gameover: false, winner: 0 });
});

test("disconnected horizontal edges break a potential five", () => {
  const state = openState();
  state.edges.horizontal[3][2] = false;
  state.geometry = AI.buildGeometry(state.rows, state.cols, state.edges);
  for (let col = 0; col < 5; col += 1) state.board[3 * state.cols + col] = 1;
  assert.deepEqual(AI.checkResult(state), { gameover: false, winner: 0 });
});

test("AI takes an immediate win", () => {
  const state = openState();
  for (let col = 0; col < 4; col += 1) state.board[3 * state.cols + col] = 1;
  assert.deepEqual(AI.bestMove(state, 1), [3, 4]);
});

test("AI blocks an opponent's immediate win", () => {
  const state = openState();
  for (let col = 0; col < 4; col += 1) state.board[3 * state.cols + col] = -1;
  assert.deepEqual(AI.bestMove(state, 1), [3, 4]);
});

test("cached evaluations reflect stones added between searches", () => {
  const state = openState(9);
  for (let col = 2; col < 5; col += 1) state.board[4 * state.cols + col] = 1;
  AI.bestMove(state, -1, { hardLimitMs: 200 });

  state.board[4 * state.cols + 5] = 1;
  const [row, col] = AI.bestMove(state, -1, { hardLimitMs: 200 });
  assert.equal(row, 4);
  assert.ok(col === 1 || col === 6);
});

test("full board without a line is a White win", () => {
  const state = openState(3);
  state.board = state.board.map((_, i) => (Math.floor(i / 3) + i % 3) % 2 ? 1 : -1);
  assert.deepEqual(AI.checkResult(state), { gameover: true, winner: -1 });
  assert.deepEqual(AI.bestMove(state, 1), [-1, -1]);
});

test("search returns a legal move without mutating the game board", () => {
  const state = openState(9);
  state.board[4 * 9 + 4] = 1;
  state.board[4 * 9 + 5] = -1;
  state.board[3 * 9 + 4] = 1;
  state.board[5 * 9 + 5] = -1;
  const before = state.board.slice();
  const [row, col] = AI.bestMove(state, 1, { hardLimitMs: 500 });
  assert.ok(row >= 0 && row < state.rows);
  assert.ok(col >= 0 && col < state.cols);
  assert.equal(state.board[row * state.cols + col], 0);
  assert.deepEqual(state.board, before);
});

test("VCT no-result sentinel does not become board coordinate (0, 0)", () => {
  const rows = 17;
  const cols = 13;
  const edges = AI.makeEdges(rows, cols, 20261203);
  const state = {
    rows,
    cols,
    edges,
    board: AI.makeBoard(rows, cols),
    geometry: AI.buildGeometry(rows, cols, edges),
  };
  for (const [color, row, col] of [
    [1, 6, 8], [-1, 5, 8], [1, 5, 7], [-1, 4, 6],
    [1, 4, 8], [-1, 6, 9], [1, 0, 0], [-1, 6, 6],
  ]) {
    state.board[row * cols + col] = color;
  }
  const before = state.board.slice();
  const [row, col] = AI.bestMove(state, 1, { hardLimitMs: 500 });
  assert.ok(row >= 0 && row < rows);
  assert.ok(col >= 0 && col < cols);
  assert.equal(state.board[row * cols + col], 0);
  assert.deepEqual(state.board, before);
});
