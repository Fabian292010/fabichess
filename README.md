# FabiChess en Python

Training app for Fabián (Chess.com `Chesslayer15`, ~840 Elo; Lichess
`gamerpro344`). FastAPI + `python-chess` + Stockfish + SQLite, board by
chessground, installable as a PWA on iPad/Android.

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# Stockfish: apt install stockfish, or download the official 17.1 build:
#   curl -sL -o /tmp/sf.tar https://github.com/official-stockfish/Stockfish/releases/download/sf_17.1/stockfish-ubuntu-x86-64-avx2.tar
#   tar xf /tmp/sf.tar -C /tmp stockfish/stockfish-ubuntu-x86-64-avx2
#   mkdir -p bin && cp /tmp/stockfish/stockfish-ubuntu-x86-64-avx2 bin/stockfish
# The binary is not committed (78 MB); set STOCKFISH_PATH if it is elsewhere.
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000. The server is meant to be reached only via
Tailscale, never exposed to the internet.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `STOCKFISH_PATH` | `stockfish` | Path to the Stockfish binary |
| `DATABASE_URL` | `sqlite:///./fabichess.db` | SQLite database |
| `EVAL_CACHE_MAX` | `400` | Max cached FEN evaluations |
| `ENGINE_THREADS` / `ENGINE_HASH_MB` | `2` / `256` | Stockfish settings |
| `DEFAULT_DEPTH` / `DEFAULT_MULTIPV` | `13` / `3` | Analysis settings |
| `LICHESS_TOKEN` | — | Personal Lichess token: the explorer needs it for filtered queries and for almost any position other than the start position; without it only the start position answers |
| `YOUTUBE_API_KEY` | — | YouTube metadata only (links, never downloads) — not used in v1 |
| `ELEVENLABS_API_KEY` | — | Aurelio's voice (without a key, device voices) — not used in v1 |

Nunca pongas claves en el código ni en el chat: van en el entorno del
servidor (o en su `.env`, fuera del repo).

## Migrar desde la app web (exportar la base)

La base SQLite de la app web **nunca** se modifica: se exporta, se
copia y se importa la copia.

1. En la app web, exporta la base de datos (el archivo `app.db` del
   servidor) y cópiala a esta máquina como `app-old.db`.
2. `python -m app.migrations.import_web_db app-old.db`
   — copia el archivo a `imports/` y fusiona sin duplicar:
   `task_completions` → progreso del plan, `game_analyses` → análisis
   de las partidas que ya están importadas (por URL),
   `user_settings` → `imported_settings`. Lo demás se cuenta como
   omitido en el informe, no se inventa.
3. Re-importar es seguro: no duplica nada.

> Estado 2026-11-30: Fabián aún no ha exportado la base, así que la
> migración real con sus datos está pendiente de ese paso. El
> importador está probado con una base sintética con la forma de la
> antigua (`tests/test_migration.py`).

## El .exe de Windows

En Actions (`.github/workflows/build-exe.yml`, solo `windows-latest`:
PyInstaller compila para la máquina donde corre, así que en Linux no
sale un .exe) se construye `FabiChess.exe` con PyInstaller y se sube
como artefacto `fabichess-windows` junto a `stockfish.exe`.

Para usarlo en un PC con Windows: descarga los dos archivos, ponlos en
la misma carpeta y ejecuta `FabiChess.exe`. Arranca el servidor en
`http://127.0.0.1:8000` y abre el navegador. Es el servidor local, no
una app de iPad: en el iPad se sigue usando la PWA por Tailscale.

## API

- `GET /api/health` → `{"ok": true, "stockfish": true}`
- `GET /api/legal-moves?fen=…` → legal destinations per square
- `POST /api/move` `{fen, uci, elo}` → user move + Stockfish reply (Skill Level mapped from Elo 800–1900, labelled Stockfish-limited sparring)
- `POST /api/analyse` `{fen, depth, multipv}` → MultiPV lines (FEN cache first)

## Licences

- `python-chess` — GPL-3.0
- Stockfish — GPLv3
- chessground (vendored in `app/static/vendor/chessground/`, see its `LICENSE`) — GPL-3.0
- Cburnett pieces (`app/static/pieces/cburnett/`, Lichess) — BSD-3-Clause / CC BY-SA 3.0 / GFDL / GPLv2+ at the user's choice
- This project is personal; distributing it together with the GPL components above requires publishing the corresponding source and keeping the licence notices.

## Rules that do not change

- Never modify the existing web app's SQLite database; migration copies it, never writes over the original.
- No estimated Elo per game, anywhere.
- No YouTube downloads; embed/link only.
- Secrets only via environment, never in code.

## Desviaciones honestas de v1

- **Puzzles:** los paquetes curados de la app web no estaban
  accesibles como archivos, así que v1 trae una muestra curada de 32
  puzzles reales de Lichess (CC0, rating 1410–1580). La reconciliación
  con los paquetes originales es un paso futuro aparte, que depende
  de la exportación de Fabián (los archivos fuente siguen sin estar
  accesibles): la migración NO la hace; solo importa progreso,
  análisis y ajustes.
- **Explorador:** el agregado de 446 partidas de Chess.com tampoco
  estaba accesible; v1 usa la API en vivo de Lichess
  (`explorer.lichess.org`). Sin `LICHESS_TOKEN`, casi cualquier
  posición que no sea la inicial devuelve 401 (la app lo dice claro,
  no inventa "sin datos"). Reconciliar el agregado con la API en vivo
  es también un paso futuro aparte, no parte de la migración.
- **Libro:** el signo Libro está fuera de v1 a propósito (no hay libro
  de aperturas); las primeras jugadas se clasifican por pérdida de
  Win%.
- **Maia 3:** fuera de v1. El sparring es Stockfish limitado por nivel,
  rotulado como tal.
- **Piezas:** Cburnett (Lichess), no las Neo de Chess.com, que son
  propietarias.

## Qué no se pudo verificar en vivo (2026-11-30)

- Migración con la base real (pendiente de la exportación de Fabián).
- Explorador con token en una posición que no sea la inicial (sin
  token en esta VM; la ruta con token solo está probada con mocks).
- Importación en vivo por `POST /api/games/import` en esta VM: el
  proxy de la VM bloquea httpx saliente; verificada con curl/urllib
  y con tests con transporte simulado.
- PWA instalada en un iPad/Android real (instalación manual en iOS:
  Compartir → "Añadir a pantalla de inicio").
