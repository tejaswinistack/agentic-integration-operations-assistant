# .runtime is aioa's defined directory which holds application-generated runtime data.

# this service ensures the parent directory for a file-based SQLite database exists.
# Creates missing directories before creating the sqlAlchamy db engine, session_factory.

from functools import lru_cache
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from aioa.config.settings import get_settings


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


# create sqlAlchemy engine
@lru_cache(maxsize=1)  # cache sqlAlchamy engine object for reuse
def get_engine() -> Engine:

    # fetch db url from config
    settings = get_settings()
    db_url = settings.database_url

    # check parent dir availability for this db endpoint
    _ensure_sqlite_parent_directory(db_url)

    engine = create_engine(db_url)

    return engine


# create session factory
@lru_cache(maxsize=1)  # cache session factory object for reuse
def get_session_factory() -> sessionmaker[Session]:

    engine = get_engine()
    session_factory = sessionmaker(bind=engine)

    return session_factory
