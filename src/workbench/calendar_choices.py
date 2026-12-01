"""Which projects and learning paths go on the calendar, kept on this computer.

Stored in ~/.workbench/calendar.json rather than the data repo, so the data format is unchanged.
Entries that exist the first time the file is written start off; ones that appear later start with
the "Save to calendar" default of that moment. A choice, once made, never follows the default.
`remove` lists entries just switched off, whose upcoming agent-made events are still to be removed.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterable
from pathlib import Path


class CalendarChoices:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()

    def _load(self) -> tuple[dict[str, bool], set[str]] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {k: v is True for k, v in data["entries"].items()}, set(data["remove"])
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            # Unreadable: start over with everything off, which changes no calendar event
            return None

    def _save(self, entries: dict[str, bool], remove: set[str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        data = {"entries": entries, "remove": sorted(remove)}
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        tmp.replace(self.path)

    def reconcile(self, ids: Iterable[str], default: bool) -> dict[str, bool]:
        """Give every id a choice and return them all."""
        with self._lock:
            loaded = self._load()
            entries, remove = loaded if loaded else ({}, set())
            new = [i for i in ids if i not in entries]
            for entry_id in new:
                entries[entry_id] = default if loaded else False
            if new or not loaded:
                self._save(entries, remove)
            return dict(entries)

    def set(self, entry_id: str, on: bool) -> None:
        with self._lock:
            entries, remove = self._load() or ({}, set())
            if on:
                remove.discard(entry_id)
            elif entries.get(entry_id):
                remove.add(entry_id)
            entries[entry_id] = on
            self._save(entries, remove)

    def pending(self) -> tuple[set[str], set[str]]:
        """(entries switched on, entries whose upcoming events are to be removed)."""
        with self._lock:
            entries, remove = self._load() or ({}, set())
            return {i for i, on in entries.items() if on}, remove

    def removed(self, ids: Iterable[str]) -> None:
        with self._lock:
            loaded = self._load()
            if loaded:
                self._save(loaded[0], loaded[1] - set(ids))


def entry_ids(snapshot: dict) -> list[str]:
    return [e["id"] for e in [*snapshot.get("projects", []), *snapshot.get("learning", [])]]
