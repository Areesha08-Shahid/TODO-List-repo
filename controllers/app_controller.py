"""Application controller.

The controller is the only object the UI talks to.  It wires the services
together, converts domain exceptions into friendly result objects and builds
the view models the dashboard renders.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable

from config import settings
from models.category import Category
from models.task import Task
from repositories.category_repository import CategoryRepository
from repositories.json_store import JsonStore
from repositories.task_repository import TaskRepository
from services.category_manager import CategoryManager
from services.reminder_manager import ReminderAlert, ReminderManager
from services.task_manager import TaskManager
from utils.exceptions import ActiveTaskLimitError, StorageError, TodoAppError
from utils.helpers import parse_date

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
# Result and view-model containers
# --------------------------------------------------------------------------- #


@dataclass
class ActionResult:
    """Outcome of a user action, safe to show directly in the UI."""

    ok: bool
    message: str = ""
    level: str = "info"  # success | warning | error | info
    payload: Any = None


@dataclass
class TaskGroup:
    """A titled group of tasks (Today, Tomorrow, a list, a day…)."""

    title: str
    tasks: list[Task] = field(default_factory=list)


@dataclass
class ViewData:
    """Everything the dashboard needs to render the current page."""

    title: str
    subtitle: str
    groups: list[TaskGroup] = field(default_factory=list)
    completed: list[Task] = field(default_factory=list)
    show_filters: bool = False
    empty_hint: str = ""


class AppController:
    """Coordinate repositories, services and view models."""

    def __init__(self, data_file: Path | None = None) -> None:
        primary = Path(data_file) if data_file is not None else Path(settings.DATA_FILE)
        backup = (
            primary.with_name(primary.name + ".bak")
            if data_file is not None
            else Path(settings.BACKUP_FILE)
        )
        self._store = JsonStore(primary, backup)

        self.task_repository = TaskRepository(self._store)
        self.category_repository = CategoryRepository(self._store)

        self.task_manager = TaskManager(self.task_repository)
        self.category_manager = CategoryManager(self.category_repository, self.task_manager)
        self.reminder_manager = ReminderManager()

        self._mtime = self._store.modified_at()
        self._recent_requests: deque[str] = deque(maxlen=64)
        self._recent_request_set: set[str] = set()

    # ------------------------------------------------------------------ #
    # Startup / synchronisation
    # ------------------------------------------------------------------ #

    def refresh(self) -> None:
        """Reload from disk when another session (or tab) changed the file."""

        current = self._store.modified_at()
        if current is None or current == self._mtime:
            return
        try:
            self.task_manager.load()
            self.category_manager.load()
            self._mtime = current
        except Exception as exc:  # pragma: no cover - defensive
            logger.exception("Could not refresh from disk")
            self.task_manager.warnings.append(f"Could not refresh from disk: {exc}")

    def startup_warnings(self) -> list[str]:
        """Return de-duplicated storage warnings collected while loading."""

        seen: set[str] = set()
        messages: list[str] = []
        for warning in [
            *self.task_manager.warnings,
            *self.category_manager.warnings,
        ]:
            if warning and warning not in seen:
                seen.add(warning)
                messages.append(warning)
        return messages

    def _touch(self) -> None:
        """Remember the mtime written by our own save."""

        self._mtime = self._store.modified_at()

    # ------------------------------------------------------------------ #
    # Error translation
    # ------------------------------------------------------------------ #

    def _failure(self, exc: Exception, action: str) -> ActionResult:
        """Convert an exception into a friendly, loggable result."""

        if isinstance(exc, ActiveTaskLimitError):
            return ActionResult(False, str(exc), "warning")
        if isinstance(exc, StorageError):
            logger.error("Storage failure while trying to %s: %s", action, exc)
            return ActionResult(
                False,
                f"{exc} Your task was not saved. Check the data folder and try again.",
                "error",
            )
        if isinstance(exc, TodoAppError):
            return ActionResult(False, str(exc), "warning")
        logger.exception("Unexpected error while trying to %s", action)
        return ActionResult(
            False,
            "Something unexpected went wrong. Nothing was changed.",
            "error",
        )

    def _run(
        self,
        action: str,
        callback: Callable[[], Any],
        success_message: str = "",
    ) -> ActionResult:
        """Execute a mutation, translating errors and refreshing the mtime."""

        try:
            payload = callback()
            self._touch()
            return ActionResult(True, success_message, "success", payload)
        except Exception as exc:
            return self._failure(exc, action)

    # ------------------------------------------------------------------ #
    # Limit helpers
    # ------------------------------------------------------------------ #

    def limit_info(self) -> dict[str, Any]:
        """Return the numbers the sidebar and banner display."""

        active = self.task_manager.active_count()
        maximum = self.task_manager.max_active
        return {
            "active": active,
            "maximum": maximum,
            "remaining": max(0, maximum - active),
            "at_limit": active >= maximum,
            "over_limit": active > maximum,
        }

    # ------------------------------------------------------------------ #
    # Task commands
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
        request_id: str | None = None,
    ) -> ActionResult:
        """Create a task, re-using the result for a repeated ``request_id``.

        The idempotency key protects against the same form submission being
        processed twice by an accidental double rerun.
        """

        if request_id:
            if request_id in self._recent_request_set:
                return ActionResult(True, "This task was already added.", "info", None)

        if self.category_manager.get(category_id) is None:
            return ActionResult(
                False, "Choose a list before adding the task.", "warning"
            )

        try:
            task = self.task_manager.create_task(
                title,
                category_id,
                due_date=due_date,
                due_time=due_time,
                notes=notes,
                is_my_day=is_my_day,
            )
        except Exception as exc:
            return self._failure(exc, "create a task")

        self._touch()
        self._remember_request(request_id)
        remaining = self.limit_info()["remaining"]
        message = "Task added."
        if remaining == 0:
            message = (
                f"Task added. You now have {self.task_manager.max_active} active "
                "tasks — the limit."
            )
        return ActionResult(True, message, "success", task)

    def _remember_request(self, request_id: str | None) -> None:
        """Keep a bounded set of handled submission ids."""

        if not request_id:
            return
        if len(self._recent_requests) == self._recent_requests.maxlen:
            oldest = self._recent_requests.popleft()
            self._recent_request_set.discard(oldest)
        self._recent_requests.append(request_id)
        self._recent_request_set.add(request_id)

    def update_task(self, task_id: str, **changes: Any) -> ActionResult:
        """Edit a task without creating a new one."""

        if "category_id" in changes and self.category_manager.get(
            changes["category_id"]
        ) is None:
            return ActionResult(False, "That list does not exist.", "warning")

        return self._run(
            "update the task",
            lambda: self.task_manager.update_task(task_id, **changes),
            "Changes saved.",
        )

    def update_notes(self, task_id: str, notes: str) -> ActionResult:
        """Persist the notes textarea."""

        return self.update_task(task_id, notes=notes)

    def delete_task(self, task_id: str) -> ActionResult:
        """Delete a task and free a slot."""

        return self._run(
            "delete the task",
            lambda: self.task_manager.delete_task(task_id),
            "Task deleted.",
        )

    def toggle_complete(self, task_id: str) -> ActionResult:
        """Complete or reopen a task, respecting the limit on reopen."""

        task = self.task_manager.get_task(task_id)
        if task is None:
            return ActionResult(False, "That task no longer exists.", "warning")
        message = "Task reopened." if task.completed else "Task completed."
        return self._run(
            "toggle the task",
            lambda: self.task_manager.toggle_complete(task_id),
            message,
        )

    def set_my_day(self, task_id: str, value: bool) -> ActionResult:
        """Add or remove a task from My Day."""

        message = "Added to My Day." if value else "Removed from My Day."
        return self._run(
            "update My Day",
            lambda: self.task_manager.set_my_day(task_id, value),
            message,
        )

    def set_due_date(self, task_id: str, due_date: date | None) -> ActionResult:
        """Set or clear the due date (clearing also clears the time)."""

        if due_date is None:
            return self.update_task(task_id, due_date=None, due_time=None)
        return self.update_task(task_id, due_date=due_date)

    def set_due_time(self, task_id: str, due_time: time | None) -> ActionResult:
        """Set or clear the due time, which requires a due date."""

        task = self.task_manager.get_task(task_id)
        if task is None:
            return ActionResult(False, "That task no longer exists.", "warning")
        if due_time is not None and not task.due_date:
            return ActionResult(False, "Add a due date before setting a time.", "warning")
        return self.update_task(task_id, due_time=due_time)

    # ------------------------------------------------------------------ #
    # Subtask commands
    # ------------------------------------------------------------------ #

    def add_subtask(self, task_id: str, title: str) -> ActionResult:
        """Add a checklist item."""

        return self._run(
            "add the subtask",
            lambda: self.task_manager.add_subtask(task_id, title),
            "Subtask added.",
        )

    def toggle_subtask(self, task_id: str, subtask_id: str) -> ActionResult:
        """Check or uncheck a subtask."""

        return self._run(
            "toggle the subtask",
            lambda: self.task_manager.toggle_subtask(task_id, subtask_id),
            "Subtask updated.",
        )

    def rename_subtask(self, task_id: str, subtask_id: str, title: str) -> ActionResult:
        """Rename a checklist item."""

        return self._run(
            "rename the subtask",
            lambda: self.task_manager.rename_subtask(task_id, subtask_id, title),
            "Subtask renamed.",
        )

    def delete_subtask(self, task_id: str, subtask_id: str) -> ActionResult:
        """Delete a checklist item."""

        return self._run(
            "delete the subtask",
            lambda: self.task_manager.delete_subtask(task_id, subtask_id),
            "Subtask removed.",
        )

    # ------------------------------------------------------------------ #
    # Category commands
    # ------------------------------------------------------------------ #

    def create_category(self, name: str, color: str | None = None) -> ActionResult:
        """Create a custom list."""

        return self._run(
            "create the list",
            lambda: self.category_manager.create(name, color),
            "List created.",
        )

    def rename_category(self, category_id: str, name: str) -> ActionResult:
        """Rename an existing list."""

        return self._run(
            "rename the list",
            lambda: self.category_manager.rename(category_id, name),
            "List renamed.",
        )

    def delete_category(self, category_id: str) -> ActionResult:
        """Delete an empty custom list."""

        return self._run(
            "delete the list",
            lambda: self.category_manager.delete(category_id),
            "List deleted.",
        )

    # ------------------------------------------------------------------ #
    # Lookups used by the UI
    # ------------------------------------------------------------------ #

    def get_task(self, task_id: str) -> Task | None:
        """Return a task by id."""

        return self.task_manager.get_task(task_id)

    def get_category(self, category_id: str) -> Category | None:
        """Return a list by id."""

        return self.category_manager.get(category_id)

    def category_for(self, task: Task) -> Category | None:
        """Return the list a task belongs to."""

        return self.category_manager.get(task.category_id)

    def category_name(self, task: Task) -> str:
        """Return a task's list name with a sensible fallback."""

        return self.category_manager.name_for(task.category_id)

    def category_color(self, task: Task) -> str:
        """Return a task's list colour with a sensible fallback."""

        return self.category_manager.color_for(task.category_id)

    def category_options(self) -> list[Category]:
        """Return lists in display order."""

        return self.category_manager.all_categories()

    def reminder_label(self, task: Task, now: datetime | None = None) -> str:
        """Return the due label for a task card."""

        return self.reminder_manager.label(task, now)

    def reminder_variant(self, task: Task, now: datetime | None = None) -> str:
        """Return the badge variant for a task card."""

        return self.reminder_manager.variant(task, now)

    def reminder_alerts(self, now: datetime | None = None) -> list[ReminderAlert]:
        """Return overdue and due-soon alerts."""

        return self.reminder_manager.alerts(
            self.task_manager.active_tasks(), now
        )

    # ------------------------------------------------------------------ #
    # View models
    # ------------------------------------------------------------------ #

    def build_view(
        self,
        view: str,
        *,
        search: str = "",
        filters: dict[str, str] | None = None,
    ) -> ViewData:
        """Build the current page's view model."""

        now = datetime.now()
        filters = dict(filters or {})

        if view == settings.VIEW_SEARCH:
            return self._search_view(search, filters, now)
        if view.startswith(settings.VIEW_LIST_PREFIX):
            category_id = view[len(settings.VIEW_LIST_PREFIX):]
            return self._list_view(category_id, filters, now)
        if view == settings.VIEW_ALL:
            return self._all_view(filters, now)
        if view == settings.VIEW_NEXT_7:
            return self._next_7_view(now)
        return self._my_day_view(now)

    def _search_view(
        self, search: str, filters: dict[str, str], now: datetime
    ) -> ViewData:
        """Search results grouped by due date."""

        query = (search or "").strip()
        if not query:
            return ViewData(
                title="Search",
                subtitle="Type in the sidebar to find a task.",
                empty_hint="Search matches titles, notes and subtasks.",
            )

        found = self.task_manager.search(query)
        category_id = filters.get("category") or None
        if category_id:
            found = [task for task in found if task.category_id == category_id]
        status = filters.get("status", "active")
        active, completed = self._split(found, status)

        return ViewData(
            title=f"Results for “{query}”",
            subtitle=f"{len(found)} match(es)",
            groups=self._group_by_time(active, now),
            completed=completed,
            empty_hint="No task matches that search.",
        )

    def _list_view(
        self, category_id: str, filters: dict[str, str], now: datetime
    ) -> ViewData:
        """One custom list."""

        category = self.category_manager.get(category_id)
        if category is None:
            return ViewData(
                title="List not found",
                subtitle="This list may have been deleted.",
                empty_hint="Pick another list in the sidebar.",
            )

        status = filters.get("status", "active")
        due_filter = filters.get("due", "any")
        pool = self.task_manager.filter_tasks(
            status=status,
            category_id=category_id,
            due_bucket=due_filter,
            reference=now,
        )
        active, completed = self._split(pool, status)
        return ViewData(
            title=category.name,
            subtitle=self._subtitle(active, completed),
            groups=self._group_by_time(active, now),
            completed=completed,
            show_filters=True,
            empty_hint="No tasks in this list yet.",
        )

    def _all_view(self, filters: dict[str, str], now: datetime) -> ViewData:
        """Every task, grouped by list."""

        status = filters.get("status", "active")
        category_filter = filters.get("category") or None
        due_filter = filters.get("due", "any")

        pool = self.task_manager.filter_tasks(
            status=status,
            category_id=category_filter,
            due_bucket=due_filter,
            reference=now,
        )
        active, completed = self._split(pool, status)

        groups: list[TaskGroup] = []
        known_ids: set[str] = set()
        for category in self.category_manager.all_categories():
            known_ids.add(category.id)
            tasks = [task for task in active if task.category_id == category.id]
            if tasks:
                groups.append(
                    TaskGroup(category.name, self.task_manager.sort_tasks(tasks))
                )

        orphans = [task for task in active if task.category_id not in known_ids]
        if orphans:
            groups.append(
                TaskGroup(
                    settings.FALLBACK_CATEGORY_NAME,
                    self.task_manager.sort_tasks(orphans),
                )
            )

        return ViewData(
            title="All Tasks",
            subtitle=self._subtitle(active, completed),
            groups=groups,
            completed=completed,
            show_filters=True,
            empty_hint="Your workspace is empty. Add a task below.",
        )

    def _my_day_view(self, now: datetime) -> ViewData:
        """Tasks for today: flagged, overdue or due today."""

        active = self.task_manager.my_day_tasks(now)
        completed = [
            task
            for task in self.task_manager.completed_tasks()
            if task.is_my_day
        ]
        return ViewData(
            title="My Day",
            subtitle=now.strftime("%A, %B %d"),
            groups=self._group_by_time(active, now),
            completed=completed,
            empty_hint="Nothing planned yet. Add a task or press “Plan My Day”.",
        )

    def _next_7_view(self, now: datetime) -> ViewData:
        """One group per day for the coming week."""

        tasks = self.task_manager.next_7_days(now)
        groups: list[TaskGroup] = []
        for offset in range(0, 8):
            target = (now + timedelta(days=offset)).date()
            day_tasks = [
                task for task in tasks if task.due_date == target.isoformat()
            ]
            if day_tasks:
                groups.append(TaskGroup(self._day_heading(target, now.date()), day_tasks))

        return ViewData(
            title="Next 7 Days",
            subtitle=f"{len(tasks)} scheduled task(s)",
            groups=groups,
            empty_hint="Nothing scheduled in the next seven days.",
        )

    # ------------------------------------------------------------------ #
    # Grouping helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _split(tasks: list[Task], status: str) -> tuple[list[Task], list[Task]]:
        """Split a filtered pool into active and completed lists."""

        if status == "active":
            return [task for task in tasks if task.is_active], []
        if status == "completed":
            return [], [task for task in tasks if task.completed]
        return (
            [task for task in tasks if task.is_active],
            [task for task in tasks if task.completed],
        )

    @staticmethod
    def _subtitle(active: list[Task], completed: list[Task]) -> str:
        """Return the “n active · m completed” subtitle."""

        parts = [f"{len(active)} active"]
        if completed:
            parts.append(f"{len(completed)} completed")
        return " · ".join(parts)

    def _group_by_time(self, tasks: list[Task], now: datetime) -> list[TaskGroup]:
        """Group tasks into Today / Tomorrow / Upcoming / Anytime."""

        reference = now.date()
        tomorrow = reference + timedelta(days=1)
        buckets: dict[str, list[Task]] = {
            "Today": [],
            "Tomorrow": [],
            "Upcoming": [],
            "Anytime": [],
        }

        for task in tasks:
            if not task.due_date:
                buckets["Anytime"].append(task)
                continue
            parsed = parse_date(task.due_date)
            if parsed is None:  # pragma: no cover - validation prevents this
                buckets["Anytime"].append(task)
            elif parsed <= reference:
                buckets["Today"].append(task)
            elif parsed == tomorrow:
                buckets["Tomorrow"].append(task)
            else:
                buckets["Upcoming"].append(task)

        groups: list[TaskGroup] = []
        for title, bucket_tasks in buckets.items():
            if bucket_tasks:
                groups.append(
                    TaskGroup(title, self.task_manager.sort_tasks(bucket_tasks))
                )
        return groups

    @staticmethod
    def _day_heading(target: date, reference: date) -> str:
        """Return a heading such as Today / Tomorrow / Wednesday, Dec 10."""

        if target == reference:
            return "Today"
        if target == reference + timedelta(days=1):
            return "Tomorrow"
        return target.strftime("%A, %b %d")

    # ------------------------------------------------------------------ #
    # Sidebar data
    # ------------------------------------------------------------------ #

    def sidebar_counts(self) -> dict[str, Any]:
        """Return the badge counts shown in the sidebar."""

        return {
            "my_day": len(self.task_manager.my_day_tasks()),
            "next_7": len(self.task_manager.next_7_days()),
            "all": self.task_manager.active_count(),
            "lists": self.category_manager.counts(),
        }

    # ------------------------------------------------------------------ #
    # Plan My Day
    # ------------------------------------------------------------------ #

    def plan_my_day(self) -> ActionResult:
        """Flag overdue, due-today and a few older tasks into My Day."""

        try:
            now = datetime.now()
            active = self.task_manager.active_tasks()
            if not active:
                return ActionResult(
                    False, "There are no active tasks to plan.", "info"
                )

            selected_ids: set[str] = set()

            # Overdue and today's work is always part of the plan.
            for task in active:
                if task.is_my_day:
                    continue
                if task.is_overdue(now) or task.is_due_today(now):
                    selected_ids.add(task.id)

            # Then top up with the earliest remaining tasks.
            extra_slots = settings.MY_DAY_AUTO_PLAN_COUNT
            for task in active:
                if extra_slots <= 0:
                    break
                if task.is_my_day or task.id in selected_ids:
                    continue
                selected_ids.add(task.id)
                extra_slots -= 1

            if not selected_ids:
                return ActionResult(
                    False, "Your day is already planned.", "info"
                )

            changed = self.task_manager.set_my_day_many(selected_ids, True)
            self._touch()
            return ActionResult(
                True,
                f"Added {changed} task(s) to My Day.",
                "success",
                changed,
            )
        except Exception as exc:
            return self._failure(exc, "plan the day")

    # ------------------------------------------------------------------ #
    # Diagnostics
    # ------------------------------------------------------------------ #

    def data_location(self) -> str:
        """Return a display path for the settings/troubleshooting panel."""

        return str(self._store.path)
