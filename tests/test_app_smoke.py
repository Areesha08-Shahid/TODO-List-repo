"""Streamlit startup and UI-flow smoke tests using the official AppTest harness.

The data directory is redirected to a temporary folder before the app runs,
so the real workspace data is never touched.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from config import settings

_TEMP_DIR = tempfile.TemporaryDirectory()
settings.DATA_DIR = Path(_TEMP_DIR.name)
settings.DATA_FILE = settings.DATA_DIR / "app_data.json"
settings.BACKUP_FILE = settings.DATA_DIR / "app_data.json.bak"

from streamlit.testing.v1 import AppTest  # noqa: E402  (after path override)

from controllers.app_controller import AppController  # noqa: E402

APP_PATH = str(Path(__file__).resolve().parent.parent / "app.py")


def tearDownModule() -> None:
    _TEMP_DIR.cleanup()


class AppTestCase(unittest.TestCase):
    """Give every test an isolated JSON file and a fresh app session."""

    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        settings.DATA_DIR = Path(self._temp.name)
        settings.DATA_FILE = settings.DATA_DIR / "app_data.json"
        settings.BACKUP_FILE = settings.DATA_DIR / "app_data.json.bak"

    def start_app(self) -> AppTest:
        app = AppTest.from_file(APP_PATH, default_timeout=60)
        app.run()
        self.assertEqual(list(app.exception), [])
        return app

    def controller(self) -> AppController:
        return AppController(data_file=settings.DATA_FILE)


class AppStartupTests(AppTestCase):
    def test_app_renders_without_exceptions(self) -> None:
        app = self.start_app()
        self.assertTrue(app.sidebar)
        self.assertTrue(any("My Day" in button.label for button in app.sidebar.button))
        self.assertTrue(any("Personal" in button.label for button in app.sidebar.button))

    def test_sidebar_shows_the_active_limit(self) -> None:
        app = self.start_app()
        rendered = " ".join(str(element.value) for element in app.sidebar.markdown)
        self.assertIn("Capacity", rendered)

    def test_dashboard_renders_existing_cards(self) -> None:
        self.controller().create_task("Seeded task", "cat_personal", is_my_day=True)
        app = self.start_app()
        rendered = " ".join(str(element.value) for element in app.markdown)
        self.assertIn("Seeded task", rendered)


class QuickAddTests(AppTestCase):
    def test_quick_add_creates_exactly_one_task(self) -> None:
        app = self.start_app()

        app.text_input(key="qa_title_0").set_value("From the UI")
        app.button(key="FormSubmitter:quick_add_form_0-Add").click()
        app.run()
        self.assertEqual(list(app.exception), [])

        self.assertEqual(len(self.controller().task_manager.all_tasks()), 1)

        # Extra reruns must never re-submit the same form.
        app.run()
        app.run()
        self.assertEqual(len(self.controller().task_manager.all_tasks()), 1)

    def test_second_task_uses_a_fresh_nonce(self) -> None:
        app = self.start_app()

        app.text_input(key="qa_title_0").set_value("First")
        app.button(key="FormSubmitter:quick_add_form_0-Add").click()
        app.run()

        self.assertIn("qa_title_1", [element.key for element in app.text_input])
        app.text_input(key="qa_title_1").set_value("Second")
        app.button(key="FormSubmitter:quick_add_form_1-Add").click()
        app.run()

        titles = [task.title for task in self.controller().task_manager.all_tasks()]
        self.assertEqual(sorted(titles), ["First", "Second"])

    def test_eleventh_task_is_blocked_in_the_ui(self) -> None:
        controller = self.controller()
        for index in range(10):
            self.assertTrue(
                controller.create_task(f"Task {index}", "cat_personal").ok
            )

        app = self.start_app()
        app.text_input(key="qa_title_0").set_value("Should be blocked")
        app.button(key="FormSubmitter:quick_add_form_0-Add").click()
        app.run()
        app.run()  # flashes render on the following run

        self.assertEqual(list(app.exception), [])
        self.assertEqual(len(self.controller().task_manager.all_tasks()), 10)
        warnings = " ".join(str(element.value) for element in app.warning)
        self.assertIn("10", warnings)
        self.assertIn("maximum", warnings)


class ListManagementTests(AppTestCase):
    def test_deleting_the_selected_list_does_not_crash(self) -> None:
        category = self.controller().create_category("Temporary").payload

        app = self.start_app()
        app.selectbox(key="manage_list_select").set_value(category.id).run()
        app.button(key=f"delete_btn_{category.id}").click().run()

        self.assertEqual(list(app.exception), [])
        self.assertIsNone(self.controller().get_category(category.id))

    def test_create_list_from_sidebar(self) -> None:
        app = self.start_app()

        app.text_input(key="new_list_name").set_value("Reading")
        app.button(key="FormSubmitter:create_list_form-Create list").click()
        app.run()

        names = [category.name for category in self.controller().category_options()]
        self.assertIn("Reading", names)


class DetailsAndNavigationTests(AppTestCase):
    def test_open_details_edit_title_and_add_subtask(self) -> None:
        task = self.controller().create_task("Detail task", "cat_work").payload

        app = self.start_app()
        app.button(key="nav_all").click().run()
        app.button(key=f"open_{task.id}").click().run()

        self.assertEqual(list(app.exception), [])
        app.text_input(key=f"det_title_{task.id}").set_value("Renamed").run()
        app.text_input(key=f"new_sub_{task.id}").set_value("Check the details")
        app.button(key=f"FormSubmitter:add_sub_form_{task.id}-Add").click().run()

        self.assertEqual(list(app.exception), [])
        stored = self.controller().get_task(task.id)
        self.assertEqual(stored.title, "Renamed")
        self.assertEqual([subtask.title for subtask in stored.subtasks], ["Check the details"])

    def test_search_switches_to_results(self) -> None:
        controller = self.controller()
        controller.create_task("Groceries run", "cat_grocery")
        controller.create_task("Work report", "cat_work")

        app = self.start_app()
        app.text_input(key="sidebar_search").set_value("groceries").run()

        self.assertEqual(app.session_state["view"], "search")
        rendered = " ".join(str(element.value) for element in app.markdown)
        self.assertIn("Groceries run", rendered)
        self.assertNotIn("Work report", rendered)


if __name__ == "__main__":
    unittest.main()
