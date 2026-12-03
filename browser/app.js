(function () {
  "use strict";

  const ROWS = 17;
  const COLS = 13;
  const canvas = document.querySelector("#board");
  const context = canvas.getContext("2d");
  const status = document.querySelector("#status");
  const colorSelect = document.querySelector("#human-color");
  const difficultySelect = document.querySelector("#difficulty");
  const difficultyDetails = document.querySelector("#difficulty-details");
  const seedInput = document.querySelector("#seed");
  const lastMoveLabel = document.querySelector("#last-move");
  const lastMoveDot = document.querySelector("#last-move-dot");
  const thinkingLabel = document.querySelector("#thinking");
  const spinner = document.querySelector("#spinner");
  const workerNote = document.querySelector("#worker-note");
  const turnTimer = document.querySelector("#turn-timer");

  let game;
  let humanColor = 1;
  let selfPlay = false;
  let lastMove = null;
  let lastAutonomousMoveAt = null;
  let busy = false;
  let aiWorker = null;
  let requestSequence = 0;
  let activeRequestId = 0;
  let pendingComputerMoveTimeout = null;
  let turnStartedAt = null;
  let turnTimerInterval = null;
  let resizeObserver;

  function updateTurnTimer() {
    if (turnStartedAt === null) return;
    const totalSeconds = Math.floor((performance.now() - turnStartedAt) / 1000);
    const minutes = String(Math.floor(totalSeconds / 60)).padStart(2, "0");
    const seconds = String(totalSeconds % 60).padStart(2, "0");
    const formattedTime = `${minutes}:${seconds}`;
    if (turnTimer.textContent !== formattedTime) turnTimer.textContent = formattedTime;
  }

  function startTurnTimer() {
    if (turnTimerInterval !== null) window.clearInterval(turnTimerInterval);
    turnStartedAt = performance.now();
    turnTimer.textContent = "00:00";
    turnTimerInterval = window.setInterval(updateTurnTimer, 100);
  }

  function stopTurnTimer() {
    updateTurnTimer();
    if (turnTimerInterval !== null) {
      window.clearInterval(turnTimerInterval);
      turnTimerInterval = null;
    }
  }

  function updateDifficultyDetails() {
    const preset = GomokuAI.SEARCH_PRESETS[difficultySelect.value];
    const format = (side) => `${side.budgetMs} ms / ${side.maxIters} iterations`;
    const tiers = preset.tiers;
    difficultyDetails.textContent = [
      `Overall cap: ${(preset.hardLimitMs / 1000).toFixed(1)} s`,
      `VCF: ${preset.vcfBudgetMs} ms · VCT: ${preset.vctBudgetMs} ms · Defence checks: ${preset.defenceBudgetMs} ms total / ${preset.defenceCheckMs} ms each`,
      `MCTS crisis — Black: ${format(tiers.crisis.black)} · White: ${format(tiers.crisis.white)}`,
      `MCTS tactical — Black: ${format(tiers.tactical.black)} · White: ${format(tiers.tactical.white)}`,
      `MCTS clear — Black: ${format(tiers.clear.black)} · White: ${format(tiers.clear.white)}`,
      `MCTS other — Black: ${format(tiers.other.black)} · White: ${format(tiers.other.white)}`,
      "Per-turn budgets; overall cap applies.",
    ].join("\n");
  }

  function finishComputerMove(result) {
    if (result.requestId !== activeRequestId) return;
    busy = false;
    spinner.hidden = true;
    thinkingLabel.textContent = "";
    if (result.error) {
      console.error("AI search failed:", result.error);
      updateStatus("AI error — check the browser console", game.turn);
      return;
    }

    const [row, col] = result.move;
    if (row < 0 || col < 0) {
      game.finished = true;
      stopTurnTimer();
      updateStatus("No legal moves", game.turn);
    } else {
      if (placeStone(row, col) && selfPlay && !game.finished) {
        requestComputerMove();
      }
    }
  }

  function runLocalSearch(requestId, state, color, difficulty) {
    setTimeout(() => {
      if (requestId !== activeRequestId) return;
      try {
        const move = GomokuAI.bestMove(state, color, { difficulty });
        finishComputerMove({ requestId, move });
      } catch (error) {
        finishComputerMove({ requestId, error });
      }
    }, 20);
  }

  function initializeAIWorker() {
    if (typeof Worker === "undefined" || window.location.protocol === "file:") {
      workerNote.textContent = "Background search unavailable; use the local server to keep the page responsive.";
      return;
    }
    try {
      aiWorker = new Worker(new URL("browser/ai-worker.js", document.baseURI));
      aiWorker.addEventListener("message", (event) => finishComputerMove(event.data));
      aiWorker.addEventListener("error", (event) => {
        console.error("AI worker failed:", event.message);
        aiWorker.terminate();
        aiWorker = null;
        workerNote.textContent = "Background search stopped; later searches will use the main thread.";
        if (busy && game && (selfPlay || game.turn !== humanColor)) {
          runLocalSearch(activeRequestId, game, game.turn, difficultySelect.value);
        }
      });
    } catch (error) {
      console.error("Could not start AI worker; using main-thread search:", error);
      aiWorker = null;
      workerNote.textContent = "Background search unavailable; use the local server to keep the page responsive.";
    }
  }

  function newGame() {
    if (pendingComputerMoveTimeout !== null) {
      window.clearTimeout(pendingComputerMoveTimeout);
      pendingComputerMoveTimeout = null;
    }
    activeRequestId = ++requestSequence;
    selfPlay = colorSelect.value === "both";
    humanColor = selfPlay ? 0 : Number(colorSelect.value);
    lastAutonomousMoveAt = null;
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
    spinner.hidden = true;
    thinkingLabel.textContent = "";
    startTurnTimer();
    updateStatus("Black to move");
    updateLastMove();
    drawBoard();
    if (selfPlay || humanColor !== 1) requestComputerMove();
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
    if (selfPlay) lastAutonomousMoveAt = performance.now();
    lastMove = { row, col, color };
    updateLastMove();
    drawBoard();

    const result = GomokuAI.checkResult(game);
    if (result.gameover) {
      game.finished = true;
      stopTurnTimer();
      updateStatus(result.winner === 1 ? "Black wins" : "White wins", result.winner);
      return true;
    }
    game.turn = -color;
    startTurnTimer();
    updateStatus(`${game.turn === 1 ? "Black" : "White"} to move`);
    return true;
  }

  function handleBoardClick(event) {
    if (!game || game.finished || busy || selfPlay || game.turn !== humanColor) return;
    const cell = pixelToCell(event);
    if (!cell || game.board[cell.index] !== 0) return;
    placeStone(cell.row, cell.col);
    if (!game.finished) requestComputerMove();
  }

  function requestComputerMove() {
    if (!game || game.finished || busy || (!selfPlay && game.turn === humanColor)) return;
    busy = true;
    const requestId = ++requestSequence;
    activeRequestId = requestId;
    const color = game.turn;
    const colorName = color === 1 ? "Black" : "White";
    const computerName = selfPlay ? `${colorName} AI` : "Computer";
    spinner.hidden = false;

    const startSearch = () => {
      pendingComputerMoveTimeout = null;
      if (requestId !== activeRequestId || game.finished) return;
      const difficulty = difficultySelect.value;
      thinkingLabel.textContent = `${computerName} is thinking…`;
      updateStatus(`${computerName} is thinking`, color);

      if (aiWorker) {
        try {
          aiWorker.postMessage({
            requestId,
            state: {
              rows: game.rows,
              cols: game.cols,
              board: game.board.slice(),
              edges: game.edges,
            },
            color,
            difficulty,
          });
        } catch (error) {
          console.error("Could not send position to AI worker; using main-thread search:", error);
          aiWorker.terminate();
          aiWorker = null;
          runLocalSearch(requestId, game, color, difficulty);
        }
      } else {
        // file:// pages cannot start workers in some browsers; use a local server for a responsive UI.
        runLocalSearch(requestId, game, color, difficulty);
      }
    };

    const remainingDelay = selfPlay && lastAutonomousMoveAt !== null
      ? Math.max(0, 2000 - (performance.now() - lastAutonomousMoveAt))
      : 0;
    if (remainingDelay > 0) {
      thinkingLabel.textContent = `${computerName} moves in ${Math.ceil(remainingDelay / 1000)} s…`;
      updateStatus(`${computerName} is waiting`, color);
      pendingComputerMoveTimeout = window.setTimeout(startSearch, remainingDelay);
    } else {
      startSearch();
    }
  }

  canvas.addEventListener("click", handleBoardClick);
  document.querySelector("#new-game").addEventListener("click", newGame);
  difficultySelect.addEventListener("change", updateDifficultyDetails);
  window.addEventListener("resize", drawBoard);
  if ("ResizeObserver" in window) {
    resizeObserver = new ResizeObserver(drawBoard);
    resizeObserver.observe(canvas);
  }
  initializeAIWorker();
  updateDifficultyDetails();
  newGame();
})();
