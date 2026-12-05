"""Task persistence.

The repository owns the mapping between JSON records and ``Task`` objects.
It saves the full task collection in one atomic document write; individual
tasks are never written in isolation.
"""

from __future__ import annotations

from typing import Any

from config import settings
from models.task import Task
from repositories.json_store import JsonStore
from utils.exceptions import DataIntegrityError, ValidationError
from utils.helpers import now_iso


class TaskRepository:
    """Load and save the task collection from a :class:`JsonStore`."""

    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self.warnings: list[str] = []

    def modified_at(self) -> float | None:
        """Expose the data file timestamp for cross-session refresh checks."""

        return self._store.modified_at()

    def load(self) -> list[Task]:
        """Return every stored task, skipping and reporting broken records."""

        document = self._store.read()
        self.warnings = list(self._store.warnings)

        raw_tasks = document.get("tasks", [])
        if raw_tasks is None:
            raw_tasks = []
        if not isinstance(raw_tasks, list):
            raise DataIntegrityError("The saved 'tasks' section is not a list.")

        tasks: list[Task] = []
        for index, record in enumerate(raw_tasks, start=1):
            try:
                tasks.append(Task.from_dict(record))
            except (ValidationError, TypeError, ValueError) as exc:
                self.warnings.append(f"Skipped unreadable task #{index}: {exc}")
        return tasks

    def save(self, tasks: list[Task]) -> None:
        """Persist the whole task collection, preserving other document keys."""

        document: dict[str, Any] = self._store.read()
        if not isinstance(document, dict):
            document = {}
        self.warnings.extend(self._store.warnings)

        document["schema_version"] = settings.SCHEMA_VERSION
        meta = document.get("meta")
        if not isinstance(meta, dict):
            meta = {}
        meta["updated_at"] = now_iso()
        document["meta"] = meta
        document.setdefault("categories", [])
        document["tasks"] = [task.to_dict() for task in tasks]
        self._store.write(document)
