# FabiChess en Python Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build FabiChess v1 in Python as a web app installable as a PWA on iPad/Android, with the 84-day plan, Chess.com game analysis, Lichess-style puzzles and position explorer.

**Architecture:** FastAPI serves API and static frontend; python-chess is the rules authority, Stockfish runs as one reused UCI process on the server, SQLite holds data, chessground renders the board, PWA manifest + service worker make it installable.

**Tech Stack:** Python 3.12+, FastAPI + Uvicorn, python-chess, Stockfish 17.1 binary via UCI, SQLite + SQLAlchemy 2.0 + Alembic, httpx, pytest, chessground + chessops, Cburnett pieces.

**Spec:** `docs/superpowers/specs/2026-11-30-python-chessapp-design.md` (research: `~/workspace/research_notes/python-chess-app-20261130/report.md`)

## Global Constraints

- Never modify, delete or restructure the existing SQLite database or its endpoints; migration copies to a new file, never writes over the original.
- Never resurrect estimated Elo per game in any panel, list or comparison.
- Never download YouTube videos; embed/link only.
- Never copy Chess.com Neo pieces; use Cburnett or own SVGs inspired by that style.
- Depth 13, MultiPV 3 for analysis; Win% formula `50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)`; move accuracy `103.1668 * exp(-0.04354 * loss) - 3.1669`.
- Signs by Win% loss: Excellent <2%, Good 2-5%, Inaccuracy 5-10%, Mistake 10-20%, Blunder >=20%; Brilliant requires best move + real sacrifice.
- Server reachable only via Tailscale; no public exposure, no auth exposed to the internet.
- Secrets (Lichess token, YouTube key, ElevenLabs key) only via environment / server settings, never in code or chat.
- Stockfish lives on the server, not on iPad/Android; without connection there is no new analysis, only FEN cache (cap 400).
- Labels: official Chess.com precision labelled official; app-calculated labelled "Precisión (Stockfish, en la app)".

## Review Focus

- Mate score shown as 0% or "-M0" instead of Win% ~100 for the mating side — test pins mate conversion in Task 1.
- Illegal move accepted by the frontend and never rejected by the server — test pins server revalidation in Task 0.
- Analysis run twice re-runs Stockfish instead of hitting the FEN cache — test pins cache reuse in Task 1.
- Puzzle solution accepted when the user plays a legal but wrong move — test pins exact-line validation in Task 2.
- Server unreachable (Tailscale down / Stockfish down) shows a crash or spinner forever instead of a clear error — test pins the unavailable-engine error path in Task 4.

---

### Task 0: Core — FastAPI + python-chess + Stockfish + board + PWA

**Files:**
- Create: `pyproject.toml`, `app/main.py`, `app/core/config.py`, `app/core/database.py`, `app/chess_logic/board.py`, `app/engine/stockfish.py`, `app/engine/eval_cache.py`, `app/static/index.html`, `app/static/app.js`, `app/static/manifest.json`, `app/static/sw.js`
- Test: `tests/test_board.py`, `tests/test_stockfish.py`

**Interfaces:**
- Consumes: nothing
- Produces: `BoardService.legal_moves(fen: str) -> list[str]`; `BoardService.apply_move(fen: str, uci: str) -> str` (new FEN, raises on illegal); `StockfishEngine.analyse(fen: str, depth: int = 13, multipv: int = 3) -> list[EngineLine]`; `GET /api/health -> {"ok": true, "stockfish": true}`

