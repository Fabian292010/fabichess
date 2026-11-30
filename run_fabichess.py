"""FabiChess launcher for the Windows .exe.

Starts the FastAPI server on localhost and opens the app in the
browser. Stockfish must sit next to the exe (stockfish.exe, as the
GitHub Actions workflow bundles it) or in bin/stockfish.exe, or on
PATH; STOCKFISH_PATH overrides the location.
"""

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn


def _stockfish_path(base: Path | None = None) -> str:
    if os.environ.get("STOCKFISH_PATH"):
        return os.environ["STOCKFISH_PATH"]
    if base is None:
        base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
    # The workflow copies the binary to dist/stockfish.exe, i.e. next
    # to the exe; bin/stockfish.exe is kept as a second location.
    for candidate in (base / "stockfish.exe", base / "bin" / "stockfish.exe"):
        if candidate.is_file():
            return str(candidate)
    return "stockfish"


def main() -> None:
    os.environ.setdefault("STOCKFISH_PATH", _stockfish_path())
    os.environ.setdefault("DATABASE_URL", "sqlite:///./fabichess.db")
    port = int(os.environ.get("PORT", "8000"))
    url = f"http://127.0.0.1:{port}"

    def _open() -> None:
        time.sleep(1.5)
        webbrowser.open(url)

    threading.Thread(target=_open, daemon=True).start()
    print(f"FabiChess en {url} — cierra esta ventana para parar el servidor.")
    uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
