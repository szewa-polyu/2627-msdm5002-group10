(function (root) {
  "use strict";

  const DEFAULTS = {
    rows: 17,
    cols: 13,
    horizontalConnectivity: 0.85,
    verticalConnectivity: 0.7,
  };

  const PROFILE = {
    1: {
      defW: 1.10,
      diagW: 1.18,
      ownFork2: 1800,
      oppFork2: 1250,
      cUct: 0.95,
      ownVcfShare: 0.60,
    },
    "-1": {
      defW: 1.45,
      diagW: 1.05,
      ownFork2: 900,
      oppFork2: 1400,
      cUct: 0.75,
      ownVcfShare: 0.40,
    },
  };

  const SEARCH_PRESETS = {
    easy: {
      label: "Easy",
      hardLimitMs: 1000,
      vcfBudgetMs: 40,
      vctBudgetMs: 25,
      defenceBudgetMs: 75,
      defenceCheckMs: 8,
      tiers: {
        crisis: {
          rootWidth: 8, treeWidth: 4, rolloutDepth: 10,
          black: { budgetMs: 180, maxIters: 200 },
          white: { budgetMs: 220, maxIters: 220 },
        },
        tactical: {
          rootWidth: 7, treeWidth: 4, rolloutDepth: 12,
          black: { budgetMs: 90, maxIters: 120 },
          white: { budgetMs: 80, maxIters: 110 },
        },
        clear: {
          rootWidth: 4, treeWidth: 3, rolloutDepth: 8,
          black: { budgetMs: 25, maxIters: 24 },
          white: { budgetMs: 25, maxIters: 24 },
        },
        other: {
          rootWidth: 5, treeWidth: 3, rolloutDepth: 10,
          black: { budgetMs: 30, maxIters: 35 },
          white: { budgetMs: 30, maxIters: 35 },
        },
      },
    },
    medium: {
      label: "Medium",
      hardLimitMs: 3000,
      vcfBudgetMs: 65,
      vctBudgetMs: 40,
      defenceBudgetMs: 150,
      defenceCheckMs: 12,
      tiers: {
        crisis: {
          rootWidth: 12, treeWidth: 6, rolloutDepth: 16,
          black: { budgetMs: 380, maxIters: 360 },
          white: { budgetMs: 450, maxIters: 400 },
        },
        tactical: {
          rootWidth: 10, treeWidth: 5, rolloutDepth: 14,
          black: { budgetMs: 160, maxIters: 180 },
          white: { budgetMs: 130, maxIters: 150 },
        },
        clear: {
          rootWidth: 3, treeWidth: 3, rolloutDepth: 10,
          black: { budgetMs: 25, maxIters: 24 },
          white: { budgetMs: 25, maxIters: 24 },
        },
        other: {
          rootWidth: 6, treeWidth: 4, rolloutDepth: 12,
          black: { budgetMs: 35, maxIters: 40 },
          white: { budgetMs: 35, maxIters: 40 },
        },
      },
    },
    hard: {
      label: "Hard",
      hardLimitMs: 4000,
      vcfBudgetMs: 100,
      vctBudgetMs: 60,
      defenceBudgetMs: 200,
      defenceCheckMs: 16,
      tiers: {
        crisis: {
          rootWidth: 12, treeWidth: 6, rolloutDepth: 16,
          black: { budgetMs: 700, maxIters: 600 },
          white: { budgetMs: 800, maxIters: 650 },
        },
        tactical: {
          rootWidth: 10, treeWidth: 5, rolloutDepth: 14,
          black: { budgetMs: 300, maxIters: 320 },
          white: { budgetMs: 260, maxIters: 300 },
        },
        clear: {
          rootWidth: 3, treeWidth: 3, rolloutDepth: 10,
          black: { budgetMs: 50, maxIters: 50 },
          white: { budgetMs: 50, maxIters: 50 },
        },
        other: {
          rootWidth: 6, treeWidth: 4, rolloutDepth: 12,
          black: { budgetMs: 100, maxIters: 120 },
          white: { budgetMs: 100, maxIters: 120 },
        },
      },
    },
  };

  function makeBoard(rows = DEFAULTS.rows, cols = DEFAULTS.cols) {
    return Array(rows * cols).fill(0);
  }

  function makeEdges(rows, cols, seed = Date.now()) {
    const random = seededRandom(seed);
    const horizontal = Array.from({ length: rows }, () =>
      Array.from({ length: cols - 1 }, () => random() < DEFAULTS.horizontalConnectivity)
    );
    const vertical = Array.from({ length: rows - 1 }, () =>
      Array.from({ length: cols }, () => random() < DEFAULTS.verticalConnectivity)
    );
    return { horizontal, vertical };
  }

  function seededRandom(seed) {
    let value = Number(seed) >>> 0;
    return function () {
      value = (value + 0x6d2b79f5) | 0;
      let n = value;
      n = Math.imul(n ^ (n >>> 15), n | 1);
      n ^= n + Math.imul(n ^ (n >>> 7), n | 61);
      return ((n ^ (n >>> 14)) >>> 0) / 4294967296;
    };
  }

  function buildGeometry(rows, cols, edges) {
    const size = rows * cols;
    const directions = [
      [0, 1], [0, -1], [1, 0], [-1, 0],
      [1, 1], [-1, -1], [1, -1], [-1, 1],
    ];
    const next = Array.from({ length: 8 }, () => Array(size).fill(-1));

    for (let r = 0; r < rows; r += 1) {
      for (let c = 0; c < cols; c += 1) {
        const from = r * cols + c;
        directions.forEach(([dr, dc], d) => {
          const nr = r + dr;
          const nc = c + dc;
          if (nr < 0 || nr >= rows || nc < 0 || nc >= cols) return;
          let connected = true;
          if (dr === 0) connected = edges.horizontal[r][Math.min(c, nc)];
          else if (dc === 0) connected = edges.vertical[Math.min(r, nr)][c];
          if (connected) next[d][from] = nr * cols + nc;
        });
      }
    }

    const windows = Array.from({ length: size }, () => []);
    const allWindows = [];
    for (let axis = 0; axis < 4; axis += 1) {
      const forward = next[axis * 2];
      const reverse = next[axis * 2 + 1];
      for (let start = 0; start < size; start += 1) {
        const cells = [start];
        let current = start;
        for (let i = 0; i < 4; i += 1) {
          current = forward[current];
          if (current < 0) break;
          cells.push(current);
        }
        if (cells.length !== 5) continue;
        const before = reverse[cells[0]];
        const after = forward[cells[4]];
        allWindows.push([cells[0], before, ...cells, after]);
        for (let i = 0; i < 5; i += 1) {
          const others = cells.filter((_, j) => j !== i);
          windows[cells[i]].push([
            axis * 10 + (4 - i), before, ...others, after,
          ]);
        }
      }
    }
    windows.forEach((list) => list.sort((a, b) => a[0] - b[0]));

    const ring = (radius) => Array.from({ length: size }, (_, e) => {
      const r = Math.floor(e / cols);
      const c = e % cols;
      const cells = [];
      for (let rr = Math.max(0, r - radius); rr < Math.min(rows, r + radius + 1); rr += 1) {
        for (let cc = Math.max(0, c - radius); cc < Math.min(cols, c + radius + 1); cc += 1) {
          if (rr !== r || cc !== c) cells.push(rr * cols + cc);
        }
      }
      return cells;
    });

    const lineNb2 = Array.from({ length: size }, (_, e) => {
      const seen = new Set();
      for (const direction of next) {
        const one = direction[e];
        if (one >= 0) {
          seen.add(one);
          const two = direction[one];
          if (two >= 0) seen.add(two);
        }
      }
      return [...seen].sort((a, b) => a - b);
    });

    return {
      rows, cols, size, next, windows, allWindows,
      nb1: ring(1), nb2: ring(2), lineNb2,
    };
  }

  function wins(board, geometry, e, color) {
    for (const [, before, a, b, c, d, after] of geometry.windows[e]) {
      if (board[a] === color && board[b] === color &&
          board[c] === color && board[d] === color &&
          (before < 0 || board[before] !== color) &&
          (after < 0 || board[after] !== color)) return true;
    }
    return false;
  }

  function lineResult(board, geometry, e, color) {
    const points = new Set();
    for (let axis = 0; axis < 4; axis += 1) {
      const forward = geometry.next[axis * 2];
      const reverse = geometry.next[axis * 2 + 1];
      let count = 1;
      let left = forward[e];
      while (left >= 0 && board[left] === color) {
        count += 1;
        left = forward[left];
      }
      let right = reverse[e];
      while (right >= 0 && board[right] === color) {
        count += 1;
        right = reverse[right];
      }
      if (count === 5) return { won: true, points };
      if (count >= 5) continue;
      if (left >= 0 && board[left] === 0) {
        let total = count + 1;
        let j = forward[left];
        while (j >= 0 && board[j] === color) {
          total += 1;
          j = forward[j];
        }
        if (total === 5) points.add(left);
      }
      if (right >= 0 && board[right] === 0) {
        let total = count + 1;
        let j = reverse[right];
        while (j >= 0 && board[j] === color) {
          total += 1;
          j = reverse[j];
        }
        if (total === 5) points.add(right);
      }
    }
    return { won: false, points };
  }

  function sideScore(color, isSelf, weight, diagWeight, ownFork2, oppFork2,
    w4, fours, live3, live2, diagLive3, diagLive2,
    c3, d3, c2, d2, c1, d1) {
    let score = w4 * (isSelf ? 1e7 : 1e6);
    if (fours >= 2) {
      score += isSelf ? 40000 + 2000 * (fours - 2)
        : (20000 + 2000 * (fours - 2)) * weight;
    } else if (fours === 1) {
      if (live3 >= 1) score += isSelf ? 15000 : 12000 * weight;
      else if (isSelf && color === 1) {
        score += live2 >= 1 ? 5000 + 800 * (live2 - 1) : 2800;
      } else score += (3000 + 500 * live2) * weight;
    } else if (live3 >= 2) {
      score += isSelf ? (color === 1 ? 9500 : 9000) : 8000 * weight;
    } else if (live3 === 1) {
      const multiplier = diagLive3 ? diagWeight : 1;
      if (isSelf && color === 1) {
        score += live2 >= 1
          ? 5200 * multiplier + 600 * (live2 - 1)
          : 2600 * multiplier;
      } else {
        score += (2500 * multiplier + (live2 >= 1 ? 1300 : 0)) * weight;
      }
    }
    if (live2 >= 2) {
      const fork = isSelf ? ownFork2 : oppFork2;
      score += fork * (isSelf && diagLive2 ? diagWeight : 1) * weight;
      score += 350 * (live2 - 2) * weight;
    } else if (live2 === 1) {
      score += 120 * (diagLive2 ? diagWeight : 1) * weight;
    }
    const threes = (c3 - d3) + d3 * diagWeight;
    const twos = (c2 - d2) + d2 * diagWeight;
    const ones = (c1 - d1) + d1 * diagWeight;
    return score + (threes * 120 + twos * 18 + ones * 3) * weight;
  }

  function evalBundle(board, geometry, e) {
    let bW4 = 0, bFours = 0, bLive3 = 0, bLive2 = 0;
    let bC3 = 0, bD3 = 0, bC2 = 0, bD2 = 0, bC1 = 0, bD1 = 0;
    let wW4 = 0, wFours = 0, wLive3 = 0, wLive2 = 0;
    let wC3 = 0, wD3 = 0, wC2 = 0, wD2 = 0, wC1 = 0, wD1 = 0;
    let bDiag3 = false, bDiag2 = false, wDiag3 = false, wDiag2 = false;
    let bPrev2 = -99, bPrev1 = -99, wPrev2 = -99, wPrev1 = -99;
    let bLast3 = -1, bLast2 = -1, wLast3 = -1, wLast2 = -1;

    for (const [idx, before, o0, o1, o2, o3, after] of geometry.windows[e]) {
      const values = [board[o0], board[o1], board[o2], board[o3]];
      const diagonal = idx >= 20;
      if (values.every((v) => v !== -1) &&
          (before < 0 || board[before] !== 1) &&
          (after < 0 || board[after] !== 1)) {
        const count = values.reduce((sum, v) => sum + v, 0);
        if (count === 0) {
          bC1 += 1; if (diagonal) bD1 += 1;
        } else if (count === 1) {
          bC2 += 1; if (diagonal) bD2 += 1;
          if (idx === bPrev1 + 1 && idx > bLast2) {
            bLive2 += 1; if (diagonal) bDiag2 = true; bLast2 = idx + 3;
          }
          bPrev1 = idx;
        } else if (count === 2) {
          bC3 += 1; if (diagonal) bD3 += 1;
          if (idx - bPrev2 <= 2 && idx > bLast3) {
            bLive3 += 1; if (diagonal) bDiag3 = true; bLast3 = idx + 3;
          }
          bPrev2 = idx;
        } else if (count === 3) bFours += 1;
        else bW4 += 1;
      }
      if (values.every((v) => v !== 1) &&
          (before < 0 || board[before] !== -1) &&
          (after < 0 || board[after] !== -1)) {
        const count = -values.reduce((sum, v) => sum + v, 0);
        if (count === 0) {
          wC1 += 1; if (diagonal) wD1 += 1;
        } else if (count === 1) {
          wC2 += 1; if (diagonal) wD2 += 1;
          if (idx === wPrev1 + 1 && idx > wLast2) {
            wLive2 += 1; if (diagonal) wDiag2 = true; wLast2 = idx + 3;
          }
          wPrev1 = idx;
        } else if (count === 2) {
          wC3 += 1; if (diagonal) wD3 += 1;
          if (idx - wPrev2 <= 2 && idx > wLast3) {
            wLive3 += 1; if (diagonal) wDiag3 = true; wLast3 = idx + 3;
          }
          wPrev2 = idx;
        } else if (count === 3) wFours += 1;
        else wW4 += 1;
      }
    }

    const black = PROFILE[1];
    const white = PROFILE[-1];
    const scoreBlack =
      sideScore(1, true, 1, black.diagW, black.ownFork2, black.oppFork2,
        bW4, bFours, bLive3, bLive2, bDiag3, bDiag2, bC3, bD3, bC2, bD2, bC1, bD1) +
      sideScore(1, false, black.defW, black.diagW, black.ownFork2, black.oppFork2,
        wW4, wFours, wLive3, wLive2, wDiag3, wDiag2, wC3, wD3, wC2, wD2, wC1, wD1);
    const scoreWhite =
      sideScore(-1, true, 1, white.diagW, white.ownFork2, white.oppFork2,
        wW4, wFours, wLive3, wLive2, wDiag3, wDiag2, wC3, wD3, wC2, wD2, wC1, wD1) +
      sideScore(-1, false, white.defW, white.diagW, white.ownFork2, white.oppFork2,
        bW4, bFours, bLive3, bLive2, bDiag3, bDiag2, bC3, bD3, bC2, bD2, bC1, bD1);

    const threatScore = (fours, live3, live2) => {
      if (fours >= 2) return 9000;
      if (fours === 1) return live3 >= 1 ? 7000 : 1600 + 400 * live2;
      if (live3 >= 2) return 6000;
      if (live3 === 1) return 2000 + (live2 >= 1 ? 900 : 0);
      if (live2 >= 2) return 1100;
      return live2 === 1 ? 120 : 0;
    };
    const bThreat = threatScore(bFours, bLive3, bLive2);
    const wThreat = threatScore(wFours, wLive3, wLive2);

    return [
      [scoreBlack, bFours, wFours, bLive3, wLive3, bLive2, wLive2],
      [scoreWhite, wFours, bFours, wLive3, bLive3, wLive2, bLive2],
      [bW4 > 0, wW4 > 0, bThreat, wThreat],
    ];
  }

  function candidatesNear(board, geometry, radius = 2) {
    const result = [];
    for (let e = 0; e < board.length; e += 1) {
      if (board[e] === 0 && geometry.lineNb2[e].some((j) => board[j] !== 0)) result.push(e);
    }
    if (result.length) return result;
    return board.flatMap((value, e) => value === 0 ? [e] : []);
  }

  function scanBlackWindows(board, geometry) {
    let total = 0;
    let maxStones = 0;
    const active = [];
    for (const [, before, c0, c1, c2, c3, c4, after] of geometry.allWindows) {
      const cells = [c0, c1, c2, c3, c4];
      if (cells.some((cell) => board[cell] === -1)) continue;
      if ((before >= 0 && board[before] === 1) ||
          (after >= 0 && board[after] === 1)) continue;
      const count = cells.reduce((sum, cell) => sum + board[cell], 0);
      total += 1;
      maxStones = Math.max(maxStones, count);
      if (total <= 25) active.push({ count, cells });
    }

    let destroy = null;
    if (total > 0 && total <= 25) {
      destroy = new Map();
      for (const { count, cells } of active) {
        const weight = count >= 2 ? 10 : count === 1 ? 3 : 1;
        for (const cell of cells) {
          if (board[cell] === 0) destroy.set(cell, (destroy.get(cell) || 0) + weight);
        }
      }
    }
    return { total, maxStones, destroy };
  }

  function room(board, geometry, e, color) {
    return geometry.windows[e].reduce((sum, [, , a, b, c, d]) =>
      sum + Number(![board[a], board[b], board[c], board[d]].includes(-color)), 0);
  }

  function findThreatMoves(board, geometry, color, candidates) {
    const result = [];
    for (const e of candidates) {
      if (board[e] !== 0) continue;
      const outcome = lineResult(board, geometry, e, color);
      if (outcome.won || outcome.points.size) result.push({ move: e, ...outcome });
    }
    return result;
  }

  function findVcf(board, geometry, color, firstFours, deadline, maxDepth = 12) {
    for (const entry of firstFours) {
      if (entry.won || entry.points.size >= 2) {
        return { move: entry.move, line: new Set([entry.move, ...entry.points]) };
      }
    }
    if (!firstFours.length) return null;

    function search(depth, fours, forced) {
      if (performance.now() >= deadline) return null;
      for (const entry of fours) {
        if (entry.won || entry.points.size >= 2) {
          return { move: entry.move, line: new Set([entry.move, ...entry.points]) };
        }
      }
      if (depth <= 1 || !fours.length) return null;
      const ordered = [...fours].sort((a, b) =>
        evalBundle(board, geometry, b.move)[color === 1 ? 0 : 1][0] -
        evalBundle(board, geometry, a.move)[color === 1 ? 0 : 1][0]);
      for (const entry of ordered) {
        if (performance.now() >= deadline) return null;
        const block = entry.points.values().next().value;
        board[entry.move] = color;
        board[block] = -color;
        const counter = lineResult(board, geometry, block, -color);
        let continuation = null;
        if (!counter.won && counter.points.size <= 1) {
          const forcedNext = counter.points.size ? counter.points.values().next().value : null;
          const nextFours = forcedNext == null
            ? findThreatMoves(board, geometry, color,
              candidatesNear(board, geometry).filter((e) => geometry.lineNb2[e].some((j) => board[j] === color)))
            : findThreatMoves(board, geometry, color, [forcedNext]);
          continuation = search(depth - 1, nextFours, forcedNext);
        }
        board[entry.move] = 0;
        board[block] = 0;
        if (continuation) {
          continuation.line.add(entry.move);
          for (const p of entry.points) continuation.line.add(p);
          return { move: entry.move, line: continuation.line };
        }
      }
      return null;
    }

    for (const depth of [2, 3, 4, 6, 8, maxDepth]) {
      const result = search(depth, firstFours, null);
      if (result) return result;
      if (performance.now() >= deadline) break;
    }
    return null;
  }

  function quickLeafBlackProbability(board, geometry, colToMove, cutoffBlack) {
    const pool = board.flatMap((value, e) =>
      value === 0 && geometry.nb1[e].some((j) => board[j] !== 0) ? [e] : []);
    if (!pool.length) return cutoffBlack;
    let blackWins = 0, whiteWins = 0, blackMax = 0, whiteMax = 0;
    let blackTotal = 0, whiteTotal = 0;
    for (const e of pool) {
      const bundle = evalBundle(board, geometry, e);
      const [bWin, wWin, bScore, wScore] = bundle[2];
      if (bWin) blackWins += 1;
      if (wWin) whiteWins += 1;
      blackMax = Math.max(blackMax, bScore);
      whiteMax = Math.max(whiteMax, wScore);
      blackTotal += bScore;
      whiteTotal += wScore;
    }
    if (colToMove === 1) {
      if (blackWins) return 0.97;
      if (whiteWins >= 2) return 0.03;
    } else {
      if (whiteWins) return 0.03;
      if (blackWins >= 2) return 0.97;
    }
    const blackWeight = colToMove === 1 ? 1.25 : 1;
    const whiteWeight = colToMove === -1 ? 1.25 : 1;
    const diff = blackWeight * (blackMax + 0.25 * blackTotal) -
      whiteWeight * (whiteMax + 0.25 * whiteTotal);
    const t = diff / (2600 + Math.abs(diff));
    return t >= 0
      ? cutoffBlack + (0.95 - cutoffBlack) * t
      : cutoffBlack + (cutoffBlack - 0.05) * t;
  }

  function bestMove(state, color, options = {}) {
    const start = performance.now();
    const preset = SEARCH_PRESETS[options.difficulty] || SEARCH_PRESETS.medium;
    const hardLimitMs = options.hardLimitMs ?? preset.hardLimitMs;
    const hardEnd = start + hardLimitMs;
    const { board, rows, cols, edges } = state;
    const geometry = state.geometry || buildGeometry(rows, cols, edges);
    const empties = board.flatMap((value, e) => value === 0 ? [e] : []);
    if (!empties.length) return [-1, -1];
    const stones = board.length - empties.length;
    const me = Number(color);
    const center = Math.floor(rows / 2) * cols + Math.floor(cols / 2);
    const offCenter = (e) => Math.abs(Math.floor(e / cols) - Math.floor(rows / 2)) +
      Math.abs(e % cols - Math.floor(cols / 2));
    const roomScore = (e, side) => room(board, geometry, e, side) +
      room(board, geometry, e, -side);

    if (stones === 0) {
      const opening = [center, ...geometry.nb2[center]]
        .filter((e) => board[e] === 0)
        .sort((a, b) => roomScore(b, me) - roomScore(a, me) ||
          offCenter(a) - offCenter(b));
      return [Math.floor(opening[0] / cols), opening[0] % cols];
    }
    if (stones === 1) {
      const stone = board.findIndex((value) => value !== 0);
      const replies = geometry.nb1[stone].filter((e) => board[e] === 0);
      const pick = replies.sort((a, b) =>
        roomScore(b, me) - roomScore(a, me) || offCenter(a) - offCenter(b))[0];
      return [Math.floor(pick / cols), pick % cols];
    }

    const nearby = candidatesNear(board, geometry);
    const myWins = empties.filter((e) => wins(board, geometry, e, me));
    if (myWins.length) {
      return [Math.floor(myWins[0] / cols), myWins[0] % cols];
    }
    const oppWins = empties.filter((e) => wins(board, geometry, e, -me));
    if (oppWins.length) {
      const block = oppWins.sort((a, b) =>
        evalBundle(board, geometry, b)[me === 1 ? 0 : 1][0] -
        evalBundle(board, geometry, a)[me === 1 ? 0 : 1][0])[0];
      return [Math.floor(block / cols), block % cols];
    }

    const blackWindows = scanBlackWindows(board, geometry);
    if (blackWindows.total === 0) {
      const pick = [...nearby].sort((a, b) =>
        evalBundle(board, geometry, b)[meSlotFor(me)][0] -
        evalBundle(board, geometry, a)[meSlotFor(me)][0])[0];
      return [Math.floor(pick / cols), pick % cols];
    }

    const rootBundles = new Map();
    const bundleAt = (e) => {
      if (!rootBundles.has(e)) rootBundles.set(e, evalBundle(board, geometry, e));
      return rootBundles.get(e);
    };
    const meSlot = me === 1 ? 0 : 1;
    const rootEvals = new Map(nearby.map((e) => [e, bundleAt(e)[meSlot]]));
    let maxMyLive3 = 0, maxOppLive3 = 0, maxMyLive2 = 0, maxOppLive2 = 0;
    let opponentLive3Cells = 0;
    let own43 = false, opp43 = false, opp32 = false;
    const opponentKillers = [];
    for (const [e, ev] of rootEvals) {
      maxMyLive3 = Math.max(maxMyLive3, ev[3]);
      maxOppLive3 = Math.max(maxOppLive3, ev[4]);
      maxMyLive2 = Math.max(maxMyLive2, ev[5]);
      maxOppLive2 = Math.max(maxOppLive2, ev[6]);
      if (ev[4] > 0) opponentLive3Cells += 1;
      own43 ||= ev[1] > 0 && ev[3] > 0;
      opp43 ||= ev[2] > 0 && ev[4] > 0;
      opp32 ||= ev[4] > 0 && ev[6] > 0;
      if (ev[2] >= 2 || ev[4] >= 2 || (ev[2] && ev[4])) opponentKillers.push(e);
    }

    const ownFours = findThreatMoves(board, geometry, me, empties);
    const ownForks = ownFours.filter((x) => x.points.size >= 2);
    if (ownForks.length) {
      const pick = ownForks.sort((a, b) =>
        bundleAt(b.move)[meSlot][0] - bundleAt(a.move)[meSlot][0])[0].move;
      return [Math.floor(pick / cols), pick % cols];
    }

    const vcfBudget = Math.min(115, options.vcfBudgetMs ?? preset.vcfBudgetMs);
    const ownVcf = findVcf(board, geometry, me, ownFours,
      Math.min(hardEnd, start + vcfBudget * PROFILE[me].ownVcfShare));
    if (ownVcf) {
      return [Math.floor(ownVcf.move / cols), ownVcf.move % cols];
    }

    const oppFours = findThreatMoves(board, geometry, -me, empties);
    const oppForks = oppFours.filter((x) => x.points.size >= 2);
    const oppVcf = oppForks.length ? null : findVcf(
      board, geometry, -me, oppFours, Math.min(hardEnd, start + vcfBudget));

    if (me === -1 && !oppForks.length && !oppVcf &&
        blackWindows.destroy && blackWindows.maxStones <= 2 &&
        maxOppLive3 === 0 && maxOppLive2 < 2) {
      const pick = [...blackWindows.destroy.keys()].sort((a, b) =>
        blackWindows.destroy.get(b) - blackWindows.destroy.get(a) ||
        bundleAt(b)[meSlot][0] - bundleAt(a)[meSlot][0])[0];
      return [Math.floor(pick / cols), pick % cols];
    }

    let rootCandidates = nearby;
    if (oppForks.length || oppVcf) {
      const critical = new Set();
      if (oppForks.length) {
        for (const fork of oppForks) {
          critical.add(fork.move);
          for (const p of fork.points) critical.add(p);
        }
      } else {
        for (const e of oppVcf.line) critical.add(e);
      }
      for (const four of ownFours) critical.add(four.move);
      const candidates = [...critical].filter((e) => board[e] === 0);
      const evaluated = candidates.map((e) => ({
        move: e,
        score: bundleAt(e)[meSlot][0],
        direct: !oppFours.some((f) =>
          f.points.size >= 2 && e !== f.move && !f.points.has(e)),
      }));
      const verified = [];
      const unchecked = [];
      const rejected = [];
      const defenceEnd = Math.min(hardEnd, performance.now() + preset.defenceBudgetMs);
      for (const candidate of evaluated.sort((a, b) => b.score - a.score)) {
        if (performance.now() >= defenceEnd) {
          unchecked.push(candidate);
          continue;
        }
        board[candidate.move] = me;
        let safe = lineResult(board, geometry, candidate.move, me).won;
        if (!safe) {
          const emptyAfter = empties.filter((e) => board[e] === 0);
          const opponentWinsAfter = emptyAfter.some((e) => wins(board, geometry, e, -me));
          if (opponentWinsAfter) safe = false;
          else {
            const afterFours = findThreatMoves(board, geometry, -me, emptyAfter);
            if (afterFours.some((f) => f.points.size >= 2)) safe = false;
            else {
              const checkEnd = Math.min(defenceEnd,
                performance.now() + preset.defenceCheckMs);
              const counterVcf = findVcf(board, geometry, -me, afterFours, checkEnd);
              if (counterVcf) safe = false;
              else if (performance.now() >= checkEnd) unchecked.push(candidate);
              else safe = true;
            }
          }
        }
        board[candidate.move] = 0;
        if (safe && candidate.direct) verified.push(candidate);
        else if (!rejected.includes(candidate) && !unchecked.includes(candidate)) {
          rejected.push(candidate);
        }
      }
      const preferred = verified.length ? verified : unchecked.length ? unchecked : rejected;
      rootCandidates = (preferred.length ? preferred : evaluated)
        .sort((a, b) => Number(b.direct) - Number(a.direct) || b.score - a.score)
        .map((x) => x.move);
    } else if (opponentKillers.length) {
      const candidates = [...new Set([
        ...rootCandidates
          .slice()
          .sort((a, b) => bundleAt(b)[meSlot][0] - bundleAt(a)[meSlot][0])
          .slice(0, 20),
        ...opponentKillers,
      ])].filter((e) => board[e] === 0);
      const directSafe = [];
      const counterFours = [];
      for (const e of candidates) {
        board[e] = me;
        let safe = true;
        for (const threat of opponentKillers) {
          if (threat === e) continue;
          const ev = evalBundle(board, geometry, threat)[meSlot];
          if (ev[2] >= 2 || ev[4] >= 2 || (ev[2] >= 1 && ev[4] >= 1)) {
            safe = false;
            break;
          }
        }
        if (safe) directSafe.push(e);
        else if (lineResult(board, geometry, e, me).points.size) counterFours.push(e);
        board[e] = 0;
      }
      if (directSafe.length) rootCandidates = directSafe;
      else if (counterFours.length) {
        rootCandidates = [...new Set([...counterFours, ...opponentKillers])]
          .filter((e) => board[e] === 0);
      }
    }

    let bestRootScore = -Infinity, secondRootScore = -Infinity;
    for (const e of rootCandidates) {
      const score = bundleAt(e)[meSlot][0];
      if (score > bestRootScore) {
        secondRootScore = bestRootScore;
        bestRootScore = score;
      } else if (score > secondRootScore) secondRootScore = score;
    }

    // Narrow VCT checks are most useful for Black, which must force a win.
    if (me === 1 && !oppForks.length && !oppVcf &&
        stones >= 6 && (maxMyLive3 >= 1 || maxMyLive2 >= 2)) {
      const vctMove = findVct(board, geometry, me,
        Math.min(hardEnd, start + preset.vctBudgetMs));
      if (vctMove !== null) {
        return [Math.floor(vctMove / cols), vctMove % cols];
      }
    }

    let cutoffBlack = 0.40;
    if (me === 1) {
      cutoffBlack = 0.24 + 0.18 * Math.min(
        1, blackWindows.total / Math.max(1, geometry.allWindows.length));
    }
    const crisis = oppForks.length || oppVcf || maxOppLive3 >= 2 || opp43 ||
      maxMyLive3 >= 2 || own43;
    let tierName;
    if (crisis) {
      tierName = "crisis";
    } else if (maxMyLive3 || maxMyLive2 >= 2 || opp32 || maxOppLive2 >= 2 ||
        (me === -1 && opponentLive3Cells >= 4)) {
      tierName = "tactical";
    } else if (bestRootScore >= 1.8 * Math.max(secondRootScore, 1)) {
      tierName = "clear";
    } else {
      tierName = "other";
    }
    const tier = preset.tiers[tierName];
    const sideBudget = tier[me === 1 ? "black" : "white"];
    const { rootWidth, treeWidth, rolloutDepth } = tier;
    const { budgetMs: budget, maxIters } = sideBudget;
    const moveEnd = Math.min(hardEnd, performance.now() + budget);
    const rootMoves = rootCandidates
      .sort((a, b) => bundleAt(a)[meSlot][0] - bundleAt(b)[meSlot][0])
      .slice(-rootWidth);
    if (!rootMoves.length) {
      return [Math.floor(empties[0] / cols), empties[0] % cols];
    }
    if (rootMoves.length === 1) {
      return [Math.floor(rootMoves[0] / cols), rootMoves[0] % cols];
    }
    const initVisits = maxIters <= 80 ? 1 : 2;
    const root = makeNode(null, rootMoves, 0.5, initVisits);
    let iterations = 0;

    while (root.result == null && iterations < maxIters &&
           performance.now() < moveEnd) {
      iterations += 1;
      const position = {
        board: board.slice(),
        remaining: empties.length,
        forced: null,
        nearby: new Set(nearby),
      };
      let node = root;
      let toMove = me;
      const path = [{ node, toMove }];

      while (node.result == null) {
        if (node.untried == null) {
          node.untried = generateMoves(position, geometry, toMove, treeWidth, bundleAt, meSlot);
        }
        const live = node.children.filter((child) => child.result !== -toMove);
        const width = node === root ? rootWidth : treeWidth;
        if (node.untried.length && (node.children.length < width || !live.length)) {
          const move = node.untried.pop();
          const span = Math.min(width, node.children.length + node.untried.length);
          const rank = Math.min(node.children.length, span - 1);
          const prior = 0.5 + 0.15 * (1 - 2 * rank / Math.max(1, span - 1));
          const child = makeNode(move, null, prior, initVisits);
          node.children.push(child);
          child.result = play(position, geometry, move, toMove);
          node = child;
          toMove = -toMove;
          path.push({ node, toMove });
          break;
        }
        if (!live.length) {
          node.result = -toMove;
          break;
        }
        const parentVisits = Math.max(1, node.visits);
        const selected = live.reduce((best, child) => {
          const uct = child.value / child.visits +
            PROFILE[me].cUct * Math.sqrt(Math.log(parentVisits) / child.visits);
          return !best || uct > best.uct ? { child, uct } : best;
        }, null).child;
        if (selected.result == null) play(position, geometry, selected.move, toMove);
        node = selected;
        toMove = -toMove;
        path.push({ node, toMove });
      }

      const blackProbability = node.result != null
        ? (node.result === 1 ? 1 : 0)
        : evaluateLeaf(position, geometry, toMove, rolloutDepth, cutoffBlack);
      for (let i = path.length - 1; i >= 0; i -= 1) {
        const item = path[i];
        const n = item.node;
        if (n.result == null && n.children.length) {
          if (n.children.some((child) => child.result === item.toMove)) {
            n.result = item.toMove;
          } else if (!n.untried.length &&
              n.children.every((child) => child.result === -item.toMove)) {
            n.result = -item.toMove;
          }
        }
        n.visits += 1;
        n.value += item.toMove === -1 ? blackProbability : 1 - blackProbability;
      }
    }

    function meSlotFor(color) {
      return color === 1 ? 0 : 1;
    }

    const liveRoot = root.children.filter((child) => child.result !== -me);
    const chosen = liveRoot.length
      ? liveRoot.sort((a, b) => Number(b.result === me) - Number(a.result === me) ||
        b.visits - a.visits)[0]
      : (root.untried.length ? { move: root.untried[root.untried.length - 1] } :
        root.children.sort((a, b) => b.visits - a.visits)[0]);
    return [Math.floor(chosen.move / cols), chosen.move % cols];
  }

  function makeNode(move, untried, prior, visits = 1) {
    return {
      move, untried, children: [], visits, value: visits * prior, result: null,
    };
  }

  function generateMoves(position, geometry, color, cap, bundleAt, meSlot) {
    const board = position.board;
    if (position.forced != null) return [position.forced];
    const pool = [...position.nearby].filter((e) => board[e] === 0);
    if (!pool.length) return board.flatMap((v, e) => v === 0 ? [e] : []);
    const scores = pool.map((e) => {
      const bundle = evalBundle(board, geometry, e);
      const ev = bundle[color === 1 ? 0 : 1];
      const result = lineResult(board, geometry, e, color);
      return { move: e, score: ev[0], ownWins: result.won, ownPoints: result.points.size };
    });
    const winning = scores.filter((x) => x.ownWins);
    if (winning.length) return [winning[0].move];
    const opponentWins = pool.filter((e) => wins(board, geometry, e, -color));
    if (opponentWins.length) return opponentWins;
    const forks = scores.filter((x) => x.ownPoints >= 2);
    if (forks.length) return [forks.sort((a, b) => b.score - a.score)[0].move];
    scores.sort((a, b) => a.score - b.score || a.move - b.move);
    return scores.slice(-cap).map((x) => x.move);
  }

  function play(position, geometry, move, color) {
    const board = position.board;
    board[move] = color;
    position.remaining -= 1;
    const result = lineResult(board, geometry, move, color);
    if (result.won) return color;
    if (position.remaining === 0) return -1;
    if (position.forced != null && move !== position.forced) return -color;
    if (result.points.size >= 2) return color;
    position.forced = result.points.size === 1 ? result.points.values().next().value : null;
    position.nearby.delete(move);
    for (const e of geometry.lineNb2[move]) if (board[e] === 0) position.nearby.add(e);
    return null;
  }

  function evaluateLeaf(position, geometry, color, depth, cutoffBlack) {
    const board = position.board;
    let forced = position.forced;
    let remaining = position.remaining;
    let toMove = color;
    let steps = depth;
    while (forced != null && steps > 0) {
      const move = forced;
      board[move] = toMove;
      remaining -= 1;
      steps -= 1;
      const result = lineResult(board, geometry, move, toMove);
      if (result.won || result.points.size >= 2) return toMove === 1 ? 1 : 0;
      if (remaining === 0) return 0;
      forced = result.points.size === 1 ? result.points.values().next().value : null;
      toMove = -toMove;
    }
    return quickLeafBlackProbability(board, geometry, toMove, cutoffBlack);
  }

  function findVct(board, geometry, attacker, deadline) {
    // A compact bounded threat-space search for forcing fours and live threes.
    function search(depth, forced) {
      if (performance.now() >= deadline) return null;
      const pool = forced == null
        ? candidatesNear(board, geometry)
        : [forced];
      const candidates = [];
      for (const e of pool) {
        if (board[e] !== 0) continue;
        const result = lineResult(board, geometry, e, attacker);
        if (result.won || result.points.size >= 2) return e;
        if (result.points.size) candidates.push({ move: e, points: result.points });
        else {
          const ev = evalBundle(board, geometry, e)[attacker === 1 ? 0 : 1];
          if (ev[3] > 0) candidates.push({ move: e, live3: true, score: ev[0] });
        }
      }
      candidates.sort((a, b) => Number(Boolean(b.points)) - Number(Boolean(a.points)) ||
        (b.score || 0) - (a.score || 0));
      for (const candidate of candidates.slice(0, 5)) {
        if (candidate.points) {
          if (depth <= 1) continue;
          const block = candidate.points.values().next().value;
          board[candidate.move] = attacker;
          board[block] = -attacker;
          const response = lineResult(board, geometry, block, -attacker);
          const result = !response.won && response.points.size <= 1
            ? search(depth - 1, response.points.size ? response.points.values().next().value : null)
            : null;
          board[candidate.move] = 0;
          board[block] = 0;
          if (result != null) return candidate.move;
          continue;
        }
        if (!candidate.live3 || depth <= 1) continue;
        board[candidate.move] = attacker;
        const defensiveFours = findThreatMoves(board, geometry, -attacker,
          candidatesNear(board, geometry));
        if (defensiveFours.some((f) => f.won || f.points.size >= 2)) {
          board[candidate.move] = 0;
          continue;
        }
        const replies = new Set();
        const local = candidatesNear(board, geometry);
        for (const f of findThreatMoves(board, geometry, attacker, local)) {
          if (f.won || f.points.size >= 2) replies.add(f.move);
          for (const p of f.points) replies.add(p);
        }
        for (const f of defensiveFours) replies.add(f.move);
        let allLose = replies.size > 0 && replies.size <= 6;
        for (const reply of replies) {
          if (performance.now() >= deadline) { allLose = false; break; }
          board[reply] = -attacker;
          const ownCounter = lineResult(board, geometry, reply, -attacker);
          const result = !ownCounter.won && ownCounter.points.size < 2
            ? search(depth - 1, ownCounter.points.size ? ownCounter.points.values().next().value : null)
            : null;
          board[reply] = 0;
          if (result == null) { allLose = false; break; }
        }
        board[candidate.move] = 0;
        if (allLose) return candidate.move;
      }
      return null;
    }
    for (const depth of [2, 3, 4]) {
      const result = search(depth, null);
      if (result != null) return result;
      if (performance.now() >= deadline) break;
    }
    return null;
  }

  function checkResult(state) {
    const { board, rows, cols, geometry } = state;
    for (let e = 0; e < board.length; e += 1) {
      const color = board[e];
      if (!color) continue;
      for (let axis = 0; axis < 4; axis += 1) {
        let count = 1;
        let cell = geometry.next[axis * 2][e];
        while (cell >= 0 && board[cell] === color) {
          count += 1;
          cell = geometry.next[axis * 2][cell];
        }
        cell = geometry.next[axis * 2 + 1][e];
        while (cell >= 0 && board[cell] === color) {
          count += 1;
          cell = geometry.next[axis * 2 + 1][cell];
        }
        if (count === 5) return { gameover: true, winner: color };
      }
    }
    if (board.every((value) => value !== 0)) return { gameover: true, winner: -1 };
    return { gameover: false, winner: 0 };
  }

  root.GomokuAI = {
    DEFAULTS,
    SEARCH_PRESETS,
    makeBoard,
    makeEdges,
    buildGeometry,
    bestMove,
    checkResult,
    wins,
  };
})(globalThis);