- [ ] **Step 1: Write the failing test** `test_legal_move_accepted_and_illegal_rejected` in `tests/test_board.py`: `apply_move` on start FEN with `e2e4` returns a FEN containing the pawn on e4; with `e2e5` raises.
- [ ] **Step 2: Run test to verify it fails** Run: `pytest tests/test_board.py -v` Expected: FAIL, module not found.
- [ ] **Step 3: Implement `BoardService` in `app/chess_logic/board.py`** wrapping `chess.Board`, using `board.legal_moves` as authority.
- [ ] **Step 4: Write the failing test** `test_analyse_returns_best_move` in `tests/test_stockfish.py` (skipped if no Stockfish binary): analyse start FEN at depth 13 returns a line whose first move is legal.
- [ ] **Step 5: Implement `StockfishEngine` in `app/engine/stockfish.py`** — one `SimpleEngine.popen_uci` process reused, `Threads: 2, Hash: 256, MultiPV: 3`, `engine.quit()` in `try/finally`; FEN cache lookup in `app/engine/eval_cache.py` before calling the engine.
- [ ] **Step 6: Implement `app/main.py`** with `GET /api/health`, static serving, manifest + service worker caching the app shell.
- [ ] **Step 7: Implement the board page** in `app/static/` — chessground board, Cburnett pieces, play a local game vs Stockfish by skill level (labelled as Stockfish-limited sparring).
- [ ] **Step 8: Run tests and the server** Run: `pytest -v`; `fastapi dev app/main.py`; open the page, play e4, confirm the engine replies. Expected: tests PASS, engine move appears.
- [ ] **Step 9: Commit** `git add -A; git commit -m "feat: core FastAPI + python-chess + Stockfish + board + PWA"`

### Task 1: Game analysis — import, analyse, classify

**Files:**
- Create: `app/chess_logic/scoring.py`, `app/chess_logic/classification.py`, `app/chess_logic/pgn.py`, `app/features/analysis/service.py`, `app/features/games/chesscom.py`, `app/features/games/routes.py`
- Test: `tests/test_scoring.py`, `tests/test_classification.py`, `tests/test_api.py`

**Interfaces:**
- Consumes: `BoardService`, `StockfishEngine.analyse`, `eval_cache`
- Produces: `win_percent(cp: float) -> float`; `classify_move(win_loss: float, is_best: bool, sacrificed: bool) -> str`; `POST /api/games/import {source, username} -> list[Game]`; `GET /api/games/{id}/review -> GameReview` (moves with signs, per-player precision, key moments)

- [ ] **Step 1: Write failing tests** in `tests/test_scoring.py`: `win_percent(0) == 50.0`; mate in 1 for White converts to Win% > 99, never 0; `move_accuracy` of a 0-loss move is 100.
- [ ] **Step 2: Run tests to verify they fail** Run: `pytest tests/test_scoring.py -v` Expected: FAIL.
- [ ] **Step 3: Implement `win_percent` and `move_accuracy` in `app/chess_logic/scoring.py`** with the formulas in Global Constraints; clamp cp to [-1000, 1000]; convert mate before applying the formula.
- [ ] **Step 4: Write failing tests** in `tests/test_classification.py`: loss 1% -> Excelente; 3% -> Buena; 7% -> Imprecisión; 15% -> Error; 25% -> Error grave; best move + sacrifice -> Brillante.
- [ ] **Step 5: Implement `classify_move` in `app/chess_logic/classification.py`** with those thresholds.
- [ ] **Step 6: Implement Chess.com import in `app/features/games/chesscom.py`** via `api.chess.com/pub` archives with a identifying `User-Agent`; store PGN, opponent, result, date, opening; official precision shown only when present, labelled official.
- [ ] **Step 7: Implement background analysis in `app/features/analysis/service.py`** — one position at a time, depth 13, MultiPV 3, FEN cache first, progress reported; test: analysing the same game twice reuses the cache and finishes near-instantly the second time.
- [ ] **Step 8: Implement review endpoints and screen** — `GET /api/games`, `GET /api/games/{id}/review`; moves with signs, precision per player, filters to jump to mistakes and brilliants; never show estimated Elo.
- [ ] **Step 9: Run tests and verify on a real game** Run: `pytest -v`; import Chesslayer15's recent games, analyse one, confirm signs and precision appear. Expected: tests PASS.
- [ ] **Step 10: Commit** `git commit -m "feat: Chess.com import and game analysis with signs"`
- Libro: scoped OUT of v1 (controller ruling 2026-11-30): no opening book; opening moves classified by Win% loss.

### Task 2: 84-day plan + puzzles

**Files:**
- Create: `app/features/plan/service.py`, `app/features/plan/routes.py`, `app/features/puzzles/service.py`, `app/features/puzzles/routes.py`, `app/features/plan/data/plan_days.json`
- Test: `tests/test_plan.py`, `tests/test_puzzles.py`

