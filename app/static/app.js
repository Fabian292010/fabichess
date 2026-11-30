// FabiChess board: chessground + server as the rules authority.
// The user plays White; after each legal move the server replies with
// Stockfish (limited by the chosen Elo) playing Black.
// When a puzzle is active, board moves go to the puzzle endpoint
// instead, and the server plays the opponent's reply.

import { Chessground } from './vendor/chessground/chessground.js';

const START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const statusEl = document.getElementById('status');
const evalEl = document.getElementById('eval');
const eloEl = document.getElementById('elo');

let fen = START_FEN;
let busy = false;
let puzzle = null; // active puzzle {id, fen, rating, themes} or null

const ground = Chessground(document.getElementById('board'), {
  fen: START_FEN,
  orientation: 'white',
  movable: {
    color: 'white',
    free: false,
    dests: await destsFor(START_FEN),
    events: { after: onUserMove },
  },
});

async function destsFor(fenValue) {
  const res = await fetch(`/api/legal-moves?fen=${encodeURIComponent(fenValue)}`);
  if (!res.ok) return new Map();
  const { dests } = await res.json();
  return new Map(Object.entries(dests));
}

function sideToMove(fenValue) {
  return fenValue.split(' ')[1] === 'b' ? 'black' : 'white';
}

async function setBoardFen(fenValue) {
  fen = fenValue;
  const side = sideToMove(fenValue);
  ground.set({
    fen: fenValue,
    orientation: side,
    movable: { color: side, dests: await destsFor(fenValue) },
  });
}

async function onUserMove(orig, dest) {
  if (busy) return;
  busy = true;
  const uci = orig + dest + (promotionPiece(orig, dest) || '');
  if (puzzle) {
    await tryPuzzleMove(uci);
    busy = false;
    return;
  }
  statusEl.textContent = 'El rival piensa…';
  try {
    const res = await fetch('/api/move', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fen, uci, elo: Number(eloEl.value) }),
    });
    if (!res.ok) {
      const detail = (await res.json()).detail || 'jugada no válida';
      statusEl.textContent = `Jugada rechazada: ${detail}`;
      ground.set({ fen });
      busy = false;
      return;
    }
    const data = await res.json();
    if (data.error) {
      statusEl.textContent = `Motor no disponible: ${data.error}`;
      ground.set({ fen, movable: { dests: await destsFor(fen) } });
      busy = false;
      return;
    }
    fen = data.fen;
    ground.set({ fen, movable: { dests: await destsFor(fen) } });
    statusEl.textContent = data.game_over
      ? `Partida terminada: ${data.outcome || ''}`
      : 'Tu turno: juega con blancas.';
  } catch (err) {
    statusEl.textContent = 'Sin conexión con el servidor. Inténtalo luego.';
    ground.set({ fen });
  }
  busy = false;
}

function promotionPiece(orig, dest) {
  // Auto-queen, like the web app: promotion always to queen.
  const rank = dest[1];
  const piece = ground.state.pieces.get(orig);
  return piece && piece.role === 'pawn' && (rank === '8' || rank === '1') ? 'q' : '';
}

document.getElementById('new-game').addEventListener('click', async () => {
  puzzle = null;
  document.getElementById('exit-puzzle').hidden = true;
  fen = START_FEN;
  ground.set({ fen, orientation: 'white', movable: { color: 'white', dests: await destsFor(fen) } });
  statusEl.textContent = 'Tu turno: juega con blancas.';
  evalEl.textContent = '';
});

document.getElementById('analyse').addEventListener('click', async () => {
  evalEl.textContent = 'Analizando…';
  try {
    const res = await fetch('/api/analyse', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ fen, depth: 13, multipv: 3 }),
    });
    const data = await res.json();
    if (!data.ok) {
      evalEl.textContent = `Motor no disponible: ${data.error}`;
      return;
    }
    const lines = data.lines.map((line) => {
      const score = line.mate !== null && line.mate !== undefined
        ? `#${line.mate}` : (line.score_cp / 100).toFixed(2);
      return `${line.best_move} (${score})`;
    });
    evalEl.textContent = `Mejores jugadas: ${lines.join(' · ')}`;
  } catch {
    evalEl.textContent = 'Sin conexión con el servidor.';
  }
});

// --- Mis partidas: import, list, review -------------------------------

const gamesStatusEl = document.getElementById('games-status');
const gamesListEl = document.getElementById('games-list');
const reviewEl = document.getElementById('review');
let reviewGameId = null;
let reviewFilter = 'all';

