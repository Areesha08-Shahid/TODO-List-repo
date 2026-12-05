"""Category (list) persistence.

Shares the same JSON document as tasks; saving categories preserves the
``tasks`` section and vice versa.
"""

from __future__ import annotations

from typing import Any

from config import settings
from models.category import Category
from repositories.json_store import JsonStore
from utils.exceptions import DataIntegrityError, ValidationError
from utils.helpers import now_iso


class CategoryRepository:
    """Load and save the category collection from a :class:`JsonStore`."""

    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self.warnings: list[str] = []

    def load(self) -> list[Category]:
        """Return every stored category, skipping and reporting broken records."""

        document = self._store.read()
        self.warnings = list(self._store.warnings)

        raw_categories = document.get("categories", [])
        if raw_categories is None:
            raw_categories = []
        if not isinstance(raw_categories, list):
            raise DataIntegrityError("The saved 'categories' section is not a list.")

        categories: list[Category] = []
        for index, record in enumerate(raw_categories, start=1):
            try:
                categories.append(Category.from_dict(record))
            except (ValidationError, TypeError, ValueError) as exc:
                self.warnings.append(f"Skipped unreadable list #{index}: {exc}")
        return categories

    def save(self, categories: list[Category]) -> None:
        """Persist the whole category collection, preserving task data."""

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
        document.setdefault("tasks", [])
        document["categories"] = [category.to_dict() for category in categories]
        self._store.write(document)
