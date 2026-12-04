"""Notification sink stub. Mobile messaging will plug in here later."""

from __future__ import annotations

from typing import Any, Protocol


class Notifier(Protocol):
    def send(self, title: str, body: str, meta: dict[str, Any] | None = None) -> None: ...


class NullNotifier:
    def send(self, title: str, body: str, meta: dict[str, Any] | None = None) -> None:
        return None