async function loadGames() {
  const res = await fetch('/api/games');
  if (!res.ok) return;
  const { games } = await res.json();
  gamesListEl.innerHTML = '';
  for (const g of games) {
    const li = document.createElement('li');
    const date = g.end_time ? new Date(g.end_time * 1000).toLocaleDateString('es') : '';
    // Show the user's own official accuracy, not always White's.
    const userAcc = g.user_color === 'black' ? g.accuracy_black : g.accuracy_white;
    const acc = userAcc
      ? ` · precisión oficial: ${userAcc.value}%` : '';
    li.textContent = `vs ${g.opponent} · ${g.result} · ${g.opening || ''} · ${date}${acc} · ${g.analysis_status}`;
    li.addEventListener('click', () => showReview(g.id, g));
    gamesListEl.appendChild(li);
  }
}

document.getElementById('import-games').addEventListener('click', async () => {
  const username = document.getElementById('games-user').value.trim();
  gamesStatusEl.textContent = 'Importando…';
  try {
    const res = await fetch('/api/games/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source: 'chesscom', username }),
    });
    if (!res.ok) {
      gamesStatusEl.textContent = `No se pudo importar: ${(await res.json()).detail || res.status}`;
      return;
    }
    const data = await res.json();
    gamesStatusEl.textContent = `${data.imported} partidas nuevas.`;
    await loadGames();
  } catch {
    gamesStatusEl.textContent = 'Sin conexión con el servidor.';
  }
});

async function showReview(gameId, game) {
  reviewGameId = gameId;
  reviewEl.hidden = false;
  if (game.opponent) {
    document.getElementById('review-title').textContent =
      `vs ${game.opponent} · ${game.result}`;
  }
  const res = await fetch(`/api/games/${gameId}/review?filter=${reviewFilter}`);
  const data = await res.json();
  if (data.status !== 'done') {
    document.getElementById('review-precision').textContent =
      data.status === 'running'
        ? `Analizando… ${data.progress}%` : `Análisis: ${data.status}`;
    document.getElementById('review-moves').innerHTML = '';
    return;
  }
  const p = data.precision;
  // "tú" is whichever colour Fabián played in this game, from the
  // review payload (falling back to the list entry passed in).
  const userColor = data.user_color || game.user_color || 'white';
  const rivalColor = userColor === 'white' ? 'black' : 'white';
  const official = data.official_accuracy
    ? ` Precisión oficial: ${data.official_accuracy[userColor]}% (tú) / ${data.official_accuracy[rivalColor]}% (rival).`
    : '';
  document.getElementById('review-precision').textContent =
    `${data.precision_label}: ${p[userColor]}% (tú) / ${p[rivalColor]}% (rival).${official}`;
  const ol = document.getElementById('review-moves');
  ol.innerHTML = '';
  const jump = new Set(data.jump_to || []);
  data.moves.forEach((m) => {
    const li = document.createElement('li');
    li.textContent = `${m.san} ${m.sign}`;
    if (jump.has(m.ply)) li.classList.add('jump');
    li.addEventListener('click', () => {
      fen = m.fen_after;
      ground.set({ fen, movable: { dests: new Map() } });
    });
    ol.appendChild(li);
  });
}

document.querySelectorAll('#review [data-filter]').forEach((btn) => {
  btn.addEventListener('click', async () => {
    reviewFilter = btn.dataset.filter;
    if (reviewGameId) {
      const game = { opponent: '', result: '' };
      await showReview(reviewGameId, game);
    }
  });
});

document.getElementById('analyse-game').addEventListener('click', async () => {
  if (!reviewGameId) return;
  await fetch(`/api/games/${reviewGameId}/analyse`, { method: 'POST' });
  const poll = setInterval(async () => {
    const res = await fetch(`/api/games/${reviewGameId}/review?filter=${reviewFilter}`);
    const data = await res.json();
    if (data.status === 'done' || data.status === 'error') {
      clearInterval(poll);
      await showReview(reviewGameId, { opponent: '', result: '' });
    } else {
      document.getElementById('review-precision').textContent =
        `Analizando… ${data.progress}%`;
    }
  }, 2000);
});

document.getElementById('narrate').addEventListener('click', async () => {
  if (!reviewGameId) return;
  const el = document.getElementById('narration');
  el.textContent = 'Aurelio está pensando…';
  try {
    const res = await fetch(`/api/games/${reviewGameId}/narration`);
    if (!res.ok) {
      el.textContent = res.status === 409
        ? 'Analiza primero la partida para que Aurelio la narre.'
        : 'No se pudo cargar la narración.';
      return;
    }
    el.textContent = (await res.json()).narration;
  } catch {
    el.textContent = 'Sin conexión con el servidor.';
  }
});

loadGames();

// --- Plan de 84 días ---------------------------------------------------

const planStatusEl = document.getElementById('plan-status');
let planTodayDay = null;

async function loadPlan() {
  try {
    const res = await fetch('/api/plan/today');
    if (!res.ok) return;
    const day = await res.json();
    planTodayDay = day.day;
    document.getElementById('plan-today-title').textContent =
      `Día ${day.day}: ${day.title || ''}`;
    document.getElementById('plan-today-lesson').textContent = day.lesson || '';
    planStatusEl.textContent = day.completed
      ? `Día ${day.day} hecho · ${day.completed_count}/84 días · racha ${day.streak}`
      : `Día ${day.day} · ${day.completed_count}/84 días · racha ${day.streak}`;
  } catch {
    planStatusEl.textContent = 'Sin conexión con el servidor.';
  }
}

