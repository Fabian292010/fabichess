"""Shared HTTP client: survives proxy environments that break plain
httpx.Client() (this VM's NO_PROXY has bracketed IPv6 "[::1]")."""

import httpx
import pytest

from app.core.http import http_client


def test_http_client_constructs_with_bracketed_no_proxy(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "[::1],localhost")
    monkeypatch.setenv("no_proxy", "[::1],localhost")
    client = http_client(headers={"User-Agent": "FabiChess/1.0"})
    try:
        assert client is not None
    finally:
        client.close()


def test_plain_httpx_client_chokes_on_bracketed_no_proxy(monkeypatch):
    """Documents the bug the helper exists for: plain httpx.Client()
    raises InvalidURL parsing this VM's NO_PROXY."""
    monkeypatch.setenv("NO_PROXY", "[::1],localhost")
    monkeypatch.setenv("no_proxy", "[::1],localhost")
    with pytest.raises(Exception):
        httpx.Client()
