from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from aioa.api import main


def test_application_startup_initializes_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mock_initialize_database = Mock()

    monkeypatch.setattr(
        main,
        "initialize_database",
        mock_initialize_database,
    )

    with TestClient(main.app):
        mock_initialize_database.assert_called_once()