document.getElementById('plan-done').addEventListener('click', async () => {
  if (!planTodayDay) return;
  try {
    await fetch(`/api/plan/day/${planTodayDay}/done`, { method: 'POST' });
    await loadPlan();
  } catch {
    planStatusEl.textContent = 'Sin conexión con el servidor.';
  }
});

loadPlan();

// --- Puzzles -----------------------------------------------------------

const puzzleStatusEl = document.getElementById('puzzle-status');

async function tryPuzzleMove(uci) {
  try {
    const res = await fetch(`/api/puzzles/${puzzle.id}/try`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ uci }),
    });
    const data = await res.json();
    if (!data.legal) {
      puzzleStatusEl.textContent = 'Jugada ilegal: el tablero vuelve atrás.';
      ground.set({ fen });
      return;
    }
    if (!data.correct) {
      puzzleStatusEl.textContent = 'No es esa. Inténtalo de nuevo desde el inicio.';
      await setBoardFen(puzzle.fen);
      return;
    }
    fen = data.fen;
    if (data.solved) {
      puzzleStatusEl.textContent = '¡Resuelto! Toca «Nuevo puzzle» para otro.';
      ground.set({ fen });
      return;
    }
    puzzleStatusEl.textContent = data.next_move
      ? `Bien. El rival juega ${data.next_move}: te toca.`
      : 'Bien: te toca.';
    await setBoardFen(data.fen);
  } catch {
    puzzleStatusEl.textContent = 'Sin conexión con el servidor.';
    ground.set({ fen });
  }
}

document.getElementById('new-puzzle').addEventListener('click', async () => {
  const theme = document.getElementById('puzzle-theme').value;
  const params = new URLSearchParams({ rating: '1354' });
  if (theme) params.set('theme', theme);
  puzzleStatusEl.textContent = 'Buscando puzzle…';
  try {
    const res = await fetch(`/api/puzzles?${params}`);
    if (!res.ok) {
      puzzleStatusEl.textContent = 'No hay puzzles para ese filtro.';
      return;
    }
    puzzle = await res.json();
    document.getElementById('exit-puzzle').hidden = false;
    puzzleStatusEl.textContent =
      `Puzzle ${puzzle.rating} · ${(puzzle.themes || []).join(', ')}: juega la mejor jugada.`;
    await setBoardFen(puzzle.fen);
  } catch {
    puzzleStatusEl.textContent = 'Sin conexión con el servidor.';
  }
});

document.getElementById('exit-puzzle').addEventListener('click', async () => {
  puzzle = null;
  document.getElementById('exit-puzzle').hidden = true;
  puzzleStatusEl.textContent = 'Toca «Nuevo puzzle» y resuélvelo en el tablero.';
  fen = START_FEN;
  ground.set({ fen, orientation: 'white', movable: { color: 'white', dests: await destsFor(fen) } });
});

// --- Explorador --------------------------------------------------------

const explorerStatusEl = document.getElementById('explorer-status');
const explorerListEl = document.getElementById('explorer-list');

document.getElementById('explore-board').addEventListener('click', () => {
  document.getElementById('explorer-fen').value = fen;
});

document.getElementById('explore').addEventListener('click', async () => {
  const fenValue = document.getElementById('explorer-fen').value.trim() || START_FEN;
  const rating = document.getElementById('explorer-rating').value;
  const params = new URLSearchParams({ fen: fenValue });
  if (rating) params.set('rating', rating);
  explorerStatusEl.textContent = 'Explorando…';
  explorerListEl.innerHTML = '';
  try {
    const res = await fetch(`/api/explorer?${params}`);
    const data = await res.json();
    if (!res.ok) {
      explorerStatusEl.textContent = res.status === 502
        ? `El explorador necesita el token de Lichess en el servidor: ${data.detail || ''}`
        : `No se pudo explorar: ${data.detail || res.status}`;
      return;
    }
    if (data.message) {
      explorerStatusEl.textContent = `${data.message} (${data.total_games} partidas).`;
      return;
    }
    explorerStatusEl.textContent = `${data.total_games} partidas en total.`;
    for (const m of data.moves) {
      const li = document.createElement('li');
      li.textContent = `${m.san} · ${m.games} partidas · blancas ${m.white_pct}% / tablas ${m.draw_pct}% / negras ${m.black_pct}%`;
      li.addEventListener('click', () => {
        document.getElementById('explorer-fen').value = data.fen;
      });
      explorerListEl.appendChild(li);
    }
  } catch {
    explorerStatusEl.textContent = 'Sin conexión con el servidor.';
  }
});

document.getElementById('explorer-fen').value = START_FEN;
