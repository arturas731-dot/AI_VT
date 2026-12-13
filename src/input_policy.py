"""Shared safety policies for keyboard and mouse input."""

ALLOWED_MOUSE_BUTTONS = {
    "left",
    "right",
    "middle"
}

ALLOWED_KEYS = {
    "enter",
    "esc",
    "tab",
    "backspace",
    "delete",
    "space",
    "up",
    "down",
    "left",
    "right",
    "home",
    "end",
    "pageup",
    "pagedown",
    "insert",
    *{f"f{i}" for i in range(1, 13)}
}