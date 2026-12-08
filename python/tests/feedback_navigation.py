# SPDX-License-Identifier: GPL-3.0-only
"""Weekday, aligned date fields and native BASIC command regressions."""

from extended_navigation import extended_navigation


def feedback_navigation() -> dict[str, tuple[str, ...]]:
    base = ("UP", "EXE", "F6", "F2")
    prog = extended_navigation()["prog-menu"]
    start = (*base, "1", "2", "EXE", "7", "EXE", "2", "0", "2", "6", "EXE")
    result = {
        "date-base": base,
        "date-entry-month": (*base, "1"),
        "date-entry-day": (*base, "1", "2", "EXE"),
        "date-entry-year": (*base, "1", "2", "EXE", "3", "1", "EXE"),
        "date-difference": (*start, "1", "2", "EXE", "8", "EXE", "2", "0", "2", "6", "EXE", "F1"),
        "date-plus": (*start, "DOWN", "3", "EXE", "F2"),
        "date-minus": (*start, "DOWN", "3", "EXE", "F3"),
        "date-leap": (*base, "2", "EXE", "2", "9", "EXE", "2", "0", "2", "4", "EXE"),
        "prog-com2": (*prog, "F1", "F6"),
        "prog-com3": (*prog, "F1", "F6", "F6"),
        "prog-clr": (*prog, "F6", "F1"),
        "prog-disp": (*prog, "F6", "F2"),
        "prog-io": (*prog, "F6", "F4"),
    }
    for day in range(7, 14):
        entry = ("1", "2", "EXE", *str(day), "EXE", "2", "0", "2", "6", "EXE")
        result[f"date-d1-{day:02d}"] = (*base, *entry)
        result[f"date-d1-{day:02d}-selected"] = (*base, *entry, "UP")
        result[f"date-d2-{day:02d}"] = (*base, "DOWN", *entry)
        result[f"date-d2-{day:02d}-selected"] = (*base, "DOWN", *entry, "UP")
    for i, label in enumerate(("if", "then", "else", "ifend"), 1):
        result[f"token-{label}"] = (*prog, "F1", f"F{i}")
    return result
