"""Tests for the Chess.com client, with a mocked HTTP transport.

The client must follow Chess.com's redirect (301 to the lowercase
username) and send an identifying User-Agent.
"""

import httpx
import pytest

from app.features.games.chesscom import (
    ChessComError,
    fetch_archives,
    fetch_month_games,
    fetch_recent_games,
)

ARCHIVES = {
    "archives": [
        "https://api.chess.com/pub/player/chesslayer15/games/2026/10",
        "https://api.chess.com/pub/player/chesslayer15/games/2026/11",
    ]
}

FOOLS_MATE_PGN = (
    '[Event "Live Chess"]\n[Site "Chess.com"]\n[Date "2026.11.29"]\n'
    '[White "Chesslayer15"]\n[Black "rival123"]\n[Result "0-1"]\n'
    '[ECO "A00"]\n[Opening "Van Geet Opening"]\n\n'
    "1. f3 e5 2. g4 Qh4# 0-1"
)

MONTH_GAMES = {
    "games": [
        {
            "url": "https://www.chess.com/game/live/123",
            "pgn": FOOLS_MATE_PGN,
            "time_control": "600",
            "end_time": 1796000000,
            "rated": True,
            "accuracies": {"white": 61.77, "black": 90.1},
            "white": {"username": "Chesslayer15", "rating": 805, "result": "checkmated"},
            "black": {"username": "rival123", "rating": 782, "result": "win"},
            "eco": "https://www.chess.com/openings/Van-Geet-Opening",
        }
    ]
}


def _mock_client():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/games/archives"):
            return httpx.Response(200, json=ARCHIVES)
        if request.url.path.endswith("/games/2026/11"):
            return httpx.Response(200, json=MONTH_GAMES)
        if request.url.path.endswith("/games/2026/10"):
            return httpx.Response(200, json={"games": []})
        return httpx.Response(404, json={})

    return httpx.Client(
        transport=httpx.MockTransport(handler), follow_redirects=True
    )


def test_game_to_record_result_from_header_not_last_token():
    from app.features.games.chesscom import game_to_record

    pgn_with_trailing_comment = FOOLS_MATE_PGN + ' {Great game!}'
    record = game_to_record({**MONTH_GAMES["games"][0], "pgn": pgn_with_trailing_comment}, "Chesslayer15")
    assert record["result"] == "0-1"


def test_fetch_archives():
    with _mock_client() as client:
        archives = fetch_archives(client, "Chesslayer15")
    assert archives == ARCHIVES["archives"]


def test_fetch_recent_games_returns_newest_month():
    games = fetch_recent_games("Chesslayer15", months=1, client=_mock_client())
    assert len(games) == 1
    assert games[0]["white"]["username"] == "Chesslayer15"


def test_fetch_archives_raises_on_http_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ChessComError):
        fetch_archives(client, "nobody")


def test_fetch_month_games():
    with _mock_client() as client:
        games = fetch_month_games(
            client, "https://api.chess.com/pub/player/chesslayer15/games/2026/11"
        )
    assert len(games) == 1
    assert games[0]["pgn"].startswith('[Event "Live Chess"]')


def test_fetch_archives_maps_transport_errors_to_chesscom_error():
    """Regression, found live in Task 4: a read timeout from the
    egress proxy raised httpx.ReadTimeout out of the client, and the
    import endpoint answered 500 instead of 502."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("The read operation timed out")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    with pytest.raises(ChessComError, match="did not answer"):
        fetch_archives(client, "Chesslayer15")
