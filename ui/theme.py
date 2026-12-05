"""Theme, page configuration and flash messaging."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from config import settings
from config.settings import SessionKeys


@st.cache_data(show_spinner=False)
def _read_stylesheet(path: str) -> str:
    """Read and cache the CSS file content."""

    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""


def configure_page() -> None:
    """Configure the Streamlit page. Must be the first Streamlit call."""

    st.set_page_config(
        page_title=f"{settings.APP_NAME} · Tasks",
        page_icon="✅",
        layout="wide",
        initial_sidebar_state="expanded",
    )


def apply_theme() -> None:
    """Inject the custom stylesheet into the page."""

    css = _read_stylesheet(str(settings.STYLES_FILE))
    if not css:
        st.warning("The stylesheet could not be loaded. The app will look unstyled.")
        return
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# --------------------------------------------------------------------------- #
# Flash messages
# --------------------------------------------------------------------------- #


def push_flash(level: str, message: str) -> None:
    """Queue a message to display on the next script run."""

    if not message:
        return
    queue = st.session_state.setdefault(SessionKeys.FLASH, [])
    queue.append((level, message))


def render_flashes() -> None:
    """Show queued messages exactly once."""

    queued = list(st.session_state.pop(SessionKeys.FLASH, []))
    for level, message in queued:
        if not message:
            continue
        if level == "success":
            st.toast(message, icon="✅")
        elif level == "error":
            st.error(message)
        elif level == "warning":
            st.warning(message)
        else:
            st.toast(message, icon="ℹ️")
