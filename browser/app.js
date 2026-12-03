(function () {
  "use strict";

  const ROWS = 17;
  const COLS = 13;
  const canvas = document.querySelector("#board");
  const context = canvas.getContext("2d");
  const status = document.querySelector("#status");
  const colorSelect = document.querySelector("#human-color");
  const seedInput = document.querySelector("#seed");
  const lastMoveLabel = document.querySelector("#last-move");
  const lastMoveDot = document.querySelector("#last-move-dot");
  const thinkingLabel = document.querySelector("#thinking");

  let game;
  let humanColor = 1;
  let lastMove = null;
  let busy = false;
  let resizeObserver;

  function newGame() {
    humanColor = Number(colorSelect.value);
    const seed = Number(seedInput.value) || 5002;
    const edges = GomokuAI.makeEdges(ROWS, COLS, seed);
    const board = GomokuAI.makeBoard(ROWS, COLS);
    game = {
      rows: ROWS,
      cols: COLS,
      board,
      edges,
      geometry: GomokuAI.buildGeometry(ROWS, COLS, edges),
      turn: 1,
      finished: false,
    };
    lastMove = null;
    busy = false;
    thinkingLabel.textContent = "";
    updateStatus("Black to move");
    updateLastMove();
    drawBoard();
    if (humanColor !== 1) requestComputerMove();
  }

  function updateStatus(message, color = game ? game.turn : 1) {
    status.textContent = message;
    const icon = document.querySelector(".stone-icon");
    icon.classList.toggle("black", color === 1);
    icon.classList.toggle("white", color === -1);
  }

  function updateLastMove() {
    if (!lastMove) {
      lastMoveLabel.textContent = "No moves yet";
      lastMoveDot.className = "last-move-dot empty";
      return;
    }
    lastMoveLabel.textContent =
      `${lastMove.color === 1 ? "Black" : "White"} · row ${lastMove.row + 1}, column ${lastMove.col + 1}`;
    lastMoveDot.className = `last-move-dot ${lastMove.color === 1 ? "black" : "white"}`;
  }

  function dimensions() {
    const width = canvas.clientWidth;
    const height = width * ROWS / COLS;
    const ratio = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(width * ratio) ||
        canvas.height !== Math.round(height * ratio)) {
      canvas.width = Math.round(width * ratio);
      canvas.height = Math.round(height * ratio);
    }
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    return { width, height };
  }

  function drawBoard() {
    if (!game) return;
    const { width, height } = dimensions();
    context.clearRect(0, 0, width, height);
    context.fillStyle = "#f3d9b2";
    context.fillRect(0, 0, width, height);
    const margin = Math.min(width / (COLS + 1), height / (ROWS + 1)) * 0.55;
    const dx = (width - margin * 2) / (COLS - 1);
    const dy = (height - margin * 2) / (ROWS - 1);

    context.lineWidth = Math.max(1, width / 650);
    context.strokeStyle = "#9c642e";
    context.beginPath();
    for (let r = 0; r < ROWS; r += 1) {
      for (let c = 0; c < COLS; c += 1) {
        const x = margin + c * dx;
        const y = margin + r * dy;
        if (c < COLS - 1 && game.edges.horizontal[r][c]) {
          context.moveTo(x, y);
          context.lineTo(x + dx, y);
        }
        if (r < ROWS - 1 && game.edges.vertical[r][c]) {
          context.moveTo(x, y);
          context.lineTo(x, y + dy);
        }
      }
    }
    context.stroke();

    const pointRadius = Math.max(1.4, Math.min(dx, dy) * 0.055);
    context.fillStyle = "#9c642e";
    for (let r = 0; r < ROWS; r += 1) {
      for (let c = 0; c < COLS; c += 1) {
        context.beginPath();
        context.arc(margin + c * dx, margin + r * dy, pointRadius, 0, Math.PI * 2);
        context.fill();
      }
    }

    for (let e = 0; e < game.board.length; e += 1) {
      const color = game.board[e];
      if (!color) continue;
      const row = Math.floor(e / COLS);
      const col = e % COLS;
      const x = margin + col * dx;
      const y = margin + row * dy;
      const radius = Math.min(dx, dy) * 0.30;
      context.beginPath();
      context.arc(x, y, radius, 0, Math.PI * 2);
      context.fillStyle = color === 1 ? "#181818" : "#fff";
      context.fill();
      context.lineWidth = Math.max(1.2, radius * 0.11);
      context.strokeStyle = color === 1 ? "#555" : "#aaa";
      context.stroke();
      if (lastMove && lastMove.row === row && lastMove.col === col) {
        context.beginPath();
        context.arc(x, y, radius + 3, 0, Math.PI * 2);
        context.lineWidth = 2;
        context.strokeStyle = "#d12e24";
        context.stroke();
      }
    }
  }

  function pixelToCell(event) {
    const rect = canvas.getBoundingClientRect();
    const width = rect.width;
    const height = rect.height;
    const margin = Math.min(width / (COLS + 1), height / (ROWS + 1)) * 0.55;
    const dx = (width - margin * 2) / (COLS - 1);
    const dy = (height - margin * 2) / (ROWS - 1);
    const col = Math.round((event.clientX - rect.left - margin) / dx);
    const row = Math.round((event.clientY - rect.top - margin) / dy);
    if (row < 0 || row >= ROWS || col < 0 || col >= COLS) return null;
    const x = margin + col * dx;
    const y = margin + row * dy;
    if (Math.hypot(event.clientX - rect.left - x, event.clientY - rect.top - y) > Math.min(dx, dy) * 0.44) {
      return null;
    }
    return { row, col, index: row * COLS + col };
  }

  function placeStone(row, col) {
    const color = game.turn;
    const index = row * COLS + col;
    if (game.board[index] !== 0 || game.finished) return false;
    game.board[index] = color;
    lastMove = { row, col, color };
    updateLastMove();
    drawBoard();

    const result = GomokuAI.checkResult(game);
    if (result.gameover) {
      game.finished = true;
      updateStatus(result.winner === 1 ? "Black wins" : "White wins", result.winner);
      return true;
    }
    game.turn = -color;
    updateStatus(`${game.turn === 1 ? "Black" : "White"} to move`);
    return true;
  }

  function handleBoardClick(event) {
    if (!game || game.finished || busy || game.turn !== humanColor) return;
    const cell = pixelToCell(event);
    if (!cell || game.board[cell.index] !== 0) return;
    placeStone(cell.row, cell.col);
    if (!game.finished) requestComputerMove();
  }

  function requestComputerMove() {
    if (!game || game.finished || busy || game.turn === humanColor) return;
    busy = true;
    thinkingLabel.textContent = "Computer is thinking…";
    updateStatus("Computer is thinking", game.turn);
    // Let the browser paint the status before running the bounded search.
    setTimeout(() => {
      let failed = false;
      try {
        const [row, col] = GomokuAI.bestMove(game, game.turn, { hardLimitMs: 3000 });
        if (row < 0 || col < 0) {
          game.finished = true;
          updateStatus("No legal moves", game.turn);
        } else {
          placeStone(row, col);
        }
      } catch (error) {
        failed = true;
        console.error(error);
        updateStatus("AI error — check the browser console", game.turn);
      } finally {
        busy = false;
        thinkingLabel.textContent = "";
        if (!failed && game && !game.finished && game.turn !== humanColor) requestComputerMove();
      }
    }, 20);
  }

  canvas.addEventListener("click", handleBoardClick);
  document.querySelector("#new-game").addEventListener("click", newGame);
  window.addEventListener("resize", drawBoard);
  if ("ResizeObserver" in window) {
    resizeObserver = new ResizeObserver(drawBoard);
    resizeObserver.observe(canvas);
  }
  newGame();
})();
