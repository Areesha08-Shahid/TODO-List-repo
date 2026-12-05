"""JSON storage and repository tests, including corruption recovery."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from models.category import Category
from models.task import Task
from repositories.category_repository import CategoryRepository
from repositories.json_store import JsonStore
from repositories.task_repository import TaskRepository


def make_task(task_id: str = "tsk_1") -> Task:
    return Task(
        id=task_id,
        title="Test task",
        category_id="cat_personal",
        created_at="2026-05-10T09:00:00",
        updated_at="2026-05-10T09:00:00",
    )


class JsonStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.path = Path(self._temp.name) / "nested" / "app_data.json"
        self.store = JsonStore(self.path)

    def test_missing_file_returns_empty_document(self) -> None:
        self.assertEqual(self.store.read(), {})

    def test_write_creates_parent_directory_and_round_trips(self) -> None:
        self.store.write({"hello": "world"})
        self.assertTrue(self.path.exists())
        self.assertEqual(self.store.read(), {"hello": "world"})

    def test_previous_version_is_backed_up(self) -> None:
        self.store.write({"version": 1})
        self.store.write({"version": 2})
        backup = json.loads(self.store.backup_path.read_text(encoding="utf-8"))
        self.assertEqual(backup, {"version": 1})

    def test_corrupt_file_is_quarantined(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("{ this is not json", encoding="utf-8")

        result = self.store.read()

        self.assertEqual(result, {})
        corrupt_files = list(self.path.parent.glob("app_data.corrupt.*.json"))
        self.assertEqual(len(corrupt_files), 1)
        self.assertTrue(any("could not be read" in warning for warning in self.store.warnings))

    def test_corrupt_file_recovers_backup(self) -> None:
        self.store.write({"version": 1})
        self.store.write({"version": 2})
        self.path.write_text("{ broken", encoding="utf-8")

        result = self.store.read()

        self.assertEqual(result, {"version": 1})
        self.assertTrue(any("backup was restored" in warning for warning in self.store.warnings))

    def test_missing_main_file_recovers_backup(self) -> None:
        self.store.write({"version": 1})
        self.store.write({"version": 2})
        self.path.unlink()

        self.assertEqual(self.store.read(), {"version": 1})


class RepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.path = Path(self._temp.name) / "app_data.json"
        self.store = JsonStore(self.path)
        self.tasks = TaskRepository(self.store)
        self.categories = CategoryRepository(self.store)

    def test_task_save_preserves_categories(self) -> None:
        category = Category(id="cat_work", name="Work", color="#7C5CFF")
        self.categories.save([category])
        self.tasks.save([make_task()])

        document = self.store.read()
        self.assertEqual(len(document["tasks"]), 1)
        self.assertEqual(document["categories"][0]["id"], "cat_work")
        self.assertEqual(document["schema_version"], 1)

    def test_category_save_preserves_tasks(self) -> None:
        self.tasks.save([make_task()])
        self.categories.save([Category(id="cat_work", name="Work")])

        document = self.store.read()
        self.assertEqual(len(document["tasks"]), 1)
        self.assertEqual(len(document["categories"]), 1)

    def test_load_round_trip(self) -> None:
        self.tasks.save([make_task("tsk_a"), make_task("tsk_b")])
        loaded = self.tasks.load()
        self.assertEqual({task.id for task in loaded}, {"tsk_a", "tsk_b"})

    def test_invalid_records_are_skipped_and_reported(self) -> None:
        self.path.write_text(
            json.dumps(
                {
                    "tasks": [
                        make_task().to_dict(),
                        {"title": None},
                        "not-an-object",
                    ]
                }
            ),
            encoding="utf-8",
        )
        loaded = self.tasks.load()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(len(self.tasks.warnings), 2)

    def test_tasks_section_must_be_a_list(self) -> None:
        self.path.write_text(json.dumps({"tasks": {"bad": True}}), encoding="utf-8")
        with self.assertRaises(Exception):
            self.tasks.load()


if __name__ == "__main__":
    unittest.main()
