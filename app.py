"""Focus — a minimalist Streamlit task manager.

Run with::

    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from config import settings
from config.settings import SessionKeys
from controllers.app_controller import AppController
from ui import dashboard, sidebar, task_details, theme


# --------------------------------------------------------------------------- #
# Session bootstrap
# --------------------------------------------------------------------------- #


def _get_controller() -> AppController:
    """Create the controller once per browser session."""

    if SessionKeys.CONTROLLER not in st.session_state:
        st.session_state[SessionKeys.CONTROLLER] = AppController()
    return st.session_state[SessionKeys.CONTROLLER]


def _ensure_view() -> None:
    """Make sure a valid view is selected."""

    if SessionKeys.VIEW not in st.session_state:
        st.session_state[SessionKeys.VIEW] = settings.VIEW_MY_DAY


def _show_startup_warnings(controller: AppController) -> None:
    """Surface storage warnings exactly once per session."""

    if st.session_state.get(SessionKeys.STARTUP_WARNINGS_SHOWN):
        return

    for warning in controller.startup_warnings():
        theme.push_flash("warning", warning)

    limit = controller.limit_info()
    if limit["over_limit"]:
        theme.push_flash(
            "warning",
            f"Your saved data has {limit['active']} active tasks, which is above "
            f"the limit of {limit['maximum']}. New tasks are blocked until you "
            "complete or delete some.",
        )

    st.session_state[SessionKeys.STARTUP_WARNINGS_SHOWN] = True


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def main() -> None:
    """Configure the page and render the active view."""

    theme.configure_page()
    theme.apply_theme()

    try:
        controller = _get_controller()
    except Exception as exc:  # pragma: no cover - startup failure path
        st.error(
            "The workspace could not be opened. Check that the data folder is "
            "writable, then reload the page."
        )
        with st.expander("Technical details"):
            st.exception(exc)
        st.stop()
        return

    # Pick up changes made by another tab before rendering.
    controller.refresh()
    _ensure_view()
    _show_startup_warnings(controller)

    theme.render_flashes()
    sidebar.render_sidebar(controller)

    view = st.session_state.get(SessionKeys.VIEW, settings.VIEW_MY_DAY)
    dashboard.render_dashboard(controller, view)

    details_id = st.session_state.get(SessionKeys.DETAILS_TASK_ID)
    if details_id:
        task_details.open_details(controller, details_id)


if __name__ == "__main__":
    main()
