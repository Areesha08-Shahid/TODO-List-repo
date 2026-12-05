"""Task card rendering and row-level actions."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from config.settings import SessionKeys
from controllers.app_controller import AppController
from models.task import Task
from ui import components, theme
from utils.helpers import escape


def _checkbox_callback(
    controller: AppController, task_id: str, previous_value: bool
) -> None:
    """Toggle completion and restore the checkbox when the limit blocks it."""

    result = controller.toggle_complete(task_id)
    if not result.ok:
        st.session_state[f"done_{task_id}"] = previous_value
        theme.push_flash("warning", result.message)


def forget_task_widgets(task_id: str) -> None:
    """Remove per-task widget state after deletion."""

    prefixes = (
        "done_",
        "det_title_",
        "det_myday_",
        "det_due_",
        "det_time_",
        "det_notes_",
        "det_remind_",
        "new_sub_",
        "add_sub_form_",
    )
    for prefix in prefixes:
        st.session_state.pop(f"{prefix}{task_id}", None)

    # Subtask widgets embed both the task id and the subtask id.
    for key in list(st.session_state.keys()):
        if task_id in key and key.startswith(("det_sub_", "subdel_", "sub_done_")):
            st.session_state.pop(key, None)


def render_task_card(
    controller: AppController,
    task: Task,
    now: datetime | None = None,
    *,
    show_category: bool = True,
) -> None:
    """Render one white task card with completion, metadata and actions."""

    now = now or datetime.now()
    checkbox_key = f"done_{task.id}"

    with st.container(border=True, key=f"card_{task.id}"):
        check_col, body_col, menu_col = st.columns(
            [0.065, 0.855, 0.08], vertical_alignment="center"
        )

        with check_col:
            st.checkbox(
                "Mark complete",
                value=task.completed,
                key=checkbox_key,
                label_visibility="collapsed",
                on_change=_checkbox_callback,
                args=(controller, task.id, task.completed),
            )

        with body_col:
            title_class = "task-title done" if task.completed else "task-title"
            chips: list[str] = []

            if show_category:
                chips.append(
                    components.chip(
                        controller.category_name(task),
                        dot_color=controller.category_color(task),
                    )
                )

            if task.completed:
                chips.append(components.chip("Completed"))
            else:
                chips.append(
                    components.chip(
                        controller.reminder_label(task, now),
                        variant=controller.reminder_variant(task, now),
                    )
                )

            done_subtasks, total_subtasks = task.subtask_progress
            if total_subtasks:
                chips.append(
                    components.chip(f"✓ {done_subtasks}/{total_subtasks}")
                )
            if task.notes:
                chips.append(components.chip("Notes"))
            if task.is_my_day:
                chips.append(components.chip("My Day", variant="accent"))

            st.markdown(
                f'<div class="{title_class}">{escape(task.title)}</div>'
                f'<div class="task-meta">{"".join(chips)}</div>',
                unsafe_allow_html=True,
            )

        with menu_col:
            with st.popover("⋯", help="Task actions"):
                if st.button("Open details", key=f"open_{task.id}", width="stretch"):
                    st.session_state[SessionKeys.DETAILS_TASK_ID] = task.id
                    st.rerun()

                my_day_label = (
                    "Remove from My Day" if task.is_my_day else "Add to My Day"
                )
                if st.button(my_day_label, key=f"myday_{task.id}", width="stretch"):
                    result = controller.set_my_day(task.id, not task.is_my_day)
                    if not result.ok:
                        theme.push_flash(result.level, result.message)
                    st.rerun()

                st.markdown('<div class="menu-sep"></div>', unsafe_allow_html=True)

                if st.session_state.get(SessionKeys.CONFIRM_DELETE) == task.id:
                    st.caption("Delete this task? This cannot be undone.")
                    confirm_col, cancel_col = st.columns(2)
                    with confirm_col:
                        if st.button(
                            "Delete",
                            key=f"confirm_del_{task.id}",
                            type="primary",
                            width="stretch",
                        ):
                            result = controller.delete_task(task.id)
                            forget_task_widgets(task.id)
                            st.session_state[SessionKeys.CONFIRM_DELETE] = None
                            theme.push_flash(
                                "success" if result.ok else result.level,
                                result.message,
                            )
                            st.rerun()
                    with cancel_col:
                        if st.button(
                            "Cancel", key=f"cancel_del_{task.id}", width="stretch"
                        ):
                            st.session_state[SessionKeys.CONFIRM_DELETE] = None
                            st.rerun()
                else:
                    if st.button("Delete", key=f"del_{task.id}", width="stretch"):
                        st.session_state[SessionKeys.CONFIRM_DELETE] = task.id
                        st.rerun()
