"""Model validation and serialisation tests."""

from __future__ import annotations

import unittest
from datetime import date, datetime

from models.subtask import SubTask
from models.task import Task
from utils.exceptions import ValidationError


def make_task(**overrides) -> Task:
    """Build a valid task with sensible defaults."""

    payload = {
        "id": "tsk_test",
        "title": "Write the report",
        "category_id": "cat_work",
        "created_at": "2026-05-10T09:00:00",
        "updated_at": "2026-05-10T09:00:00",
    }
    payload.update(overrides)
    return Task(**payload)


class TaskModelTests(unittest.TestCase):
    def test_title_is_required_and_trimmed(self) -> None:
        task = make_task(title="  Buy milk  ")
        self.assertEqual(task.title, "Buy milk")

    def test_empty_title_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            make_task(title="   ")

    def test_long_title_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            make_task(title="x" * 121)

    def test_time_requires_date(self) -> None:
        with self.assertRaises(ValidationError):
            make_task(due_time="17:30")

    def test_invalid_date_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            make_task(due_date="not-a-date")

    def test_notes_are_capped(self) -> None:
        with self.assertRaises(ValidationError):
            make_task(notes="x" * 2001)

    def test_due_datetime_uses_end_of_day_without_time(self) -> None:
        task = make_task(due_date="2026-05-12")
        self.assertEqual(task.due_datetime, datetime(2026, 5, 12, 23, 59))
        self.assertIsNone(task.due_time)

    def test_overdue_logic(self) -> None:
        task = make_task(due_date="2026-05-09", due_time="10:00")
        self.assertTrue(task.is_overdue(datetime(2026, 5, 10, 9, 0)))
        self.assertFalse(task.is_overdue(datetime(2026, 5, 9, 8, 0)))

    def test_completed_task_is_not_active_or_overdue(self) -> None:
        task = make_task(due_date="2026-05-01", completed=True)
        self.assertFalse(task.is_active)
        self.assertFalse(task.is_overdue(datetime(2026, 5, 10)))
        self.assertIsNotNone(task.completed_at)

    def test_subtask_progress(self) -> None:
        task = make_task(
            subtasks=[
                SubTask(id="sub_1", title="One", completed=True),
                SubTask(id="sub_2", title="Two"),
            ]
        )
        self.assertEqual(task.subtask_progress, (1, 2))

    def test_duplicate_subtask_ids_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            make_task(
                subtasks=[
                    SubTask(id="sub_1", title="One"),
                    SubTask(id="sub_1", title="Two"),
                ]
            )

    def test_round_trip(self) -> None:
        original = make_task(
            due_date="2026-05-11",
            due_time="17:45",
            notes="Use the new template.",
            is_my_day=True,
            subtasks=[SubTask(id="sub_1", title="Collect data", completed=True)],
        )
        restored = Task.from_dict(original.to_dict())
        self.assertEqual(restored.to_dict(), original.to_dict())
        self.assertEqual(restored.title, original.title)

    def test_legacy_category_name_is_mapped_to_id(self) -> None:
        restored = Task.from_dict(
            {
                "title": "Legacy task",
                "category": "Personal",
            }
        )
        self.assertEqual(restored.category_id, "Personal")
        self.assertTrue(restored.id.startswith("tsk_"))

    def test_invalid_record_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            Task.from_dict({"title": None})


class SubtaskModelTests(unittest.TestCase):
    def test_title_required(self) -> None:
        with self.assertRaises(ValidationError):
            SubTask(id="sub_1", title="  ")

    def test_round_trip(self) -> None:
        subtask = SubTask(id="sub_1", title="Call the bank", completed=True)
        self.assertEqual(SubTask.from_dict(subtask.to_dict()), subtask)


if __name__ == "__main__":
    unittest.main()
