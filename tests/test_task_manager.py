"""Business-rule tests, with special focus on the 10 active task limit."""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from services.task_manager import TaskManager
from models.task import Task
from utils.exceptions import (
    ActiveTaskLimitError,
    SubtaskNotFoundError,
    TaskNotFoundError,
    ValidationError,
)


class InMemoryTaskRepository:
    """Minimal repository double: the manager only needs load/save."""

    def __init__(self) -> None:
        self.tasks = []
        self.save_calls = 0

    def load(self):
        return list(self.tasks)

    def save(self, tasks) -> None:
        self.tasks = list(tasks)
        self.save_calls += 1


def build_manager(max_active: int = 10) -> tuple[TaskManager, InMemoryTaskRepository]:
    repository = InMemoryTaskRepository()
    return TaskManager(repository, max_active=max_active), repository


def fill(manager: TaskManager, count: int, prefix: str = "Task") -> list:
    return [
        manager.create_task(f"{prefix} {index}", "cat_personal")
        for index in range(count)
    ]


class ActiveTaskLimitTests(unittest.TestCase):
    def test_can_create_up_to_ten(self) -> None:
        manager, _ = build_manager()
        tasks = fill(manager, 10)
        self.assertEqual(manager.active_count(), 10)
        self.assertEqual(len(tasks), 10)
        self.assertTrue(manager.is_at_limit())
        self.assertEqual(manager.remaining_slots(), 0)

    def test_eleventh_task_is_rejected(self) -> None:
        manager, repository = build_manager()
        fill(manager, 10)
        saves_before = repository.save_calls

        with self.assertRaises(ActiveTaskLimitError):
            manager.create_task("The eleventh task", "cat_personal")

        self.assertEqual(manager.active_count(), 10)
        self.assertEqual(len(manager.all_tasks()), 10)
        self.assertEqual(repository.save_calls, saves_before)

    def test_completing_a_task_frees_a_slot(self) -> None:
        manager, _ = build_manager()
        tasks = fill(manager, 10)
        manager.set_completed(tasks[0].id, True)
        self.assertEqual(manager.active_count(), 9)

        new_task = manager.create_task("Now allowed", "cat_personal")
        self.assertEqual(manager.active_count(), 10)
        self.assertEqual(len(manager.all_tasks()), 11)
        self.assertIsNotNone(new_task.id)

    def test_deleting_a_task_frees_a_slot(self) -> None:
        manager, _ = build_manager()
        tasks = fill(manager, 10)
        manager.delete_task(tasks[0].id)
        self.assertEqual(manager.active_count(), 9)
        manager.create_task("Replacement", "cat_personal")
        self.assertEqual(manager.active_count(), 10)

    def test_editing_does_not_consume_a_slot(self) -> None:
        manager, _ = build_manager()
        tasks = fill(manager, 10)
        original_id = tasks[0].id

        updated = manager.update_task(
            original_id,
            title="A new title",
            category_id="cat_work",
            notes="Edited",
        )

        self.assertEqual(updated.id, original_id)
        self.assertEqual(len(manager.all_tasks()), 10)
        self.assertEqual(manager.active_count(), 10)
        with self.assertRaises(ActiveTaskLimitError):
            manager.create_task("Still blocked", "cat_personal")

    def test_reopening_at_the_limit_is_rejected(self) -> None:
        manager, _ = build_manager()
        tasks = fill(manager, 10)
        completed = manager.set_completed(tasks[0].id, True)
        manager.create_task("Filling the freed slot", "cat_personal")
        self.assertEqual(manager.active_count(), 10)

        with self.assertRaises(ActiveTaskLimitError):
            manager.set_completed(completed.id, False)

        self.assertEqual(manager.active_count(), 10)
        reopened = manager.get_task(completed.id)
        self.assertIsNotNone(reopened)
        self.assertTrue(reopened.completed)

    def test_completed_tasks_do_not_count(self) -> None:
        manager, _ = build_manager()
        tasks = fill(manager, 10)
        for task in tasks:
            manager.set_completed(task.id, True)
        self.assertEqual(manager.active_count(), 0)

        for index in range(10):
            manager.create_task(f"Fresh {index}", "cat_personal")
        self.assertEqual(manager.active_count(), 10)

    def test_limit_holds_after_reload(self) -> None:
        manager, repository = build_manager()
        fill(manager, 10)

        reloaded = TaskManager(repository, max_active=10)
        self.assertEqual(reloaded.active_count(), 10)
        with self.assertRaises(ActiveTaskLimitError):
            reloaded.create_task("After restart", "cat_personal")


class OverflowRecoveryTests(unittest.TestCase):
    def test_loaded_overflow_allows_edits_but_blocks_growth(self) -> None:
        repository = InMemoryTaskRepository()
        manager = TaskManager(repository, max_active=10)

        # Simulate a hand-edited file with 11 active tasks.
        repository.save(
            [
                Task(
                    id=f"tsk_{index}",
                    title=f"Task {index}",
                    category_id="cat_personal",
                    created_at="2026-01-01T09:00:00",
                    updated_at="2026-01-01T09:00:00",
                )
                for index in range(11)
            ]
        )

        overflowed = TaskManager(repository, max_active=10)
        self.assertEqual(overflowed.active_count(), 11)

        # Editing and completing are still possible...
        overflowed.update_task("tsk_0", title="Edited while over limit")
        overflowed.set_completed("tsk_0", True)
        self.assertEqual(overflowed.active_count(), 10)

        # ...but the limit can never grow further.
        with self.assertRaises(ActiveTaskLimitError):
            overflowed.create_task("Blocked", "cat_personal")


class TaskCommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager, self.repository = build_manager()

    def test_create_and_fetch(self) -> None:
        task = self.manager.create_task(
            "Book dentist",
            "cat_personal",
            due_date=date.today() + timedelta(days=1),
            due_time="09:30",
        )
        self.assertEqual(self.manager.get_task(task.id).title, "Book dentist")
        self.assertEqual(task.due_time, "09:30")

    def test_update_unknown_field_rejected(self) -> None:
        task = self.manager.create_task("Original", "cat_personal")
        with self.assertRaises(ValidationError):
            self.manager.update_task(task.id, completed=True)

    def test_update_missing_task_raises(self) -> None:
        with self.assertRaises(TaskNotFoundError):
            self.manager.update_task("tsk_missing", title="Nope")

    def test_delete_removes_task(self) -> None:
        task = self.manager.create_task("Temporary", "cat_personal")
        self.manager.delete_task(task.id)
        self.assertIsNone(self.manager.get_task(task.id))
        with self.assertRaises(TaskNotFoundError):
            self.manager.delete_task(task.id)

    def test_completion_toggle(self) -> None:
        task = self.manager.create_task("Toggle me", "cat_personal")
        self.assertTrue(self.manager.toggle_complete(task.id).completed)
        self.assertFalse(self.manager.toggle_complete(task.id).completed)

    def test_my_day(self) -> None:
        task = self.manager.create_task("Focus work", "cat_work")
        self.manager.set_my_day(task.id, True)
        self.assertIn(task.id, [item.id for item in self.manager.my_day_tasks()])
        self.manager.set_my_day(task.id, False)
        self.assertNotIn(task.id, [item.id for item in self.manager.my_day_tasks()])

    def test_search_matches_notes_and_subtasks(self) -> None:
        task = self.manager.create_task("Groceries", "cat_grocery")
        self.manager.add_subtask(task.id, "Oat milk")
        self.manager.update_task(task.id, notes="Use the blue coupon")
        self.assertEqual(len(self.manager.search("oat milk")), 1)
        self.assertEqual(len(self.manager.search("blue coupon")), 1)
        self.assertEqual(self.manager.search("nothing"), [])


class SubtaskTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manager, _ = build_manager()
        self.task = self.manager.create_task("Ship release", "cat_work")

    def test_add_and_toggle(self) -> None:
        subtask = self.manager.add_subtask(self.task.id, "Write changelog")
        self.assertFalse(subtask.completed)

        toggled = self.manager.toggle_subtask(self.task.id, subtask.id)
        self.assertTrue(toggled.completed)
        self.assertEqual(
            self.manager.get_task(self.task.id).subtask_progress, (1, 1)
        )

    def test_rename_preserves_completion(self) -> None:
        subtask = self.manager.add_subtask(self.task.id, "Old name")
        self.manager.toggle_subtask(self.task.id, subtask.id)
        renamed = self.manager.rename_subtask(
            self.task.id, subtask.id, "New name"
        )
        self.assertEqual(renamed.title, "New name")
        self.assertTrue(renamed.completed)

    def test_delete_subtask(self) -> None:
        subtask = self.manager.add_subtask(self.task.id, "Remove me")
        self.manager.delete_subtask(self.task.id, subtask.id)
        self.assertEqual(self.manager.get_task(self.task.id).subtasks, [])
        with self.assertRaises(SubtaskNotFoundError):
            self.manager.delete_subtask(self.task.id, subtask.id)

    def test_blank_subtask_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            self.manager.add_subtask(self.task.id, "  ")


class SortingAndFilterTests(unittest.TestCase):
    def test_tasks_sort_by_due_date(self) -> None:
        manager, _ = build_manager()
        later = manager.create_task("Later", "cat_personal", due_date="2026-06-01")
        sooner = manager.create_task("Sooner", "cat_personal", due_date="2026-05-20")
        undated = manager.create_task("Undated", "cat_personal")

        ordered = [task.id for task in manager.active_tasks()]
        self.assertEqual(ordered, [sooner.id, later.id, undated.id])

    def test_due_filters(self) -> None:
        manager, _ = build_manager()
        today = date.today()
        manager.create_task("Today", "cat_personal", due_date=today)
        manager.create_task("Soon", "cat_personal", due_date=today + timedelta(days=2))
        manager.create_task("Later", "cat_personal", due_date=today + timedelta(days=20))
        manager.create_task("No date", "cat_personal")

        today_results = manager.filter_tasks(due_bucket="today")
        self.assertEqual([task.title for task in today_results], ["Today"])

        week_results = manager.filter_tasks(due_bucket="week")
        self.assertEqual({task.title for task in week_results}, {"Today", "Soon"})

        undated = manager.filter_tasks(due_bucket="no_date")
        self.assertEqual([task.title for task in undated], ["No date"])


if __name__ == "__main__":
    unittest.main()
