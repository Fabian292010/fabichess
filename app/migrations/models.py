"""Settings carried over from the old web app's database.

The old app's user_settings are kept verbatim so nothing is lost in
the migration; the new app reads its own settings from the
environment, and these rows are a record of what the old app had.
"""

from sqlalchemy import Column, String

from app.core.database import Base


class ImportedSetting(Base):
    __tablename__ = "imported_settings"

    key = Column(String, primary_key=True)
    value = Column(String, nullable=False)