**Interfaces:**
- Consumes: `BoardService`
- Produces: `GET /api/plan/today -> PlanDay`; `POST /api/plan/day/{n}/done`; `GET /api/puzzles?theme=&rating= -> Puzzle` (FEN, rating, theme, no solution); `POST /api/puzzles/{id}/try {uci} -> {legal, correct, next_move?}`

- [ ] **Step 1: Write failing tests** in `tests/test_plan.py`: day 1 returns the Queen's Gambit intro lesson; marking a day done twice does not double the streak.
- [ ] **Step 2: Implement plan data + service** — plan content as data in `plan_days.json` (84 days, Queen's Gambit month 1, king attack month 2, endgames month 3), progress table, streak from completion dates.
- [ ] **Step 3: Write failing tests** in `tests/test_puzzles.py`: a legal but wrong move returns `correct: false`; an illegal move returns `legal: false`.
- [ ] **Step 4: Implement puzzles** — reuse the curated Lichess puzzle packages from the current web app (imported as data, not rebuilt from CSV); validate each try with `python-chess` against the solution line; illegal move reverts (frontend reverts at ~300 ms like Lichess).
- [ ] **Step 5: Run tests and verify in the app** Run: `pytest -v`; open plan day and one puzzle, complete both. Expected: tests PASS.
- [ ] **Step 6: Commit** `git commit -m "feat: 84-day plan and Lichess puzzles"`

### Task 3: Coach Aurelio + explorer

**Files:**
- Create: `app/features/coach/narrate.py`, `app/features/explorer/service.py`, `app/features/explorer/routes.py`
- Test: `tests/test_coach.py`, `tests/test_explorer.py`

**Interfaces:**
- Consumes: `GameReview` from Task 1, Lichess explorer API
- Produces: `narrate(review: GameReview) -> str` (Spanish, simple, with opening idea); `GET /api/explorer?fen=&rating= -> list[ExplorerMove]` (move, games, win/draw/loss %)

- [ ] **Step 1: Write failing test** in `tests/test_coach.py`: narrating a review with one blunder mentions that move in Spanish and names the opening idea.
- [ ] **Step 2: Implement `narrate` in `app/features/coach/narrate.py`** — templates + slots from the analysis (key moves, mistakes, brilliants, opening); no model, no invented numbers.
- [ ] **Step 3: Implement explorer** — reuse the 446-game Chess.com aggregate (imported as data) plus live Lichess explorer API with the token from environment; when there is no data, return "sin datos todavía".
- [ ] **Step 4: Run tests and verify** Run: `pytest -v`; open the explorer on the start position, confirm real numbers. Expected: tests PASS.
- [ ] **Step 5: Commit** `git commit -m "feat: Aurelio narration and position explorer"`

### Task 4: Migration, Tailscale, mobile polish, verification

**Files:**
- Create: `app/migrations/import_web_db.py`, `README.md`
- Test: `tests/test_migration.py`

**Interfaces:**
- Consumes: exported SQLite copy supplied by Fabián
- Produces: imported progress/analyses/settings in the new database; README with start, Tailscale and licence notes

- [ ] **Step 1: Write failing test** in `tests/test_migration.py`: importing a fixture copy of the old DB creates the new rows and leaves the fixture file byte-identical.
- [ ] **Step 2: Implement `import_web_db.py`** — copy the exported DB to `imports/`, merge without duplicating, never write over the original; Chesslayer15 stays the saved Chess.com user, gamerpro344 the Lichess user.
- [ ] **Step 3: Wire secrets via environment** — Lichess token, YouTube key, ElevenLabs key from env/server settings; YouTube only metadata/links, never downloads.
- [ ] **Step 4: Mobile polish** — PWA install check on iPad Safari (Share → Add to Home Screen) and Android Chrome; board usable by touch; engine-unavailable error path shows a clear message instead of a spinner (test: health with Stockfish down returns `stockfish: false` and the UI shows the message).
- [ ] **Step 5: End-to-end verification** — import a real Chesslayer15 game, analyse it, check signs/precision against Chess.com, complete a plan day and a puzzle, install the PWA on iPad. Record what could not be verified live.
- [ ] **Step 6: Commit** `git commit -m "feat: migration, Tailscale deployment and mobile polish"`
