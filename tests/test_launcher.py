"""Launcher Stockfish resolution: the binary must be found where the
GitHub Actions workflow puts it (next to the exe, dist/stockfish.exe),
as well as in bin/ next to the exe."""

import os
from pathlib import Path

import run_fabichess


def test_launcher_finds_stockfish_next_to_exe(tmp_path, monkeypatch):
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    (tmp_path / "stockfish.exe").touch()
    assert run_fabichess._stockfish_path(tmp_path) == str(tmp_path / "stockfish.exe")


def test_launcher_finds_stockfish_in_bin(tmp_path, monkeypatch):
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "stockfish.exe").touch()
    assert run_fabichess._stockfish_path(tmp_path) == str(tmp_path / "bin" / "stockfish.exe")


def test_launcher_next_to_exe_wins_over_bin(tmp_path, monkeypatch):
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    (tmp_path / "bin").mkdir()
    (tmp_path / "stockfish.exe").touch()
    (tmp_path / "bin" / "stockfish.exe").touch()
    assert run_fabichess._stockfish_path(tmp_path) == str(tmp_path / "stockfish.exe")


def test_launcher_falls_back_to_path_when_no_bundled_binary(tmp_path, monkeypatch):
    monkeypatch.delenv("STOCKFISH_PATH", raising=False)
    assert run_fabichess._stockfish_path(tmp_path) == "stockfish"


def test_launcher_env_override_wins(tmp_path, monkeypatch):
    (tmp_path / "stockfish.exe").touch()
    monkeypatch.setenv("STOCKFISH_PATH", "/custom/stockfish")
    assert run_fabichess._stockfish_path(tmp_path) == "/custom/stockfish"
