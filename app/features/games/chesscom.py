"""Chess.com Published Data API client (public, no key needed).

Chess.com answers the archives list with a 301 to the lowercase
username, so the client follows redirects. An identifying User-Agent
is required — without one Chess.com returns 403.
"""

import httpx

from app.chess_logic.pgn import parse_pgn
from app.core.http import http_client

BASE = "https://api.chess.com/pub"
USER_AGENT = "FabiChess/1.0"


class ChessComError(RuntimeError):
    """Chess.com did not answer as expected (HTTP error or bad payload)."""


def _client() -> httpx.Client:
    return http_client(
        headers={"User-Agent": USER_AGENT},
        timeout=30.0,
        follow_redirects=True,
    )


def fetch_archives(client: httpx.Client, username: str) -> list[str]:
    try:
        resp = client.get(f"{BASE}/player/{username.lower()}/games/archives")
    except httpx.HTTPError as exc:
        raise ChessComError(
            f"Chess.com archives for {username!r} did not answer: {exc}"
        ) from exc
    if resp.status_code != 200:
        raise ChessComError(
            f"Chess.com archives for {username!r} returned {resp.status_code}"
        )
    return resp.json().get("archives", [])


def fetch_month_games(client: httpx.Client, archive_url: str) -> list[dict]:
    try:
        resp = client.get(archive_url)
    except httpx.HTTPError as exc:
        raise ChessComError(
            f"Chess.com archive {archive_url!r} did not answer: {exc}"
        ) from exc
    if resp.status_code != 200:
        raise ChessComError(
            f"Chess.com archive {archive_url!r} returned {resp.status_code}"
        )
    return resp.json().get("games", [])


def fetch_recent_games(
    username: str, months: int = 2, client: httpx.Client | None = None
) -> list[dict]:
    """Games from the last `months` monthly archives, newest first."""
    own_client = client is None
    client = client or _client()
    try:
        archives = fetch_archives(client, username)
        games: list[dict] = []
        for archive_url in archives[-months:]:
            games.extend(fetch_month_games(client, archive_url))
    finally:
        if own_client:
            client.close()
    games.sort(key=lambda g: g.get("end_time", 0), reverse=True)
    return games


def game_to_record(game_json: dict, username: str) -> dict:
    """Map one Chess.com game JSON to the fields of the Game model."""
    white = game_json.get("white", {})
    black = game_json.get("black", {})
    user_is_white = white.get("username", "").lower() == username.lower()
    accuracies = game_json.get("accuracies") or {}
    eco_url = game_json.get("eco", "")
    opening_name = None
    opening_eco = None
    if eco_url:
        slug = eco_url.rstrip("/").rsplit("/", 1)[-1]
        opening_name = slug.replace("-", " ")
        # The ECO code is the trailing code in the slug (e.g. D20 in
        # "Queens-Gambit-Accepted-D20"); a slug with no code leaves
        # opening_eco empty instead of inventing one.
        code = slug.rsplit("-", 1)[-1]
        if len(code) == 3 and code[0].isalpha() and code[1:].isdigit():
            opening_eco = code.upper()
    pgn = game_json.get("pgn", "")
    # Result comes from the Result header, not the PGN's last token:
    # a trailing comment/NAG after the result would break token parsing.
    try:
        result = parse_pgn(pgn).headers.get("Result", "*") if pgn else "*"
    except ValueError:
        result = "*"
    return {
        "source": "chesscom",
        "username": username,
        "white_username": white.get("username", "?"),
        "black_username": black.get("username", "?"),
        "user_color": "white" if user_is_white else "black",
        "opponent": black.get("username", "?")
        if user_is_white
        else white.get("username", "?"),
        "result": result,
        "end_time": game_json.get("end_time", 0),
        "opening_eco": opening_eco,
        "opening_name": opening_name,
        "url": game_json.get("url", ""),
        "pgn": game_json.get("pgn", ""),
        "accuracy_white": accuracies.get("white"),
        "accuracy_black": accuracies.get("black"),
        "accuracy_source": "official" if accuracies else None,
    }
