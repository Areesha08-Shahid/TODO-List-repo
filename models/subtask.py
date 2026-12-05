"""Subtask entity.

A subtask is a plain checklist item owned by a :class:`models.task.Task`.
It stores no reference back to its parent: composition means the task owns
the list and is the only object allowed to mutate it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from config import settings
from utils.exceptions import ValidationError
from utils.helpers import as_bool, new_id


@dataclass
class SubTask:
    """A single checklist item inside a task."""

    id: str
    title: str
    completed: bool = False

    def __post_init__(self) -> None:
        self.title = (self.title or "").strip()
        if not self.title:
            raise ValidationError("A subtask needs a title.")
        if len(self.title) > settings.MAX_SUBTASK_TITLE_LENGTH:
            raise ValidationError(
                f"Subtask titles must be {settings.MAX_SUBTASK_TITLE_LENGTH} characters or fewer."
            )
        if not self.id:
            self.id = new_id("sub")
        self.completed = as_bool(self.completed, default=False)

    # ------------------------------------------------------------------ #
    # Constructors
    # ------------------------------------------------------------------ #

    @classmethod
    def create(cls, title: str) -> "SubTask":
        """Build a new, incomplete subtask with a generated id."""

        return cls(id=new_id("sub"), title=title, completed=False)

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation."""

        return {"id": self.id, "title": self.title, "completed": self.completed}

    @classmethod
    def from_dict(cls, data: Any) -> "SubTask":
        """Rebuild a subtask from stored data.

        Raises:
            ValidationError: if the record is not an object or has no title.
        """

        if not isinstance(data, dict):
            raise ValidationError("A subtask record must be an object.")
        title = data.get("title")
        if not isinstance(title, str):
            raise ValidationError("A subtask record is missing its title.")
        return cls(
            id=str(data.get("id") or new_id("sub")),
            title=title,
            completed=as_bool(data.get("completed")),
        )
