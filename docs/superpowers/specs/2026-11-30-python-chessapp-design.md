# FabiChess en Python — diseño

- Fecha: 2026-11-30
- Para: Fabián (Chess.com Chesslayer15, ~840 Elo; Lichess gamerpro344)
- Estado: borrador para aprobación, no construir todavía

## Intención y por qué

Rehacer FabiChess en Python, lo máximo posible, con código como si lo escribiera un programador humano, para usarla en iPad y Android. La investigación que lo respalda está en `~/workspace/research_notes/python-chess-app-20261130/report.md` (FastAPI + python-chess + Stockfish + SQLite + chessground + PWA, con fuentes, videos y proyectos reales).

Por qué Python y por qué ahora: Stockfish no cargaba bien en la app web, la reconstrucción en Rust/Tauri está en pausa, y Python tiene la librería estándar de ajedrez (`python-chess`) y el patrón más repetido en proyectos reales. El objetivo no es un juguete: es la misma app de entrenamiento de 84 días, con análisis, puzzles, partidas y Aurelio, pero con la lógica en Python.

## Metas

- App web instalable (PWA) en iPad (Safari) y Android (Chrome), mismo uso que la web actual.
- Toda la lógica, análisis, clasificación, datos y API en Python; solo la presentación en JavaScript.
- Plan de 84 días (Gambito de Dama, ataque de minorías, peón d aislado, ataque al rey, finales), con progreso y racha.
- Análisis de partidas de Chess.com y Lichess jugada por jugada, con los signos de Chess.com (!!, !, Mejor, Excelente, Buena, Libro, ?!, ?, ??, ocasión perdida), precisión oficial rotulada como oficial y calculada rotulada "Precisión (Stockfish, en la app)".
- Puzzles estilo Lichess, por tema y rating cerca de 1354, con reversión a los 300 ms ante jugada ilegal.
- Explorador de posiciones por rangos de Elo y narración de Aurelio desde el análisis.
- Importar los datos actuales (progreso, análisis, ajustes) copiando la base SQLite, nunca escribiendo sobre el original.

## No metas / anti-metas

- No es app nativa en Python (Kivy/Flet) ni Python en el navegador (Pyodide): descartadas por Fabián al elegir la opción web.
- No reescribir el motor: Stockfish es el motor, por UCI; no se escribe un motor propio en Python.
- No descargar videos de YouTube; solo incrustar/enlazar, como siempre.
- No copiar piezas Neo de Chess.com (propietarias): Cburnett o SVG propios inspirados en ese estilo.
- No resucitar el Elo estimado por partida: eliminado a petición de Fabián, en ningún panel.
- No es un éxito si técnicamente funciona pero solo corre en un PC: tiene que instalarse y usarse en iPad/Android.
- Fase 1 no incluye: tablero 3D, Feed estilo TikTok, Video a Curso ni detección por visión. Esas van después, si Fabián las pide.

## Restricciones

- Stockfish no corre en iPad/Android: vive en el servidor. Sin conexión no hay análisis nuevo, solo caché. El servidor debe estar encendido; el error "motor no disponible" se diseña desde el día uno.
- Análisis en segundo plano con progreso y caché por FEN (tope 400, como la web). Profundidad 13, MultiPV 3, un proceso motor reutilizado.
- PWA en iOS es manual (Compartir → Añadir a pantalla de inicio), sin sincronización en segundo plano.
- Licencias GPL en cadena (python-chess, chessground, Stockfish): publicar el código y conservar avisos. Datos Lichess CC0.
- Nunca modificar, borrar ni reestructurar la base SQLite actual ni sus endpoints; la migración copia a un archivo nuevo.
- Respuestas cortas y sin trabajo pesado sin que Fabián lo pida: este diseño es la excepción porque él pidió la investigación y la reconstrucción.

## Enfoques considerados

1. **Web en Python (FastAPI + python-chess + Stockfish + SQLite + chessground + PWA) — elegido por Fabián.** Pros: patrón más repetido en GitHub, `python-chess` es el estándar, PWA instalable en iPad/Android, desplegable copiando una carpeta. Contras: necesita servidor siempre encendido para analizar.
2. **App móvil nativa en Python (Kivy/Flet).** Pros: app de verdad instalada. Contras: tablero y Stockfish mucho más trabajo, publicar en App Store/Play Store es un lío, casi nadie hace ajedrez así. Descartada.
3. **Python en el navegador (Pyodide).** Pros: sin servidor. Contras: lento para Stockfish, no guarda bien el progreso, análisis débil. Descartada.

## Decisiones ya tomadas (por Fabián)

- Opción 1, para iPad/Android.
- Estilo de juego y plan de 84 días igual que la app actual.
- Piezas estilo Chess.com (Neo) como aspecto, con SVG propios, no archivos de Chess.com.
- Respuestas al revisor, 2026-11-30 17:47 AST:
  1. **Alcance v1: lo esencial, centrado en Chess.com** — plan de 84 días, análisis de partidas de Chess.com, puzzles y explorador. Laboratorio, estadísticas avanzadas, Feed y Video a Curso quedan fuera de v1.
  2. **En paralelo:** la web actual sigue viva mientras se construye la Python; comparten datos por exportación, no en vivo.
  3. **Migración: Fabián exporta la base SQLite** (él lo hace, yo le guío); la Python importa una copia, nunca escribe sobre el original.
  4. **Acceso: solo por Tailscale** (servidor no público, sin login expuesto a internet).
  5. **Sparring: sí, Stockfish limitado por nivel, rotulado como tal; Maia 3 queda para después.**
  6. **Puzzles: reutilizar los paquetes curados actuales**, no reconstruirlos desde el CSV.
  7. **Explorador: reutilizar el agregado de 446 partidas de Chess.com** y la API de Lichess en vivo con su token, provisionado al servidor nuevo por entorno.

## Lo que queda para el constructor

- Dónde vive el servidor (VPS propio, casa, u otro) y cómo se enciende/mantiene.
- Detalle visual exacto (se reutiliza el estilo oscuro cinematográfico actual salvo que Fabián diga otra cosa).
- Orden de las fases 0-4 del informe de investigación, si Fabián quiere cambiarlo.
- Voz de Aurelio: ElevenLabs por HTTP desde el backend con caché, como en la web actual.

## Diseño (resumen)

- Repo nuevo: `~/workspace/fabichess-python/`, estructura por función (plan, games, analysis, puzzles, explorer, coach), no por tipo de archivo.
- `app/main.py` monta API + estáticos + PWA; `chess_logic/` (board, pgn, scoring, classification); `engine/stockfish.py` (un proceso UCI reutilizado, caché FEN); `external/` (Chess.com, Lichess, YouTube solo metadatos).
- Frontend sin build: HTML/CSS/JS servido por FastAPI, tablero chessground, manifest + service worker.
- API mínima: health, analyse, games/import, games, games/{id}/review, puzzles, puzzles/{id}/try, plan/today, plan/day/{n}/done, explorer.
- Tests: pytest para la lógica pura (scoring, clasificación) sin Stockfish; formato ruff/black, tipos mypy.
