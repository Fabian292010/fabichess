"""Position explorer: live Lichess explorer API.

Deviation from the plan, recorded: the plan said to reuse the 446-game
Chess.com aggregate "imported as data", but that aggregate lives in the
hosted web app, not as files in this workspace — it is not reachable
here. So the explorer is built on the Lichess explorer endpoint
(explorer.lichess.org), with a small in-memory cache per (fen, ratings).
When there is no data, the result says "sin datos todavía" instead of
inventing numbers.

Token rule, verified live 2026-11-30: a bare `?fen=` query works with no
token, but any extra filter parameter (ratings, speeds, moves, ...) is
answered 401 by the explorer. Since mid-2026 Lichess requires a
Personal API Token for filtered explorer queries, so the service only
sends the ratings filter — with `Authorization: Bearer` — when
LICHESS_TOKEN is set in the environment (Task 4 provisions it; the
token is never in code). Without it, the query is fen-only and the
response says so in `ratings_applied: null` instead of failing.

Second finding, also verified live: without a token only heavily
cached positions answer at all — the start position returns 200, but
any other position (after 1.e4, a kings-only FEN, ...) is answered 401
even fen-only. So in practice the explorer needs LICHESS_TOKEN for
real use; a 401 is reported as such, naming the missing token, rather
than as "sin datos todavía".
"""

import os
from urllib.parse import quote

import chess
import httpx

from app.core.http import http_client

BASE = "https://explorer.lichess.org/lichess"
USER_AGENT = "FabiChess/1.0"
NO_DATA_MESSAGE = "sin datos todavía"

# The web app's Elo ranges, mapped to the Lichess explorer's rating
# buckets (it accepts a comma-separated list of ratings). Lichess
# buckets are coarse, so "2100-2400" is approximated by [2200] alone:
# the 2500 bucket is 2500+ players, outside the requested range.
RATING_BUCKETS = {
    "0-1000": [800, 1000],
    "1100-2000": [1200, 1400, 1600, 1800, 2000],
    "2100-2400": [2200],
}
ALL_RATINGS = [800, 1000, 1200, 1400, 1600, 1800, 2000, 2200, 2500]


class ExplorerError(RuntimeError):
    """The Lichess explorer did not answer as expected."""


def _ratings_for(rating: str | int | None) -> list[int]:
    if rating is None:
        return ALL_RATINGS
    if isinstance(rating, int):
        return [rating]
    text = str(rating).strip()
    if text in RATING_BUCKETS:
        return RATING_BUCKETS[text]
    try:
        return [int(text)]
    except ValueError:
        raise ValueError(f"unknown rating filter: {rating!r}") from None


def _client() -> httpx.Client:
    """Outbound client — see app.core.http for the proxy hardening."""
    return http_client(headers={"User-Agent": USER_AGENT}, timeout=15.0)


class ExplorerService:
    """One explorer lookup per (fen, ratings, token-present), cached.

    The cache is capped: a long-running server must not accumulate
    one entry per distinct position forever.
    """

    MAX_CACHE = 200

    def __init__(self, client: httpx.Client | None = None):
        self._client = client
        self._cache: dict[tuple[str, tuple[int, ...], bool], dict] = {}

    def explore(self, fen: str, rating: str | int | None = None) -> dict:
        try:
            chess.Board(fen)
        except ValueError as exc:
            raise ValueError(f"invalid FEN: {fen!r} ({exc})") from exc
        ratings = tuple(_ratings_for(rating))
        token = os.environ.get("LICHESS_TOKEN") or None
        key = (fen, ratings, token is not None)
        if key in self._cache:
            return self._cache[key]

        own_client = self._client is None
        client = self._client or _client()
        try:
            # Build the query by hand: httpx's params= encodes FEN spaces
            # as "+" and the explorer answers 401 to a "+"-encoded FEN
            # (verified live); %20 works.
            query = f"fen={quote(fen, safe='')}"
            headers: dict[str, str] = {}
            if token is not None:
                query += f"&ratings={quote(','.join(map(str, ratings)), safe='')}"
                headers["Authorization"] = f"Bearer {token}"
            resp = client.get(f"{BASE}?{query}", headers=headers)
        finally:
            if own_client:
                client.close()
        if resp.status_code == 401:
            raise ExplorerError(
                "Lichess explorer returned 401: filtered explorer queries "
                "require a Personal API Token — "
                + (
                    "the configured LICHESS_TOKEN was rejected"
                    if token is not None
                    else "no LICHESS_TOKEN is configured"
                )
            )
        if resp.status_code != 200:
            raise ExplorerError(
                f"Lichess explorer returned {resp.status_code} for {fen!r}"
            )
        result = self._parse(
            fen, resp.json(), ratings_applied=list(ratings) if token else None
        )
        if len(self._cache) >= self.MAX_CACHE:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = result
        return result

    @staticmethod
    def _parse(
        fen: str, payload: dict, ratings_applied: list[int] | None
    ) -> dict:
        total = (
            int(payload.get("white", 0))
            + int(payload.get("draws", 0))
            + int(payload.get("black", 0))
        )
        moves = []
        for move in payload.get("moves", []):
            games = (
                int(move.get("white", 0))
                + int(move.get("draws", 0))
                + int(move.get("black", 0))
            )
            if games == 0:
                continue
            moves.append(
                {
                    "uci": move.get("uci"),
                    "san": move.get("san"),
                    "games": games,
                    "white_pct": round(100 * move.get("white", 0) / games, 2),
                    "draw_pct": round(100 * move.get("draws", 0) / games, 2),
                    "black_pct": round(100 * move.get("black", 0) / games, 2),
                    "average_rating": move.get("averageRating"),
                }
            )
        moves.sort(key=lambda m: m["games"], reverse=True)
        return {
            "fen": fen,
            "moves": moves,
            "total_games": total,
            "ratings_applied": ratings_applied,
            "message": NO_DATA_MESSAGE if total == 0 else None,
        }


def explore_position(
    fen: str,
    rating: str | int | None = None,
    client: httpx.Client | None = None,
) -> dict:
    """Convenience wrapper: one lookup, no shared cache."""
    return ExplorerService(client=client).explore(fen, rating=rating)
