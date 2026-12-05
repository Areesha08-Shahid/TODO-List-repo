"""Task details dialog (drawer-inspired modal)."""

from __future__ import annotations

from datetime import date, time

import streamlit as st

from config import settings
from config.settings import SessionKeys
from controllers.app_controller import ActionResult, AppController
from ui import components, theme
from ui.task_card import forget_task_widgets
from utils.helpers import escape, parse_date, parse_time


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #


def _report(result: ActionResult) -> None:
    """Show immediate feedback inside the dialog."""

    if result.ok:
        if result.message:
            st.toast(result.message, icon="✅")
    else:
        st.warning(result.message)


def _on_dismiss() -> None:
    """Forget the open task when the dialog is closed with Esc or the X."""

    st.session_state[SessionKeys.DETAILS_TASK_ID] = None


def _clear_details(task_id: str) -> None:
    """Remove dialog widget state for a task."""

    for prefix in (
        "det_title_",
        "det_myday_",
        "det_due_",
        "det_time_",
        "det_notes_",
        "det_remind_",
        "new_sub_",
    ):
        st.session_state.pop(f"{prefix}{task_id}", None)
    st.session_state.pop(f"add_sub_form_{task_id}", None)


# --------------------------------------------------------------------------- #
# Widget callbacks
# --------------------------------------------------------------------------- #


def _save_title(controller: AppController, task_id: str) -> None:
    key = f"det_title_{task_id}"
    value = st.session_state.get(key, "")
    result = controller.update_task(task_id, title=value)
    if not result.ok:
        task = controller.get_task(task_id)
        st.session_state[key] = task.title if task else ""
        st.warning(result.message)


def _save_my_day(controller: AppController, task_id: str) -> None:
    key = f"det_myday_{task_id}"
    value = bool(st.session_state.get(key))
    result = controller.set_my_day(task_id, value)
    if not result.ok:
        task = controller.get_task(task_id)
        st.session_state[key] = task.is_my_day if task else False
        st.warning(result.message)


def _save_reminder(controller: AppController, task_id: str) -> None:
    key = f"det_remind_{task_id}"
    value = bool(st.session_state.get(key))
    result = controller.update_task(task_id, reminder_enabled=value)
    if not result.ok:
        st.warning(result.message)


def _save_due(controller: AppController, task_id: str) -> None:
    key = f"det_due_{task_id}"
    value = st.session_state.get(key)
    result = controller.set_due_date(task_id, value if isinstance(value, date) else None)
    if not result.ok:
        task = controller.get_task(task_id)
        st.session_state[key] = parse_date(task.due_date) if task else None
        st.warning(result.message)


def _save_time(controller: AppController, task_id: str) -> None:
    key = f"det_time_{task_id}"
    value = st.session_state.get(key)
    result = controller.set_due_time(task_id, value if isinstance(value, time) else None)
    if not result.ok:
        task = controller.get_task(task_id)
        st.session_state[key] = parse_time(task.due_time) if task else None
        st.warning(result.message)


def _toggle_subtask(
    controller: AppController, task_id: str, subtask_id: str, previous: bool
) -> None:
    key = f"det_sub_{task_id}_{subtask_id}"
    result = controller.toggle_subtask(task_id, subtask_id)
    if not result.ok:
        st.session_state[key] = previous
        st.warning(result.message)


# --------------------------------------------------------------------------- #
# Dialog
# --------------------------------------------------------------------------- #


