"""Shared test fixtures."""

from __future__ import annotations

import pytest

from kvstore.store import Store


class FakeClock:
    """Deterministic clock advancing by whole seconds."""

    def __init__(self, start: float = 1_000_000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def store(clock):
    return Store(clock=clock)
