"""Move classification: Chess.com signs from Win% loss.

Thresholds (plan's Global Constraints): Excellent <2%, Good 2-5%,
Inaccuracy 5-10%, Mistake 10-20%, Blunder >=20% Win% lost. Brilliant
needs the best move AND a real sacrifice. Genial is the best move when
it is the only move that holds the position (unique best). A missed win
is when a mating/winning move was available and the move played was
not it.

"Libro" is explicitly scoped OUT of v1 (controller ruling, 2026-11-30):
there is no opening book in v1, so opening moves are classified by
Win% loss like any other move instead of as book moves. It is not
produced here, by decision, not by omission.
"""

# Sign, symbol — kept together so the UI can show either.
SIGNS = {
    "Brillante": "!!",
    "Genial": "!",
    "Mejor": "",
    "Excelente": "",
    "Buena": "",
    "Imprecisión": "?!",
    "Error": "?",
    "Error grave": "??",
    "Ocasión perdida": "",
}


def classify_move(
    win_loss: float,
    is_best: bool,
    sacrificed: bool,
    missed_win: bool = False,
    unique_best: bool = False,
) -> str:
    if is_best and sacrificed:
        return "Brillante"
    if missed_win and not is_best:
        return "Ocasión perdida"
    if is_best:
        return "Genial" if unique_best else "Mejor"
    if win_loss < 2:
        return "Excelente"
    if win_loss < 5:
        return "Buena"
    if win_loss < 10:
        return "Imprecisión"
    if win_loss < 20:
        return "Error"
    return "Error grave"
