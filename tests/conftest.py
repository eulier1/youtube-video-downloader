"""Keep tests off the network and off the developer's config file."""

from __future__ import annotations

import socket

import pytest


@pytest.fixture(autouse=True)
def _isolated_config(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    root = tmp_path_factory.mktemp("xdg")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(root))
    for key in ("YDL_OUTPUT", "YDL_ARCHIVE", "YDL_MAX_HEIGHT", "YDL_SLEEP", "YDL_NO_ARCHIVE"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("tests must not open network connections")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
