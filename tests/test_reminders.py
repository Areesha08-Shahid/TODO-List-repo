"""Due-date classification tests with a frozen ``now``."""

from __future__ import annotations

import unittest
from datetime import datetime

from models.task import Task
from services.reminder_manager import ReminderManager


NOW = datetime(2026, 5, 10, 12, 0)


def task(**overrides) -> Task:
    payload = {
        "id": "tsk_test",
        "title": "Test task",
        "category_id": "cat_personal",
        "created_at": "2026-05-01T09:00:00",
        "updated_at": "2026-05-01T09:00:00",
    }
    payload.update(overrides)
    return Task(**payload)


class ReminderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reminders = ReminderManager(lead_minutes=60)

    def test_no_due_date(self) -> None:
        item = task()
        self.assertEqual(self.reminders.bucket(item, NOW), "no_date")
        self.assertEqual(self.reminders.label(item, NOW), "No due date")

    def test_overdue(self) -> None:
        item = task(due_date="2026-05-10", due_time="09:30")
        self.assertEqual(self.reminders.bucket(item, NOW), "overdue")
        self.assertIn("Overdue", self.reminders.label(item, NOW))
        self.assertEqual(self.reminders.variant(item, NOW), "danger")

    def test_due_soon(self) -> None:
        item = task(due_date="2026-05-10", due_time="12:30")
        self.assertEqual(self.reminders.bucket(item, NOW), "due_soon")
        self.assertEqual(self.reminders.label(item, NOW), "Due in 30m")

    def test_today_without_time(self) -> None:
        item = task(due_date="2026-05-10")
        self.assertEqual(self.reminders.bucket(item, NOW), "today")
        self.assertEqual(self.reminders.label(item, NOW), "Today")

    def test_today_with_time(self) -> None:
        item = task(due_date="2026-05-10", due_time="18:00")
        self.assertEqual(self.reminders.label(item, NOW), "Today · 6:00 PM")

    def test_tomorrow(self) -> None:
        item = task(due_date="2026-05-11", due_time="09:00")
        self.assertEqual(self.reminders.bucket(item, NOW), "tomorrow")
        self.assertEqual(self.reminders.label(item, NOW), "Tomorrow · 9:00 AM")

    def test_this_week(self) -> None:
        item = task(due_date="2026-05-14")
        self.assertEqual(self.reminders.bucket(item, NOW), "week")
        self.assertIn("Thu, May 14", self.reminders.label(item, NOW))

    def test_later(self) -> None:
        item = task(due_date="2026-06-30")
        self.assertEqual(self.reminders.bucket(item, NOW), "later")

    def test_completed(self) -> None:
        item = task(due_date="2026-05-10", completed=True)
        self.assertEqual(self.reminders.bucket(item, NOW), "completed")
        self.assertEqual(self.reminders.label(item, NOW), "Completed")

    def test_alerts(self) -> None:
        items = [
            task(id="tsk_over", title="Overdue", due_date="2026-05-10", due_time="09:00"),
            task(id="tsk_soon", title="Soon", due_date="2026-05-10", due_time="12:20"),
            task(id="tsk_later", title="Later", due_date="2026-05-12"),
            task(
                id="tsk_off",
                title="Reminder off",
                due_date="2026-05-10",
                due_time="12:20",
                reminder_enabled=False,
            ),
        ]
        alerts = self.reminders.alerts(items, NOW)
        self.assertEqual({alert.task_id for alert in alerts}, {"tsk_over", "tsk_soon"})
        self.assertEqual(alerts[0].level, "danger")
        self.assertEqual(alerts[1].level, "warning")


if __name__ == "__main__":
    unittest.main()
