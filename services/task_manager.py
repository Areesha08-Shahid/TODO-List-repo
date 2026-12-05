"""Task business logic.

``TaskManager`` is the single authority for every task operation and, most
importantly, for the **10 active task** rule.  The UI may hide or disable
controls, but this class is what actually refuses an 11th active task.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, time, timedelta
from typing import Any, Iterable

from config import settings
from models.subtask import SubTask
from models.task import Task
from repositories.task_repository import TaskRepository
from utils.exceptions import (
    ActiveTaskLimitError,
    DataIntegrityError,
    SubtaskNotFoundError,
    TaskNotFoundError,
    ValidationError,
)
from utils.helpers import (
    date_to_str,
    new_id,
    now_iso,
    parse_date,
    time_to_str,
)

UPDATABLE_FIELDS: frozenset[str] = frozenset(
    {
        "title",
        "category_id",
        "due_date",
        "due_time",
        "notes",
        "is_my_day",
        "reminder_enabled",
    }
)


def sort_key(task: Task) -> tuple[str, str, str, str]:
    """Order tasks by due date, then due time, then creation time."""

    return (
        "0" if task.due_date else "1",
        task.due_date or "9999-12-31",
        task.due_time or "23:59",
        task.created_at,
    )


class TaskManager:
    """Own the in-memory task collection and persist every mutation."""

    def __init__(
        self,
        repository: TaskRepository,
        max_active: int = settings.MAX_ACTIVE_TASKS,
    ) -> None:
        self._repository = repository
        self._max_active = max(1, int(max_active))
        self._tasks: list[Task] = []
        self._active_baseline = 0
        self.warnings: list[str] = []
        self.load()

    # ------------------------------------------------------------------ #
    # Loading and persistence
    # ------------------------------------------------------------------ #

    def load(self) -> None:
        """Reload from the repository and repair obviously broken data."""

        self._tasks = self._repository.load()
        self.warnings = list(getattr(self._repository, "warnings", []))

        unique: dict[str, Task] = {}
        dropped = 0
        for task in self._tasks:
            if task.id in unique:
                dropped += 1
                continue
            unique[task.id] = task
        self._tasks = list(unique.values())
        self._active_baseline = sum(1 for task in self._tasks if task.is_active)
        if dropped:
            self.warnings.append(f"Removed {dropped} duplicate task id(s) from memory.")
            try:
                self._repository.save(list(self._tasks))
            except Exception as exc:  # pragma: no cover - defensive
                self.warnings.append(f"Duplicate tasks could not be cleaned on disk: {exc}")

    def _commit(self) -> None:
        """Validate invariants and persist, rolling back in memory on failure."""

        self._assert_invariants()
        try:
            self._repository.save(list(self._tasks))
        except Exception:
            try:
                self.load()
            except Exception as reload_error:  # pragma: no cover - defensive
                self.warnings.append(
                    f"Could not reload after a failed save: {reload_error}"
                )
            raise
        self._active_baseline = sum(1 for task in self._tasks if task.is_active)

    def _assert_invariants(self) -> None:
        """Guard structural rules that must hold for every saved snapshot."""

        seen: set[str] = set()
        for task in self._tasks:
            if task.id in seen:
                raise DataIntegrityError("Two tasks share the same id.")
            seen.add(task.id)
            if not task.category_id:
                raise DataIntegrityError("A task is missing its list.")
            if not task.title.strip():
                raise DataIntegrityError("A task is missing its title.")

        active = sum(1 for task in self._tasks if task.is_active)
        # A hand-edited file may already contain too many active tasks.  Allow
        # recovery actions (complete, delete, edit) to save, but never allow a
        # save that makes the overflow worse.
        if active > self._max_active and active > self._active_baseline:
            raise ActiveTaskLimitError(
                f"This change would create {active} active tasks. "
                f"The limit is {self._max_active}."
            )

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #

    @property
    def max_active(self) -> int:
        """The configured active-task ceiling."""

        return self._max_active

    def all_tasks(self) -> list[Task]:
        """Return every task (active and completed)."""

        return list(self._tasks)

    def get_task(self, task_id: str) -> Task | None:
        """Return one task by id, or ``None``."""

        for task in self._tasks:
            if task.id == task_id:
                return task
        return None

    def active_tasks(self) -> list[Task]:
        """Return unfinished tasks sorted by due date."""

        return self.sort_tasks(task for task in self._tasks if task.is_active)

    def completed_tasks(self) -> list[Task]:
        """Return completed tasks, newest completion first."""

        completed = [task for task in self._tasks if task.completed]
        return sorted(
            completed,
            key=lambda task: task.completed_at or task.updated_at,
            reverse=True,
        )

    def active_count(self) -> int:
        """Count active tasks from scratch on every call.

        Never cache this value: it keeps the limit correct after reruns,
        restarts and out-of-band file changes.
        """

        return sum(1 for task in self._tasks if task.is_active)

    def remaining_slots(self) -> int:
        """How many more active tasks may be created."""

        return max(0, self._max_active - self.active_count())

    def is_at_limit(self) -> bool:
        """Return ``True`` when no further active task may be added."""

        return self.active_count() >= self._max_active

    def tasks_by_category(
        self, category_id: str, include_completed: bool = False
    ) -> list[Task]:
        """Return tasks belonging to one list."""

        tasks = [
            task
            for task in self._tasks
            if task.category_id == category_id
            and (include_completed or task.is_active)
        ]
        return self.sort_tasks(tasks)

    def my_day_tasks(self, reference: datetime | None = None) -> list[Task]:
        """Return flagged tasks plus anything overdue or due today."""

        reference = reference or datetime.now()
        tasks = [
            task
            for task in self._tasks
            if task.is_active
            and (
                task.is_my_day
                or task.is_overdue(reference)
                or task.is_due_today(reference)
            )
        ]
        return self.sort_tasks(tasks)

    def next_7_days(self, reference: datetime | None = None) -> list[Task]:
        """Return active tasks due between today and seven days from now."""

        reference = reference or datetime.now()
        start = reference.date()
        end = start + timedelta(days=7)
        tasks: list[Task] = []
        for task in self._tasks:
            if not task.is_active or not task.due_date:
                continue
            parsed = parse_date(task.due_date)
            if parsed and start <= parsed <= end:
                tasks.append(task)
        return self.sort_tasks(tasks)

    def search(self, query: str) -> list[Task]:
        """Search titles, notes and subtask titles (case-insensitive)."""

        needle = (query or "").strip().lower()
        if not needle:
            return []

        def matches(task: Task) -> bool:
            if needle in task.title.lower() or needle in task.notes.lower():
                return True
            return any(needle in subtask.title.lower() for subtask in task.subtasks)

        return self.sort_tasks(task for task in self._tasks if matches(task))

    def filter_tasks(
        self,
        status: str = "active",
        category_id: str | None = None,
        due_bucket: str | None = None,
        reference: datetime | None = None,
    ) -> list[Task]:
        """Apply the dashboard filters to the full collection."""

        reference = reference or datetime.now()
        tasks = list(self._tasks)

        if status == "active":
            tasks = [task for task in tasks if task.is_active]
        elif status == "completed":
            tasks = [task for task in tasks if task.completed]

        if category_id:
            tasks = [task for task in tasks if task.category_id == category_id]

        if due_bucket and due_bucket != "any":
            tasks = [
                task
                for task in tasks
                if self._matches_due_bucket(task, due_bucket, reference)
            ]
        return self.sort_tasks(tasks)

    @staticmethod
    def _matches_due_bucket(task: Task, bucket: str, reference: datetime) -> bool:
        """Return whether a task belongs to a due-date filter bucket."""

        due = task.due_datetime
        if bucket == "no_date":
            return due is None
        if due is None:
            return False
        if bucket == "overdue":
            return due < reference
        if bucket == "today":
            return due.date() == reference.date()
        if bucket == "week":
            return reference.date() <= due.date() <= reference.date() + timedelta(days=7)
        return True

    @staticmethod
    def sort_tasks(tasks: Iterable[Task]) -> list[Task]:
        """Return tasks in dashboard order."""

        return sorted(tasks, key=sort_key)

    # ------------------------------------------------------------------ #
    # Commands
    # ------------------------------------------------------------------ #

    def create_task(
        self,
        title: str,
        category_id: str,
        *,
        due_date: date | str | None = None,
        due_time: time | str | None = None,
        notes: str = "",
        is_my_day: bool = False,
        reminder_enabled: bool = True,
    ) -> Task:
        """Create a task, refusing to exceed the active-task limit.

        Raises:
            ActiveTaskLimitError: when 10 active tasks already exist.
            ValidationError: when the task data is invalid.
        """

        self._assert_active_limit("create a new task")

        now = now_iso()
        task = Task(
            id=new_id("tsk"),
            title=title,
            category_id=category_id,
            created_at=now,
            updated_at=now,
            due_date=date_to_str(due_date),
            due_time=time_to_str(due_time),
            notes=notes,
            is_my_day=is_my_day,
            reminder_enabled=reminder_enabled,
        )
        self._tasks.append(task)
        try:
            self._commit()
        except Exception:
            # ``_commit`` already reloaded; make sure the failed object is gone.
            self._tasks = [existing for existing in self._tasks if existing.id != task.id]
            raise
        return task

    def update_task(self, task_id: str, **changes: Any) -> Task:
        """Edit an existing task in place.

        Editing can never consume another active slot: the collection length
        and the task id stay the same.

        Raises:
            TaskNotFoundError: if the id does not exist.
            ValidationError: for unknown fields or invalid values.
        """

        task = self._require_task(task_id)
        unknown = set(changes) - UPDATABLE_FIELDS
        if unknown:
            raise ValidationError(
                "These fields cannot be edited: " + ", ".join(sorted(unknown))
            )

        normalised = dict(changes)
        if "due_date" in normalised:
            normalised["due_date"] = date_to_str(normalised["due_date"])
        if "due_time" in normalised:
            normalised["due_time"] = time_to_str(normalised["due_time"])

        updated = task.copy_with(**normalised, updated_at=now_iso())
        self._replace_task(task_id, updated)
        self._commit()
        return updated

    def delete_task(self, task_id: str) -> None:
        """Delete a task, immediately freeing an active slot."""

        self._require_task(task_id)
        self._tasks = [existing for existing in self._tasks if existing.id != task_id]
        self._commit()

    def toggle_complete(self, task_id: str) -> Task:
        """Flip a task's completion state, re-checking the limit on reopen."""

        task = self._require_task(task_id)
        return self.set_completed(task_id, not task.completed)

    def set_completed(self, task_id: str, completed: bool) -> Task:
        """Mark a task complete or active.

        Reopening a task adds it back to the active count, so the same limit
        guard runs here.
        """

        task = self._require_task(task_id)
        completed = bool(completed)
        if completed == task.completed:
            return task

        if not completed:
            self._assert_active_limit("reopen this task")

        updated = task.copy_with(
            completed=completed,
            completed_at=now_iso() if completed else None,
            updated_at=now_iso(),
        )
        self._replace_task(task_id, updated)
        self._commit()
        return updated

    def set_my_day(self, task_id: str, value: bool) -> Task:
        """Add or remove a task from My Day."""

        return self.update_task(task_id, is_my_day=bool(value))

    def set_my_day_many(self, task_ids: Iterable[str], value: bool = True) -> int:
        """Flag several tasks in a single save; returns how many changed."""

        wanted = set(task_ids)
        changed = 0
        now = now_iso()
        replacements: dict[str, Task] = {}
        for task in self._tasks:
            if task.id in wanted and task.is_my_day != value:
                replacements[task.id] = task.copy_with(
                    is_my_day=bool(value), updated_at=now
                )
                changed += 1
        if not changed:
            return 0

        self._tasks = [replacements.get(task.id, task) for task in self._tasks]
        self._commit()
        return changed

    # ------------------------------------------------------------------ #
    # Subtasks
    # ------------------------------------------------------------------ #

    def add_subtask(self, task_id: str, title: str) -> SubTask:
        """Append a checklist item to a task."""

        task = self._require_task(task_id)
        subtask = SubTask.create(title)
        updated = task.copy_with(
            subtasks=[*task.subtasks, subtask], updated_at=now_iso()
        )
        self._replace_task(task_id, updated)
        self._commit()
        return subtask

    def toggle_subtask(self, task_id: str, subtask_id: str) -> SubTask:
        """Flip a subtask's completed flag."""

        task = self._require_task(task_id)
        subtask = self._require_subtask(task, subtask_id)
        updated = task.copy_with(
            subtasks=[
                replace(item, completed=not item.completed)
                if item.id == subtask_id
                else item
                for item in task.subtasks
            ],
            updated_at=now_iso(),
        )
        self._replace_task(task_id, updated)
        self._commit()
        for item in updated.subtasks:
            if item.id == subtask_id:
                return item
        raise SubtaskNotFoundError()  # pragma: no cover - defensive

    def rename_subtask(self, task_id: str, subtask_id: str, title: str) -> SubTask:
        """Rename a checklist item while preserving its state."""

        task = self._require_task(task_id)
        self._require_subtask(task, subtask_id)
        updated_items: list[SubTask] = []
        for item in task.subtasks:
            if item.id == subtask_id:
                renamed = SubTask(id=item.id, title=title, completed=item.completed)
                updated_items.append(renamed)
            else:
                updated_items.append(item)

        updated = task.copy_with(subtasks=updated_items, updated_at=now_iso())
        self._replace_task(task_id, updated)
        self._commit()
        for item in updated.subtasks:
            if item.id == subtask_id:
                return item
        raise SubtaskNotFoundError()  # pragma: no cover - defensive

    def delete_subtask(self, task_id: str, subtask_id: str) -> None:
        """Remove a checklist item."""

        task = self._require_task(task_id)
        self._require_subtask(task, subtask_id)
        updated = task.copy_with(
            subtasks=[item for item in task.subtasks if item.id != subtask_id],
            updated_at=now_iso(),
        )
        self._replace_task(task_id, updated)
        self._commit()

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #

    def _assert_active_limit(self, action: str) -> None:
        """Raise the friendly limit error when no slot is free."""

        count = self.active_count()
        if count >= self._max_active:
            raise ActiveTaskLimitError(
                f"You already have {count} active tasks, which is the maximum of "
                f"{self._max_active}. Complete or delete one before you {action}."
            )

    def _require_task(self, task_id: str) -> Task:
        """Return a task or raise a user-facing error."""

        task = self.get_task(task_id)
        if task is None:
            raise TaskNotFoundError()
        return task

    @staticmethod
    def _require_subtask(task: Task, subtask_id: str) -> SubTask:
        """Return a subtask or raise a user-facing error."""

        for subtask in task.subtasks:
            if subtask.id == subtask_id:
                return subtask
        raise SubtaskNotFoundError()

    def _replace_task(self, task_id: str, updated: Task) -> None:
        """Replace a task by id, preserving collection order."""

        for index, existing in enumerate(self._tasks):
            if existing.id == task_id:
                self._tasks[index] = updated
                return
        raise TaskNotFoundError()
