"""Imported games. One row per game, deduplicated by source + URL.

Official Chess.com accuracy (when the API returns it) is stored as a
number; the label "official" is added when it is shown, never stored
as a different number. App-calculated precision lives in the analysis
JSON, labelled "Precisión (Stockfish, en la app)". No estimated Elo
anywhere, ever.
"""

from sqlalchemy import Column, Float, Integer, String, Text, UniqueConstraint

from app.core.database import Base


class Game(Base):
    __tablename__ = "games"
    __table_args__ = (UniqueConstraint("source", "url", name="uq_game_source_url"),)

    id = Column(Integer, primary_key=True)
    source = Column(String, nullable=False, default="chesscom")
    username = Column(String, nullable=False)  # whose games these are
    white_username = Column(String, nullable=False)
    black_username = Column(String, nullable=False)
    user_color = Column(String, nullable=False)  # "white" | "black"
    opponent = Column(String, nullable=False)
    result = Column(String, nullable=False)  # "1-0" | "0-1" | "1/2-1/2" | "*"
    end_time = Column(Integer, nullable=False, default=0)
    opening_eco = Column(String, nullable=True)
    opening_name = Column(String, nullable=True)
    url = Column(String, nullable=False)
    pgn = Column(Text, nullable=False)
    accuracy_white = Column(Float, nullable=True)
    accuracy_black = Column(Float, nullable=True)
    accuracy_source = Column(String, nullable=True)  # "official" | None
    analysis_status = Column(String, nullable=False, default="pending")
    analysis_progress = Column(Integer, nullable=False, default=0)
    analysis_json = Column(Text, nullable=True)
    analysed_at = Column(Integer, nullable=True)
