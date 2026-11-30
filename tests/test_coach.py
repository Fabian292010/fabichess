"""Tests for Aurelio's narration: templates + slots from a GameReview.

No model, no invented numbers: everything in the narration comes from
the review dict (signs, losses, precision, opening, result).
"""

from app.features.coach.narrate import narrate


def _review() -> dict:
    """A Queen's Gambit game Fabián won, with one blunder and one brilliant."""
    return {
        "game_id": 1,
        "white": "Chesslayer15",
        "black": "rival123",
        "user_color": "white",
        "result": "1-0",
        "opening": "Gambito de Dama Aceptado",
        "moves": [
            {
                "ply": 0, "san": "d4", "uci": "d2d4",
                "sign": "Mejor", "loss": 0.0, "accuracy": 100.0,
                "best_move": "d2d4",
            },
            {
                "ply": 1, "san": "d5", "uci": "d7d5",
                "sign": "Mejor", "loss": 0.0, "accuracy": 100.0,
                "best_move": "d7d5",
            },
            {
                "ply": 2, "san": "c4", "uci": "c2c4",
                "sign": "Mejor", "loss": 0.0, "accuracy": 100.0,
                "best_move": "c2c4",
            },
            {
                "ply": 10, "san": "Qh5", "uci": "d1h5",
                "sign": "Error grave", "loss": 25.0, "accuracy": 40.0,
                "best_move": "g1f3",
            },
            {
                "ply": 11, "san": "Nf3", "uci": "g8f6",
                "sign": "Mejor", "loss": 0.0, "accuracy": 100.0,
                "best_move": "g8f6",
            },
            {
                "ply": 20, "san": "Bxf7+", "uci": "c4f7",
                "sign": "Brillante", "loss": 0.0, "accuracy": 100.0,
                "best_move": "c4f7",
            },
        ],
        "key_moments": [
            {"ply": 10, "san": "Qh5", "sign": "Error grave", "loss": 25.0},
            {"ply": 20, "san": "Bxf7+", "sign": "Brillante", "loss": 0.0},
        ],
        "precision": {"white": 85.5, "black": 70.0},
        "precision_label": "Precisión (Stockfish, en la app)",
        "official_accuracy": None,
    }


def test_narrate_blunder_mentions_move_in_spanish_and_opening_idea():
    text = narrate(_review())
    assert "Qh5" in text
    assert "Error grave" in text
    assert "Gambito de Dama" in text
    # The opening idea, in plain Spanish, not just the opening name.
    assert "centro" in text.lower()
    assert "Aurelio" in text


def test_narrate_mentions_brilliant_and_user_precision():
    text = narrate(_review())
    assert "Bxf7+" in text
    assert "Brillante" in text
    assert "85.5" in text


def test_narrate_no_moves_says_so_without_inventing():
    review = _review()
    review["moves"] = []
    review["key_moments"] = []
    text = narrate(review)
    assert "Gambito de Dama" in text
    assert "Qh5" not in text
    assert "Brillante" not in text


def test_narrate_as_black_uses_black_precision():
    review = _review()
    review["user_color"] = "black"
    review["result"] = "0-1"
    text = narrate(review)
    assert "70.0" in text
