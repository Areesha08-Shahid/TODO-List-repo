"""End-to-end controller tests against a real temporary JSON file."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, time
from pathlib import Path

from controllers.app_controller import AppController


class ControllerTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.path = Path(self._temp.name) / "app_data.json"
        self.controller = AppController(data_file=self.path)

    def create_many(self, count: int) -> None:
        for index in range(count):
            result = self.controller.create_task(
                f"Task {index}", "cat_personal"
            )
            self.assertTrue(result.ok, result.message)


class BootstrapTests(ControllerTestCase):
    def test_default_lists_are_seeded(self) -> None:
        names = [category.name for category in self.controller.category_options()]
        self.assertEqual(names, ["Personal", "Work", "Grocery"])

    def test_data_file_is_created(self) -> None:
        self.create_many(1)
        self.assertTrue(self.path.exists())
        document = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(document["tasks"]), 1)
        self.assertEqual(len(document["categories"]), 3)


class LimitTests(ControllerTestCase):
    def test_tenth_task_succeeds_and_eleventh_is_a_warning(self) -> None:
        self.create_many(10)
        self.assertTrue(self.controller.limit_info()["at_limit"])

        rejected = self.controller.create_task("Eleventh", "cat_personal")

        self.assertFalse(rejected.ok)
        self.assertEqual(rejected.level, "warning")
        self.assertIn("10", rejected.message)
        self.assertEqual(self.controller.task_manager.active_count(), 10)

    def test_limit_survives_a_new_controller(self) -> None:
        self.create_many(10)
        restarted = AppController(data_file=self.path)

        self.assertEqual(restarted.task_manager.active_count(), 10)
        rejected = restarted.create_task("After restart", "cat_personal")
        self.assertFalse(rejected.ok)

    def test_completion_and_deletion_free_slots(self) -> None:
        self.create_many(10)
        first = self.controller.task_manager.active_tasks()[0]

        completed = self.controller.toggle_complete(first.id)
        self.assertTrue(completed.ok)
        self.assertTrue(self.controller.create_task("Freed by completion", "cat_personal").ok)

        another = self.controller.task_manager.active_tasks()[0]
        self.assertTrue(self.controller.delete_task(another.id).ok)
        self.assertTrue(self.controller.create_task("Freed by deletion", "cat_personal").ok)

    def test_reopening_at_the_limit_is_blocked(self) -> None:
        self.create_many(10)
        first = self.controller.task_manager.active_tasks()[0]
        self.controller.toggle_complete(first.id)
        self.controller.create_task("Replacement", "cat_personal")

        reopened = self.controller.toggle_complete(first.id)

        self.assertFalse(reopened.ok)
        self.assertEqual(reopened.level, "warning")
        self.assertTrue(self.controller.task_manager.get_task(first.id).completed)

    def test_edit_keeps_the_same_slot(self) -> None:
        self.create_many(10)
        target = self.controller.task_manager.active_tasks()[0]
        result = self.controller.update_task(target.id, title="Edited title")

        self.assertTrue(result.ok)
        self.assertEqual(self.controller.task_manager.active_count(), 10)
        self.assertEqual(len(self.controller.task_manager.all_tasks()), 10)
        self.assertEqual(
            self.controller.task_manager.get_task(target.id).title, "Edited title"
        )


class TaskFlowTests(ControllerTestCase):
    def test_duplicate_request_id_is_idempotent(self) -> None:
        first = self.controller.create_task(
            "Only once", "cat_personal", request_id="request-1"
        )
        second = self.controller.create_task(
            "Only once", "cat_personal", request_id="request-1"
        )
        self.assertTrue(first.ok)
        self.assertTrue(second.ok)
        self.assertEqual(len(self.controller.task_manager.all_tasks()), 1)

    def test_due_date_and_time_validation(self) -> None:
        created = self.controller.create_task("Schedule me", "cat_work")
        task = created.payload

        no_date = self.controller.set_due_time(task.id, time(9, 0))
        self.assertFalse(no_date.ok)
        self.assertIn("date", no_date.message.lower())

        self.assertTrue(self.controller.set_due_date(task.id, date.today()).ok)
        self.assertTrue(self.controller.set_due_time(task.id, time(9, 0)).ok)
        self.assertTrue(self.controller.set_due_date(task.id, None).ok)

        refreshed = self.controller.get_task(task.id)
        self.assertIsNone(refreshed.due_date)
        self.assertIsNone(refreshed.due_time)

    def test_subtask_flow(self) -> None:
        task = self.controller.create_task("Parent", "cat_work").payload
        added = self.controller.add_subtask(task.id, "Child")
        self.assertTrue(added.ok)
        subtask = added.payload

        self.assertTrue(self.controller.toggle_subtask(task.id, subtask.id).ok)
        self.assertTrue(
            self.controller.rename_subtask(task.id, subtask.id, "Renamed").ok
        )
        self.assertTrue(self.controller.delete_subtask(task.id, subtask.id).ok)
        self.assertEqual(self.controller.get_task(task.id).subtasks, [])

    def test_notes_are_persisted(self) -> None:
        task = self.controller.create_task("Notes", "cat_personal").payload
        self.assertTrue(self.controller.update_notes(task.id, "Remember this").ok)

        restarted = AppController(data_file=self.path)
        self.assertEqual(restarted.get_task(task.id).notes, "Remember this")

    def test_plan_my_day_flags_tasks(self) -> None:
        today_task = self.controller.create_task(
            "Due today", "cat_personal", due_date=date.today()
        ).payload
        self.controller.create_task("Someday", "cat_work")

        result = self.controller.plan_my_day()

        self.assertTrue(result.ok)
        self.assertTrue(self.controller.get_task(today_task.id).is_my_day)

    def test_view_models(self) -> None:
        self.controller.create_task(
            "My day task", "cat_personal", due_date=date.today(), is_my_day=True
        )
        self.controller.create_task("Other task", "cat_work")

        my_day = self.controller.build_view("my_day")
        self.assertEqual(my_day.title, "My Day")
        self.assertTrue(any(group.tasks for group in my_day.groups))

        all_view = self.controller.build_view("all")
        self.assertEqual(all_view.title, "All Tasks")
        self.assertTrue(all_view.show_filters)

        search = self.controller.build_view("search", search="other")
        self.assertEqual(len(search.groups), 1)

    def test_sidebar_counts(self) -> None:
        self.controller.create_task("One", "cat_personal")
        counts = self.controller.sidebar_counts()
        self.assertEqual(counts["all"], 1)
        self.assertEqual(counts["lists"]["cat_personal"], 1)


class CategoryFlowTests(ControllerTestCase):
    def test_create_list(self) -> None:
        result = self.controller.create_category("Reading")
        self.assertTrue(result.ok)
        self.assertIsNotNone(self.controller.get_category(result.payload.id))

    def test_duplicate_name_rejected(self) -> None:
        self.controller.create_category("Reading")
        duplicate = self.controller.create_category("reading")
        self.assertFalse(duplicate.ok)
        self.assertIn("already", duplicate.message.lower())

    def test_default_list_cannot_be_deleted(self) -> None:
        result = self.controller.delete_category("cat_work")
        self.assertFalse(result.ok)

    def test_list_with_tasks_cannot_be_deleted(self) -> None:
        created = self.controller.create_category("Reading")
        category = created.payload
        self.controller.create_task("Read a book", category.id)

        result = self.controller.delete_category(category.id)
        self.assertFalse(result.ok)
        self.assertIsNotNone(self.controller.get_category(category.id))

    def test_empty_custom_list_can_be_deleted(self) -> None:
        category = self.controller.create_category("Temporary").payload
        self.assertTrue(self.controller.delete_category(category.id).ok)
        self.assertIsNone(self.controller.get_category(category.id))

    def test_rename_list(self) -> None:
        category = self.controller.create_category("Reading").payload
        self.assertTrue(self.controller.rename_category(category.id, "Books").ok)
        self.assertEqual(self.controller.get_category(category.id).name, "Books")


if __name__ == "__main__":
    unittest.main()
