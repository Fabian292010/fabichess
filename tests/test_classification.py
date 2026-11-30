"""Classification tests: Chess.com signs from Win% loss.

Thresholds from the plan's Global Constraints: Excellent <2%, Good
2-5%, Inaccuracy 5-10%, Mistake 10-20%, Blunder >=20%. Brilliant
needs the best move AND a real sacrifice.
"""

from app.chess_logic.classification import classify_move


def test_loss_1_percent_is_excelente():
    assert classify_move(1.0, is_best=False, sacrificed=False) == "Excelente"


def test_loss_3_percent_is_buena():
    assert classify_move(3.0, is_best=False, sacrificed=False) == "Buena"


def test_loss_7_percent_is_imprecision():
    assert classify_move(7.0, is_best=False, sacrificed=False) == "Imprecisión"


def test_loss_15_percent_is_error():
    assert classify_move(15.0, is_best=False, sacrificed=False) == "Error"


def test_loss_25_percent_is_error_grave():
    assert classify_move(25.0, is_best=False, sacrificed=False) == "Error grave"


def test_best_move_with_sacrifice_is_brillante():
    assert classify_move(0.0, is_best=True, sacrificed=True) == "Brillante"


def test_best_move_without_sacrifice_is_mejor():
    assert classify_move(0.0, is_best=True, sacrificed=False) == "Mejor"


def test_best_move_unique_is_genial():
    assert (
        classify_move(0.0, is_best=True, sacrificed=False, unique_best=True)
        == "Genial"
    )


def test_missed_win_is_ocasion_perdida():
    assert (
        classify_move(15.0, is_best=False, sacrificed=False, missed_win=True)
        == "Ocasión perdida"
    )
