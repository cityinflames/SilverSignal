"""URL-backed, validated Wealth Builder inputs. No user accounts or database writes."""
from datetime import date
from math import isfinite
import streamlit as st


def raw(name, default=""):
    return st.query_params.get("wb_" + name, default)


def choice(name, options, default):
    value = raw(name, default)
    return value if value in options else default


def number(name, default, minimum, maximum, integer=False):
    try:
        value = float(raw(name, str(default)))
        if not isfinite(value) or not minimum <= value <= maximum:
            return default
        if integer:
            return int(value) if value.is_integer() else default
        return value
    except (ValueError, TypeError, OverflowError):
        return default


def date_value(name, default):
    try:
        return date.fromisoformat(raw(name, default.isoformat()))
    except (ValueError, TypeError):
        return default


def widget_default(key, value):
    # Keep constructor defaults stable while a widget is alive. Rehydrate from
    # the URL on a fresh browser session or after Streamlit removes hidden widgets.
    cache_key = "_wb_default_" + key
    if key not in st.session_state or cache_key not in st.session_state:
        st.session_state[cache_key] = value
    return st.session_state[cache_key]


def save(**values):
    # Preserve unrelated market/workspace parameters, including repeated keys.
    current = {k: st.query_params.get_all(k) for k in st.query_params}
    updated = dict(current)
    for key, value in values.items():
        updated["wb_" + key] = [str(value)]
    if current != updated:
        st.query_params.from_dict(updated)


def share_summary(text, filename):
    with st.expander("Copy / share comparison summary"):
        st.caption("Use the copy icon on the text below, or download it. The browser address also contains your saved inputs, including amounts; share it only if you want others to see those inputs.")
        st.code(text, language=None, wrap_lines=True)
        st.download_button("Download text summary", text, filename, "text/plain")
