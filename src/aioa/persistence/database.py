# .runtime is aioa's defined directory which holds application-generated runtime data.

# this service ensures the parent directory for a file-based SQLite database exists.
# Creates missing directories before creating the sqlAlchamy db engine, session_factory.

import sqlite3
from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry

from aioa.config.settings import get_settings
from aioa.persistence.models import Base


# to check if database parent directory exists
def _ensure_sqlite_parent_directory(database_url: str) -> None:
    url = make_url(database_url)

    # verify if the databse we are trying to connect is sqlite
    if url.get_backend_name() != "sqlite":
        return

    # extract DB location
    database_path = url.database

    # check db to be not None and not in-memory storage
    if database_path is None or database_path == ":memory:":
        return

    # Get the directory containing the database file.
    # parent directory is .runtime in aioa
    db_path = Path(database_path).expanduser()
    parent_directory = db_path.parent

    # creates if any missing parent dir if not available and
    # exist_ok makes sures to not throw error if dir already present
    parent_directory.mkdir(parents=True, exist_ok=True)


def _enable_sqlite_foreign_keys(
    dbapi_connection: sqlite3.Connection,
    _connection_record: ConnectionPoolEntry,
) -> None:

    # remembers connection's existing transaction-control setting
    previous_autocommit = dbapi_connection.autocommit

    try:
        # temporarily enable autocommit
        # reason : sqlite requires foriegn key PRAGMA to be applied outside active transaction
        dbapi_connection.autocommit = True

        # Create cursor to execute SQLite command
        cursor = dbapi_connection.cursor()

        try:
            cursor.execute("PRAGMA foreign_keys = ON")
        finally:
            cursor.close()

    finally:
        # Restore original transaction-control setting
        dbapi_connection.autocommit = previous_autocommit


# create sqlAlchemy engine
@lru_cache(maxsize=1)  # cache sqlAlchamy engine object for reuse
def get_engine() -> Engine:

    # fetch db url from config
    settings = get_settings()
    db_url = settings.database_url

    # check parent dir availability for this db endpoint
    _ensure_sqlite_parent_directory(db_url)

    engine = create_engine(db_url)

    # creating callback to set forign key PRAGMA for every new connection
    if engine.dialect.name == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)

    return engine


# create session factory
@lru_cache(maxsize=1)  # cache session factory object for reuse
def get_session_factory() -> sessionmaker[Session]:

    engine = get_engine()
    session_factory = sessionmaker(bind=engine)

    return session_factory


def initialize_database() -> None:
    Base.metadata.create_all(bind=get_engine())
