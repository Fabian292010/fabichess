"""Aurelio, the coach: narration from a GameReview, in plain Spanish.

Templates + slots only — no model, no invented numbers. Everything in
the text comes from the review dict produced by Task 1 (signs, losses,
precision, opening, result). The opening idea is a fixed sentence per
opening family, not a claim about this game.
"""

OPENING_IDEAS = {
    "gambito de dama": (
        "ofreces el peón c para desviar el peón d negro "
        "y quedarte el centro con e4"
    ),
    "eslava": "un centro sólido con c6 y d5, y el alfil de casillas claras libre",
    "caro-kann": "una estructura sólida con c6 y d5, y contrajuego en el centro",
    "siciliana": "lucha por el centro con c5 y contrajuego en el flanco de dama",
    "francesa": "el centro con e6 y d5, y paciencia para liberar el alfil",
    "india de rey": "el centro con Nf6 y g6, y ataque en el flanco de rey",
}

DEFAULT_IDEA = "jugar el centro, desarrollar las piezas y poner el rey a salvo"

BAD_SIGNS = ("Error grave", "Error", "Ocasión perdida")


def _opening_idea(opening: str | None) -> str:
    if not opening:
        return DEFAULT_IDEA
    lowered = opening.lower()
    for name, idea in OPENING_IDEAS.items():
        if name in lowered:
            return idea
    return DEFAULT_IDEA


def _move_number(ply: int) -> int:
    return ply // 2 + 1


def _result_sentence(review: dict) -> str:
    result = review.get("result")
    user_color = review.get("user_color")
    if result == "1/2-1/2":
        return "La partida terminó en tablas."
    if result == "1-0":
        return (
            "Ganaste la partida."
            if user_color == "white"
            else "Tu rival ganó la partida."
        )
    if result == "0-1":
        return (
            "Tu rival ganó la partida."
            if user_color == "white"
            else "Ganaste la partida."
        )
    return ""


def _precision_sentence(review: dict) -> str:
    user_color = review.get("user_color", "white")
    official = review.get("official_accuracy") or {}
    official_value = official.get(user_color)
    if official_value is not None:
        return f"Tu precisión oficial de Chess.com fue {official_value}%."
    precision = review.get("precision") or {}
    value = precision.get(user_color)
    if value is None:
        return ""
    label = review.get("precision_label") or "Precisión (Stockfish, en la app)"
    return f"Tu precisión fue {value}% ({label})."


def narrate(review: dict) -> str:
    """Narrate one analysed game, as Aurelio, in simple Spanish."""
    opening = review.get("opening") or "tu apertura"
    idea = _opening_idea(review.get("opening"))
    moves = review.get("moves") or []

    parts = [
        f"Soy Aurelio, tu coach. Jugaste el {opening}: la idea es {idea}.",
        _result_sentence(review),
        _precision_sentence(review),
    ]

    if not moves:
        parts.append(
            "Esta partida aún no tiene jugadas analizadas, "
            "así que no puedo contarte los momentos clave."
        )
        return " ".join(p for p in parts if p)

    brilliants = [m for m in moves if m.get("sign") == "Brillante"]
    for move in brilliants[:2]:
        parts.append(
            f"Tuviste una jugada Brillante: {move['san']} "
            f"en la jugada {_move_number(move['ply'])}: "
            "sacrificaste material y la posición se mantuvo. "
            "Eso es atacar calculando, como entrenamos."
        )

    mistakes = sorted(
        (m for m in moves if m.get("sign") in BAD_SIGNS),
        key=lambda m: m.get("loss", 0),
        reverse=True,
    )
    for move in mistakes[:2]:
        best = move.get("best_move")
        best_text = f" La mejor era {best}." if best else ""
        parts.append(
            f"El momento difícil fue {move['san']} "
            f"en la jugada {_move_number(move['ply'])}: "
            f"un {move['sign']} que te costó unos "
            f"{move.get('loss', 0):g} puntos de ventaja.{best_text}"
        )

    if mistakes:
        parts.append(
            "Para la próxima, antes de cada jugada haz el chequeo en dos "
            "pasos: ¿tengo algo colgando? ¿qué amenaza mi rival? "
            "Es lo que estamos entrenando en el plan."
        )
    else:
        parts.append(
            "Sin errores graves en esta partida: sigue así, "
            "centro sólido y ataque al rey cuando toque."
        )

    return " ".join(p for p in parts if p)
