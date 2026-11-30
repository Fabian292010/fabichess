"""Win% and move accuracy — the public Lichess formulas.

Win%: 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1), cp from White's
point of view. Accuracy of one move:
103.1668 * exp(-0.04354 * loss) - 3.1669, where loss is the Win% the
mover gave away (never negative: improving the position costs nothing).

Mate is not a centipawn score. A mate for White is Win% 100, a mate
for Black is Win% 0 — never 0% for the mating side and never "-M0".
"""

import math

import chess.engine

_CP_CLAMP = 1000.0


def win_percent(cp: float) -> float:
    """Win% for White from a centipawn evaluation (clamped to +/-1000)."""
    cp = max(-_CP_CLAMP, min(_CP_CLAMP, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def win_percent_for_score(score: chess.engine.PovScore) -> float:
    """Win% for White from a python-chess score (cp or mate)."""
    white = score.white()
    if white.is_mate():
        return 100.0 if white.mate() > 0 else 0.0
    return win_percent(float(white.score()))


def move_accuracy(win_before: float, win_after: float) -> float:
    """Accuracy of one move, from the mover's Win% before and after it."""
    loss = max(0.0, win_before - win_after)
    accuracy = 103.1668 * math.exp(-0.04354 * loss) - 3.1669
    return max(0.0, min(100.0, accuracy))


def game_accuracy(accuracies: list[float]) -> float:
    """Mean per-move accuracy; empty games have no accuracy."""
    if not accuracies:
        return 0.0
    return sum(accuracies) / len(accuracies)
