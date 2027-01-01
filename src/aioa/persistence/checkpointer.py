from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver


@contextmanager
def open_checkpointer(database_path: str) -> Iterator[SqliteSaver]:
    # Ensure the parent directory exists before opening the database.
    checkpoint_path = Path(database_path).expanduser()
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)

    # Keep the SQLite connection open for the lifetime of the context.
    with SqliteSaver.from_conn_string(str(checkpoint_path)) as checkpointer:
        yield checkpointer
