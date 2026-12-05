"""Task entity.

The task owns its invariants (title, due date/time combination, notes length)
and its subtask list.  It never reads or writes storage and never counts other
tasks: the 10-active-task rule belongs to ``TaskManager``.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

from config import settings
from models.subtask import SubTask
from utils.exceptions import ValidationError
from utils.helpers import (
    as_bool,
    combine_datetime,
    date_to_str,
    new_id,
    now_iso,
    parse_date,
    parse_time,
    time_to_str,
)


@dataclass
class Task:
    """A single todo item."""

    id: str
    title: str
    category_id: str
    created_at: str
    updated_at: str
    due_date: str | None = None
    due_time: str | None = None
    completed: bool = False
    completed_at: str | None = None
    is_my_day: bool = False
    reminder_enabled: bool = True
    notes: str = ""
    subtasks: list[SubTask] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.title = (self.title or "").strip()
        if not self.title:
            raise ValidationError("A task needs a title.")
        if len(self.title) > settings.MAX_TITLE_LENGTH:
            raise ValidationError(
                f"Task titles must be {settings.MAX_TITLE_LENGTH} characters or fewer."
            )

        self.category_id = (self.category_id or "").strip()
        if not self.category_id:
            raise ValidationError("Choose a list for this task.")

        self.notes = (self.notes or "").strip()
        if len(self.notes) > settings.MAX_NOTES_LENGTH:
            raise ValidationError(
                f"Notes must be {settings.MAX_NOTES_LENGTH} characters or fewer."
            )

        if not self.id:
            self.id = new_id("tsk")
        if not self.created_at:
            self.created_at = now_iso()
        if not self.updated_at:
            self.updated_at = self.created_at

        self.due_date = date_to_str(self.due_date)
        self.due_time = time_to_str(self.due_time)
        if self.due_time and not self.due_date:
            raise ValidationError("A due time needs a due date.")

        self.completed = as_bool(self.completed)
        if self.completed and not self.completed_at:
            self.completed_at = now_iso()
        if not self.completed:
            self.completed_at = None

        if not isinstance(self.subtasks, list):
            raise ValidationError("Subtasks must be a list.")
        for subtask in self.subtasks:
            if not isinstance(subtask, SubTask):
                raise ValidationError("Every subtask must be a SubTask instance.")
        ids = [subtask.id for subtask in self.subtasks]
        if len(ids) != len(set(ids)):
            raise ValidationError("This task contains duplicate subtask ids.")

    # ------------------------------------------------------------------ #
    # Derived state (read-only)
    # ------------------------------------------------------------------ #

    @property
    def is_active(self) -> bool:
        """Completed tasks never count towards the active-task limit."""

        return not self.completed

    @property
    def due_datetime(self) -> datetime | None:
        """The exact moment the task is due (end of day when no time is set)."""

        return combine_datetime(self.due_date, self.due_time)

    def is_overdue(self, reference: datetime | None = None) -> bool:
        """Return ``True`` when an active task is past its due moment."""

        if not self.is_active or not self.due_date:
            return False
        reference = reference or datetime.now()
        if self.due_time:
            due = self.due_datetime
            return bool(due and due < reference)
        parsed = parse_date(self.due_date)
        return bool(parsed and parsed < reference.date())

    def is_due_today(self, reference: datetime | None = None) -> bool:
        """Return ``True`` when the task's due date is today."""

        if not self.due_date:
            return False
        reference = reference or datetime.now()
        return parse_date(self.due_date) == reference.date()

    @property
    def subtask_progress(self) -> tuple[int, int]:
        """Return ``(completed, total)`` for the subtask checklist."""

        total = len(self.subtasks)
        done = sum(1 for subtask in self.subtasks if subtask.completed)
        return done, total

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    def copy_with(self, **changes: Any) -> "Task":
        """Return a validated copy with ``changes`` applied.

        ``dataclasses.replace`` re-runs ``__post_init__``, so every edit goes
        through the same validation as creation.
        """

        return replace(self, **changes)

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON representation stored on disk."""

        return {
            "id": self.id,
            "title": self.title,
            "category_id": self.category_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "due_date": self.due_date,
            "due_time": self.due_time,
            "completed": self.completed,
            "completed_at": self.completed_at,
            "is_my_day": self.is_my_day,
            "reminder_enabled": self.reminder_enabled,
            "notes": self.notes,
            "subtasks": [subtask.to_dict() for subtask in self.subtasks],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Task":
        """Rebuild a task from stored data.

        Handles records written by older versions where ``category`` was a
        display name and ``completed_at`` did not exist.

        Raises:
            ValidationError: when the record is unusable.
        """

        if not isinstance(data, dict):
            raise ValidationError("A task record must be an object.")

        title = data.get("title")
        if not isinstance(title, str):
            raise ValidationError("A task record is missing its title.")

        raw_subtasks = data.get("subtasks") or []
        if not isinstance(raw_subtasks, list):
            raise ValidationError("A task record has invalid subtasks.")

        created_at = str(data.get("created_at") or now_iso())
        subtasks = [SubTask.from_dict(item) for item in raw_subtasks]

        return cls(
            id=str(data.get("id") or new_id("tsk")),
            title=title,
            category_id=str(
                data.get("category_id")
                or data.get("category")
                or settings.FALLBACK_CATEGORY_ID
            ),
            created_at=created_at,
            updated_at=str(data.get("updated_at") or created_at),
            due_date=data.get("due_date"),
            due_time=data.get("due_time"),
            completed=as_bool(data.get("completed")),
            completed_at=data.get("completed_at"),
            is_my_day=as_bool(data.get("is_my_day")),
            reminder_enabled=as_bool(data.get("reminder_enabled"), default=True),
            notes=str(data.get("notes") or ""),
            subtasks=subtasks,
        )
