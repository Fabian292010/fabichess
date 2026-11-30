"""Tests for the position explorer (live Lichess explorer API).

The HTTP transport is mocked (same pattern as test_chesscom.py): the
service takes an httpx.Client, so no test hits the network. The 446-game
Chess.com aggregate lives in the hosted web app, not in this workspace,
so the explorer is built on the public Lichess explorer endpoint
(explorer.lichess.org, no token needed) with a small in-memory cache.
"""

import httpx
import pytest

from app.features.explorer.service import (
    ExplorerError,
    ExplorerService,
    explore_position,
)

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

LICHESS_START = {
    "white": 4105346709,
    "draws": 322794168,
    "black": 3832360738,
    "moves": [
        {
            "uci": "e2e4", "san": "e4", "averageRating": 1605,
            "white": 2388175642, "draws": 185232853, "black": 2259622456,
        },
        {
            "uci": "d2d4", "san": "d4", "averageRating": 1680,
            "white": 1044761331, "draws": 84080998, "black": 945340297,
        },
    ],
}


def _mock_client(payload: dict, status: int = 200, calls: list | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if calls is not None:
            calls.append(str(request.url))
        return httpx.Response(status, json=payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_explore_start_position_returns_real_moves_with_percentages():
    calls: list = []
    result = explore_position(
        START_FEN, client=_mock_client(LICHESS_START, calls=calls)
    )
    # Regression: the FEN must be %20-encoded, never "+" — the explorer
    # answers 401 to a "+"-encoded FEN (verified live).
    assert "%20w%20KQkq%20-%200%201" in calls[0]
    assert "w+KQkq" not in calls[0]
    assert result["fen"] == START_FEN
    assert result["total_games"] == (
        LICHESS_START["white"] + LICHESS_START["draws"] + LICHESS_START["black"]
    )
    e4 = next(m for m in result["moves"] if m["san"] == "e4")
    assert e4["uci"] == "e2e4"
    assert e4["games"] == 2388175642 + 185232853 + 2259622456
    # Percentages are of that move's games and sum to ~100.
    assert abs(e4["white_pct"] + e4["draw_pct"] + e4["black_pct"] - 100.0) < 0.1
    assert result["moves"][0]["san"] == "e4"  # most-played first
    assert result["message"] is None


def test_explore_no_data_says_sin_datos_todavia():
    result = explore_position(
        START_FEN, client=_mock_client({"white": 0, "draws": 0, "black": 0, "moves": []})
    )
    assert result["moves"] == []
    assert result["total_games"] == 0
    assert result["message"] == "sin datos todavía"


def test_explore_invalid_fen_raises():
    with pytest.raises(ValueError):
        explore_position("not a fen", client=_mock_client(LICHESS_START))


def test_explore_http_error_raises():
    with pytest.raises(ExplorerError):
        explore_position(START_FEN, client=_mock_client({}, status=500))


def test_explore_401_explains_token_is_required(monkeypatch):
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    with pytest.raises(ExplorerError, match="LICHESS_TOKEN"):
        explore_position(START_FEN, client=_mock_client({}, status=401))


def test_explore_rating_bucket_maps_to_lichess_ratings(monkeypatch):
    # The ratings filter is only sent with a token (without one the
    # explorer answers 401 to any filtered query — verified live).
    monkeypatch.setenv("LICHESS_TOKEN", "test-token")
    calls: list = []
    headers: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        headers.append(request.headers.get("Authorization"))
        return httpx.Response(200, json=LICHESS_START)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    explore_position(START_FEN, rating="1100-2000", client=client)
    assert len(calls) == 1
    assert "ratings=1200" in calls[0] and "2000" in calls[0]
    assert headers == ["Bearer test-token"]


def test_explore_without_token_sends_fen_only(monkeypatch):
    monkeypatch.delenv("LICHESS_TOKEN", raising=False)
    calls: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json=LICHESS_START)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = explore_position(START_FEN, rating="1100-2000", client=client)
    assert len(calls) == 1
    assert "ratings" not in calls[0]
    assert result["ratings_applied"] is None
    assert len(result["moves"]) == 2


def test_explore_caches_second_call_for_same_fen():
    calls: list = []
    service = ExplorerService(client=_mock_client(LICHESS_START, calls=calls))
    service.explore(START_FEN)
    service.explore(START_FEN)
    assert len(calls) == 1


def test_explore_unknown_rating_raises():
    """A typo in the rating filter is a 400, not a silent fallback
    to unfiltered data."""
    with pytest.raises(ValueError, match="unknown rating filter"):
        explore_position(START_FEN, rating="1100-200")


def test_explore_2100_2400_bucket_excludes_2500(monkeypatch):
    """Lichess buckets are coarse: 2500 is 2500+ players, outside
    2100-2400, so the bucket is [2200] alone (documented
    approximation)."""
    monkeypatch.setenv("LICHESS_TOKEN", "test-token")
    calls: list = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json=LICHESS_START)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    explore_position(START_FEN, rating="2100-2400", client=client)
    assert "ratings=2200" in calls[0]
    assert "2500" not in calls[0]


def test_real_client_constructs_in_this_proxy_environment():
    """Regression: this VM's NO_PROXY has bracketed IPv6 ("[::1]") that
    plain httpx.Client() chokes on (InvalidURL). The service's client
    must construct regardless — it takes the proxy explicitly."""
    from app.features.explorer.service import _client

    client = _client()
    try:
        assert client is not None
    finally:
        client.close()