@st.dialog("Task details", width="large", on_dismiss=_on_dismiss)
def _task_dialog(controller: AppController, task_id: str) -> None:
    task = controller.get_task(task_id)
    if task is None:
        st.warning("This task no longer exists.")
        if st.button("Close"):
            st.session_state[SessionKeys.DETAILS_TASK_ID] = None
            st.rerun()
        return

    # ---- header metadata ------------------------------------------------
    meta = [
        components.chip(
            controller.category_name(task),
            dot_color=controller.category_color(task),
        ),
        components.chip("Completed" if task.completed else "Active"),
    ]
    if task.is_my_day:
        meta.append(components.chip("My Day", variant="accent"))
    st.markdown(f'<div class="task-meta">{"".join(meta)}</div>', unsafe_allow_html=True)

    # ---- title ----------------------------------------------------------
    st.text_input(
        "Task title",
        value=task.title,
        key=f"det_title_{task.id}",
        on_change=_save_title,
        args=(controller, task.id),
        label_visibility="collapsed",
        max_chars=settings.MAX_TITLE_LENGTH,
    )

    # ---- toggles --------------------------------------------------------
    toggle_col, reminder_col = st.columns(2)
    with toggle_col:
        st.toggle(
            "My Day",
            value=task.is_my_day,
            key=f"det_myday_{task.id}",
            on_change=_save_my_day,
            args=(controller, task.id),
        )
    with reminder_col:
        st.toggle(
            "Reminder",
            value=task.reminder_enabled,
            key=f"det_remind_{task.id}",
            on_change=_save_reminder,
            args=(controller, task.id),
            help="Show this task in the due-soon banner.",
        )

    # ---- due date / time ------------------------------------------------
    st.markdown('<div class="detail-label">Due date</div>', unsafe_allow_html=True)
    st.date_input(
        "Due date",
        value=parse_date(task.due_date),
        key=f"det_due_{task.id}",
        format="MM/DD/YYYY",
        on_change=_save_due,
        args=(controller, task.id),
        label_visibility="collapsed",
    )

    if task.due_date:
        time_col, clear_col = st.columns([0.68, 0.32], vertical_alignment="center")
        with time_col:
            st.time_input(
                "Due time",
                value=parse_time(task.due_time),
                key=f"det_time_{task.id}",
                step=900,
                format="12h",
                on_change=_save_time,
                args=(controller, task.id),
                label_visibility="collapsed",
            )
        with clear_col:
            if task.due_time and st.button(
                "Clear time", key=f"clear_time_{task.id}", width="stretch"
            ):
                result = controller.set_due_time(task.id, None)
                st.session_state.pop(f"det_time_{task.id}", None)
                _report(result)
                st.rerun()

        if st.button("Remove due date", key=f"clear_due_{task.id}"):
            result = controller.set_due_date(task.id, None)
            st.session_state.pop(f"det_due_{task.id}", None)
            st.session_state.pop(f"det_time_{task.id}", None)
            _report(result)
            st.rerun()
    else:
        st.caption("Optional. Add a date to schedule this task.")

    # ---- subtasks -------------------------------------------------------
    done_subtasks, total_subtasks = task.subtask_progress
    st.markdown(
        f'<div class="detail-label">Subtasks · {done_subtasks}/{total_subtasks}</div>',
        unsafe_allow_html=True,
    )

    if not task.subtasks:
        st.caption("No subtasks yet.")

    for subtask in task.subtasks:
        check_col, text_col, delete_col = st.columns(
            [0.08, 0.82, 0.1], vertical_alignment="center"
        )
        with check_col:
            st.checkbox(
                "Subtask done",
                value=subtask.completed,
                key=f"det_sub_{task.id}_{subtask.id}",
                on_change=_toggle_subtask,
                args=(controller, task.id, subtask.id, subtask.completed),
                label_visibility="collapsed",
            )
        with text_col:
            css_class = "subtask done" if subtask.completed else "subtask"
            st.markdown(
                f'<div class="{css_class}">{escape(subtask.title)}</div>',
                unsafe_allow_html=True,
            )
        with delete_col:
            if st.button(
                "✕", key=f"subdel_{task.id}_{subtask.id}", help="Delete subtask"
            ):
                result = controller.delete_subtask(task.id, subtask.id)
                st.session_state.pop(f"det_sub_{task.id}_{subtask.id}", None)
                _report(result)
                st.rerun()

    with st.form(
        key=f"add_sub_form_{task.id}", clear_on_submit=True, border=False
    ):
        input_col, add_col = st.columns([0.8, 0.2], vertical_alignment="bottom")
        with input_col:
            new_title = st.text_input(
                "New subtask",
                placeholder="Add a subtask…",
                key=f"new_sub_{task.id}",
                label_visibility="collapsed",
                max_chars=settings.MAX_SUBTASK_TITLE_LENGTH,
            )
        with add_col:
            added = st.form_submit_button("Add", width="stretch")
        if added:
            result = controller.add_subtask(task.id, new_title)
            _report(result)

    # ---- notes ----------------------------------------------------------
    st.markdown('<div class="detail-label">Notes</div>', unsafe_allow_html=True)
    notes = st.text_area(
        "Notes",
        value=task.notes,
        key=f"det_notes_{task.id}",
        height=130,
        placeholder="Add details, links or context…",
        label_visibility="collapsed",
        max_chars=settings.MAX_NOTES_LENGTH,
    )
    if st.button("Save notes", key=f"save_notes_{task.id}", width="stretch"):
        _report(controller.update_notes(task.id, notes))

    # ---- delete ---------------------------------------------------------
    st.markdown('<div class="menu-sep"></div>', unsafe_allow_html=True)
    if st.session_state.get(SessionKeys.CONFIRM_DELETE) == task.id:
        st.warning("Delete this task permanently? This cannot be undone.")
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            if st.button(
                "Delete permanently",
                key=f"detail_confirm_delete_{task.id}",
                type="primary",
                width="stretch",
            ):
                result = controller.delete_task(task.id)
                forget_task_widgets(task.id)
                _clear_details(task.id)
                st.session_state[SessionKeys.DETAILS_TASK_ID] = None
                st.session_state[SessionKeys.CONFIRM_DELETE] = None
                theme.push_flash(
                    "success" if result.ok else result.level, result.message
                )
                st.rerun()
        with cancel_col:
            if st.button(
                "Cancel", key=f"detail_cancel_delete_{task.id}", width="stretch"
            ):
                st.session_state[SessionKeys.CONFIRM_DELETE] = None
                st.rerun()
    else:
        if st.button(
            "Delete task", key=f"detail_delete_{task.id}", width="stretch"
        ):
            st.session_state[SessionKeys.CONFIRM_DELETE] = task.id
            st.rerun()

    st.markdown(
        '<div class="detail-note">Changes are saved as you edit. '
        "Notes are saved with the button above.</div>",
        unsafe_allow_html=True,
    )

    if st.button("Done", key=f"detail_close_{task.id}", width="stretch"):
        st.session_state[SessionKeys.DETAILS_TASK_ID] = None
        st.rerun()


def open_details(controller: AppController, task_id: str) -> None:
    """Open the task details dialog for ``task_id``."""

    _task_dialog(controller, task_id)
