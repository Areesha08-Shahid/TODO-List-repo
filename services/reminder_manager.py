"""Reminder and due-date presentation logic.

Streamlit cannot run background schedulers, so "reminders" are in-app:
a task is classified as overdue / due soon / today / later and the dashboard
shows that information.  No OS notifications are attempted.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from config import settings
from models.task import Task
from utils.helpers import (
    day_label,
    format_time_label,
    humanize_delta,
    parse_time,
)


@dataclass(frozen=True)
class ReminderAlert:
    """A short, user-facing notice about a due task."""

    task_id: str
    title: str
    message: str
    level: str  # "danger" or "warning"


class ReminderManager:
    """Classify due dates and produce display labels.

    The class is stateless apart from the lead time, which makes it trivial to
    unit test with a frozen ``now`` value.
    """

    def __init__(self, lead_minutes: int = settings.REMINDER_LEAD_MINUTES) -> None:
        self._lead = timedelta(minutes=max(1, int(lead_minutes)))

    # ------------------------------------------------------------------ #
    # Classification
    # ------------------------------------------------------------------ #

    def bucket(self, task: Task, now: datetime | None = None) -> str:
        """Return one of ``completed``/``no_date``/``overdue``/``due_soon``/
        ``today``/``tomorrow``/``week``/``later``."""

        now = now or datetime.now()
        if task.completed:
            return "completed"
        if not task.due_date:
            return "no_date"

        due = task.due_datetime
        if due is None:
            return "no_date"
        if due < now:
            return "overdue"
        if task.due_time and due - now <= self._lead:
            return "due_soon"
        if due.date() == now.date():
            return "today"
        if due.date() == now.date() + timedelta(days=1):
            return "tomorrow"
        if (due.date() - now.date()).days <= 7:
            return "week"
        return "later"

    def label(self, task: Task, now: datetime | None = None) -> str:
        """Return a compact due-date label for the task card."""

        now = now or datetime.now()
        bucket = self.bucket(task, now)
        if bucket == "completed":
            return "Completed"
        if bucket == "no_date":
            return "No due date"

        due = task.due_datetime
        if due is None:  # pragma: no cover - guarded by bucket
            return "No due date"

        if bucket == "overdue":
            return f"Overdue · {humanize_delta(now - due)}"
        if bucket == "due_soon":
            return f"Due in {humanize_delta(due - now)}"

        suffix = ""
        due_time = parse_time(task.due_time)
        if due_time is not None:
            suffix = f" · {format_time_label(due_time)}"

        if bucket == "today":
            return f"Today{suffix}"
        if bucket == "tomorrow":
            return f"Tomorrow{suffix}"
        return f"{day_label(due.date(), now.date())}{suffix}"

    def variant(self, task: Task, now: datetime | None = None) -> str:
        """Return a CSS variant for the due badge."""

        bucket = self.bucket(task, now)
        if bucket == "overdue":
            return "danger"
        if bucket in {"due_soon", "today"}:
            return "soon"
        return ""

    # ------------------------------------------------------------------ #
    # Alerts
    # ------------------------------------------------------------------ #

    def alerts(
        self, tasks: list[Task], now: datetime | None = None
    ) -> list[ReminderAlert]:
        """Return overdue and due-soon alerts for the dashboard banner."""

        now = now or datetime.now()
        result: list[ReminderAlert] = []
        for task in tasks:
            if not task.is_active or not task.reminder_enabled:
                continue
            due = task.due_datetime
            if due is None:
                continue

            if due < now:
                result.append(
                    ReminderAlert(
                        task_id=task.id,
                        title=task.title,
                        message=f"“{task.title}” is overdue by {humanize_delta(now - due)}.",
                        level="danger",
                    )
                )
            elif task.due_time and due - now <= self._lead:
                result.append(
                    ReminderAlert(
                        task_id=task.id,
                        title=task.title,
                        message=f"“{task.title}” is due in {humanize_delta(due - now)}.",
                        level="warning",
                    )
                )
        return result
