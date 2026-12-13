# SPDX-License-Identifier: GPL-3.0-only
"""Audited application dialog and spreadsheet coverage scenarios."""


def coverage_navigation() -> dict[str, tuple[str, ...]]:
    sheet = ("UP", "UP", "UP", "EXE")
    eact = ("UP", "UP", "UP", "LEFT", "EXE")
    eact_editor = (*eact, "F1", "F2", "1", "EXE")
    program = ("UP", "LEFT", "EXE")
    link = ("LEFT", "LEFT", "EXE")
    reset = ("EXE", "F5")
    sequence = (*sheet, "F2", "F5")
    graph = (*sheet, "F6", "F1", "F6")
    graph_type = (*graph, "DOWN")
    statistics = (*sheet, "F6", "F2", "F6")
    store = (*sheet, "F6", "F3")
    recall = (*sheet, "F6", "F4")
    jump = (*sheet, "F2", "F4")
    sheet_list = (*sheet, "F1", "F2")
    program_created = (*program, "F3", "1", "EXE", "2", "+", "3", "EXIT")
    link_select = (*link, "F1", "F1", "F1")
    reset_next = (*reset, "F6")
    recur = ("UP", "UP", "EXE")
    recur_formula = (*recur, "1", "EXE", "UP")
    graph_app = ("UP", "UP", "LEFT", "LEFT", "LEFT", "EXE")
    picture = (*graph_app, "XTT", "SQUARE", "EXE", "F6", "OPTN", "F1")
    picture_store = (*picture, "F1")
    picture_recall = (*picture, "F2")
    picture_other_graph = (
        *picture_store,
        "1",
        "EXE",
        "EXIT",
        "UP",
        "F1",
        "DOWN",
        "1",
        "EXE",
        "F6",
    )
    background = ("UP", "EXE", "F2", "SHIFT", "MENU", "DOWN", "DOWN", "DOWN", "F2")
    program_delete_all = (*program_created, "F5")
    memory_copy_name = ("LEFT", "EXE", "F1", "DOWN", "F1", "F2", "1", "EXE")
    sheet_clear = (*sheet, "1", "EXE", "UP", "F3", "F3")
    table_app = ("UP", "UP", "LEFT", "EXE")
    dynamic_app = ("UP", "UP", "LEFT", "LEFT", "EXE")
    stat_app = ("UP", "UP", "UP", "LEFT", "LEFT", "EXE")
    stat_switch = (*stat_app, "F1", "F4")
    solve_graph = (*graph_app, "XTT", "SQUARE", "EXE", "F6", "F5")
    conic = ("UP", "LEFT", "LEFT", "LEFT", "EXE")
    integral = (*solve_graph, "F6", "F3")
    parabola = (*conic, "EXE", "1", "EXE", "F6", "F5")
    circle = (
        *conic,
        *("DOWN",) * 4,
        "EXE",
        "0",
        "EXE",
        "0",
        "EXE",
        "2",
        "EXE",
        "F6",
        "F5",
        "F5",
    )
    ellipse = (*conic, *("DOWN",) * 6, "EXE", "2", "EXE", "1", "EXE", "F6", "F5", "F5")
    hyperbola = (*conic, *("DOWN",) * 7, "EXE", "2", "EXE", "1", "EXE", "F6", "F5")
    result: dict[str, tuple[str, ...]] = {
        "graph-integral-lower": integral,
        "graph-integral-lower-input": (*integral, "1"),
        "graph-integral-upper": (*integral, "1", "EXE"),
        "graph-integral-upper-input": (*integral, "1", "EXE", "2"),
        "graph-integral-result": (*integral, "1", "EXE", "2", "EXE"),
        "graph-integral-result-negative": (*integral, "NEG", "2", "EXE", "1", "EXE"),
        "graph-integral-result-decimal": (
            *integral,
            "0",
            ".",
            "5",
            "EXE",
            "1",
            ".",
            "2",
            "5",
            "EXE",
        ),
        "conic-focus": (*parabola, "F1"),
        "conic-symmetry": (*parabola, "F2"),
        "conic-directrix": (*parabola, "F3"),
        "conic-vertex": (*parabola, "F4"),
        "conic-length": (*parabola, "F5"),
        "conic-x-intercept": (*parabola, "F6", "F1"),
        "conic-y-intercept": (*parabola, "F6", "F2"),
        "conic-eccentricity": (*parabola, "F6", "F3"),
        "conic-circle-center": (*circle, "F1"),
        "conic-circle-radius": (*circle, "F2"),
        "conic-circle-x-intercept": (*circle, "F3"),
        "conic-circle-y-intercept": (*circle, "F4"),
        "conic-ellipse-focus": (*ellipse, "F1"),
        "conic-ellipse-vertex": (*ellipse, "F4"),
        "conic-ellipse-center": (*ellipse, "F5"),
        "conic-ellipse-eccentricity": (*ellipse, "F6", "F1"),
        "conic-hyperbola-focus": (*hyperbola, "F1"),
        "conic-hyperbola-vertex": (*hyperbola, "F4"),
        "conic-hyperbola-center": (*hyperbola, "F6", "F1"),
        "conic-hyperbola-eccentricity": (*hyperbola, "F6", "F2"),
        "graph-solve-root-label": (*solve_graph, "F1"),
        "graph-solve-no-maximum": (*solve_graph, "F2"),
        "graph-solve-min-label": (*solve_graph, "F3"),
        "graph-solve-intercept-label": (*solve_graph, "F4"),
        "graph-solve-no-intersection": (*solve_graph, "F5"),
        "graph-solve-more": (*solve_graph, "F6"),
        "graph-solve-max-label": (*graph_app, "NEG", "XTT", "SQUARE", "EXE", "F6", "F5", "F2"),
        "graph-solve-intersection-label": (
            *graph_app,
            "XTT",
            "SQUARE",
            "EXE",
            "XTT",
            "EXE",
            "F6",
            "F5",
            "F5",
        ),
        "graph-solve-y-label": (*solve_graph, "F6", "F1", "1", "EXE"),
        "graph-solve-x-label": (*solve_graph, "F6", "F2", "1", "EXE"),
        "stat-list-subname": stat_app,
        "stat-list-subname-selected": (*stat_app, "UP"),
        "stat-list-subname-next": (*stat_app, "UP", "RIGHT"),
        "stat-list-subname-data": (*stat_app, "1", "EXE"),
        "graph-parametric": (*graph_app, "F3", "F3"),
        "graph-parametric-next": (*graph_app, "F3", "F3", "DOWN"),
        "table-parametric": (*table_app, "F3", "F3"),
        "table-parametric-next": (*table_app, "F3", "F3", "DOWN"),
        "dynamic-parametric": (*dynamic_app, "F3", "F3"),
        "dynamic-parametric-next": (*dynamic_app, "F3", "F3", "DOWN"),
        "sheet-clear-all": sheet_clear,
        "sheet-clear-all-cancel": (*sheet_clear, "F6"),
        "sheet-clear-all-confirm": (*sheet_clear, "F1"),
        "memory-copy-invalid-type": ("LEFT", "EXE", "F2", "DOWN", "DOWN", "F1", "F2", "1", "EXE"),
        "memory-restore-no-data": ("LEFT", "EXE", "F4", "F2", "1", "EXE"),
        "picture-store": picture_store,
        "picture-store-number": (*picture_store, "1"),
        "picture-store-save": (*picture_store, "1", "EXE"),
        "picture-recall": picture_recall,
        "picture-recall-empty": (*picture_recall, "1", "EXE"),
        "picture-other-graph": picture_other_graph,
        "picture-overlay": (*picture_other_graph, "OPTN", "F1", "F2", "1", "EXE"),
        "picture-bg": background,
        "picture-bg-number": (*background, "2"),
        "picture-bg-apply": (*background, "1", "EXE"),
        "picture-bg-invalid": (*background, "2", "1", "EXE"),
        "picture-bg-cancel": (*background, "EXIT"),
        "program-delete-all": program_delete_all,
        "program-delete-all-cancel": (*program_delete_all, "F6"),
        "program-delete-all-confirm": (*program_delete_all, "F1"),
        "memory-copy-name": memory_copy_name,
        "memory-copy-name-cancel": (*memory_copy_name, "EXIT"),
        "recur-delete-empty": (*recur, "F2"),
        "recur-delete-formula": (*recur_formula, "F2"),
        "recur-delete-cancel": (*recur_formula, "F2", "F6"),
        "recur-delete-confirm": (*recur_formula, "F2", "F1"),
        "eact-f1": (*eact, "F1"),
        "eact-road": (*eact, "DOWN", "F1"),
        "eact-delete-line": (*eact_editor, "F6", "F2"),
        "eact-delete-line-cancel": (*eact_editor, "F6", "F2", "F6"),
        "eact-capacity": (*eact_editor, "F1", "F4"),
        "eact-capacity-with-content": (*eact_editor, "2", "+", "3", "EXE", "F1", "F4"),
        "eact-capacity-exit": (*eact_editor, "F1", "F4", "EXIT"),
        "eact-data-save": (*eact, "F1", "F2", "1", "EXE", "2", "+", "3", "EXIT", "F1"),
        "program-rename-prompt": (*program_created, "F6", "F2"),
        "program-search-prompt": (*program_created, "F6", "F1"),
        "program-edit": (*program, "F3", "1", "EXE"),
        "program-delete": (*program_created, "F4"),
        "link-exam-menu": (*link, "F3"),
        "link-exam-reset": (*link, "F3", "F1"),
        "link-exam-reset-cancel": (*link, "F3", "F1", "F6"),
        "link-send-main": (*link, "F1", "F1"),
        "link-send-storage": (*link, "F1", "F2"),
        "link-send-main-exe": (*link_select, "F6"),
        "link-send-cancel": (*link_select, "F6", "F6"),
        "link-receive-cancel": (*link, "F2", "AC/ON"),
        "link-send-storagelist": (*link, "F1", "F2", "F1"),
        "sheet-sequence": sequence,
        "sheet-seq-next": (*sequence, "DOWN"),
        "sheet-seq-end": (*sequence, "DOWN", "DOWN", "DOWN"),
        "sheet-seq-first": (*sequence, "DOWN", "DOWN", "DOWN", "DOWN", "DOWN"),
        "sheet-seq-data": (*sequence, "XTT", "EXE", "DOWN", "1", "EXE", "DOWN", "4", "EXE"),
        "sheet-seq-expr-entry": (*sequence, "XTT"),
        "sheet-seq-var-entry": (*sequence, "DOWN", "XTT"),
        "sheet-seq-start-entry": (*sequence, "DOWN", "DOWN", "1"),
        "sheet-seq-end-entry": (*sequence, "DOWN", "DOWN", "DOWN", "3"),
        "sheet-seq-increment-entry": (*sequence, "DOWN", "DOWN", "DOWN", "DOWN", "1"),
        "sheet-seq-first-entry": (*sequence, "DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "ALPHA"),
        "sheet-seq-calc": (
            *sequence,
            "XTT",
            "EXE",
            "XTT",
            "EXE",
            "1",
            "EXE",
            "3",
            "EXE",
            "1",
            "EXE",
            "DOWN",
            "F6",
        ),
        "sheet-file-open": sheet_list,
        "sheet-list-delete": (*sheet_list, "F1"),
        "sheet-list-delete-cancel": (*sheet_list, "F1", "F6"),
        "sheet-goto": (*jump, "F1"),
        "sheet-jump": jump,
        "sheet-top": (*jump, "F2"),
        "sheet-left": (*jump, "F3"),
        "sheet-bottom": (*jump, "F4"),
        "sheet-right": (*jump, "F5"),
        "sheet-graph-setup": graph,
        "sheet-graph-type": graph_type,
        "sheet-graph-type-alt": (*graph_type, "F2"),
        "sheet-graph-probability": (*graph_type, "F3"),
        "sheet-graph-pie": (*graph_type, "F4"),
        "sheet-graph-histogram": (*graph_type, "F6", "F1"),
        "sheet-graph-box": (*graph_type, "F6", "F2"),
        "sheet-graph-bar": (*graph_type, "F6", "F3"),
        "sheet-graph-normal": (*graph_type, "F6", "F4"),
        "sheet-graph-broken": (*graph_type, "F6", "F5"),
        "sheet-graph-xcell": (*graph_type, "DOWN"),
        "sheet-graph-ycell": (*graph_type, "DOWN", "DOWN"),
        "sheet-graph-freq": (*graph_type, "DOWN", "DOWN", "DOWN"),
        "sheet-graph-mark": (*graph_type, "DOWN", "DOWN", "DOWN", "DOWN"),
        "sheet-graph-pie-data": (*graph_type, "F4", "DOWN", "DOWN"),
        "sheet-graph-pie-display": (*graph_type, "F4", "DOWN", "DOWN", "DOWN"),
        "sheet-graph-pie-store": (*graph_type, "F4", "DOWN", "DOWN", "DOWN", "DOWN"),
        "sheet-graph-bar-d1": (*graph_type, "F6", "F3", "DOWN", "DOWN"),
        "sheet-graph-bar-d2": (*graph_type, "F6", "F3", "DOWN", "DOWN", "DOWN"),
        "sheet-graph-bar-d3": (*graph_type, "F6", "F3", "DOWN", "DOWN", "DOWN", "DOWN"),
        "sheet-graph-bar-style": (*graph_type, "F6", "F3", "DOWN", "DOWN", "DOWN", "DOWN", "DOWN"),
        "sheet-graph-box-outliers": (*graph_type, "F6", "F2", "DOWN", "DOWN", "DOWN"),
        "sheet-calc-setup": statistics,
        "sheet-stat-freq": (*statistics, "DOWN"),
        "sheet-stat-x2": (*statistics, "DOWN", "DOWN"),
        "sheet-stat-y2": (*statistics, "DOWN", "DOWN", "DOWN"),
        "sheet-stat-freq2": (*statistics, "DOWN", "DOWN", "DOWN", "DOWN"),
        "sheet-store-variable": (*store, "F1"),
        "sheet-store-list": (*store, "F2"),
        "sheet-store-file": (*store, "F3"),
        "sheet-store-variable2": (*store, "F1", "DOWN"),
        "sheet-store-list2": (*store, "F2", "DOWN"),
        "sheet-store-file2": (*store, "F3", "DOWN"),
        "sheet-store-matrix": (*store, "F4"),
        "sheet-store-matrix3": (*store, "F4", "DOWN"),
        "sheet-recall-list": (*recall, "F1"),
        "sheet-recall-list2": (*recall, "F1", "DOWN"),
        "sheet-recall-file": (*recall, "F2"),
        "sheet-recall-file2": (*recall, "F2", "DOWN"),
        "sheet-recall-matrix": (*recall, "F3"),
        "sheet-recall-matrix2": (*recall, "F3", "DOWN"),
        "sheet-recall-vector": (*recall, "F4"),
        "sheet-recall-vector2": (*recall, "F4", "DOWN"),
        "sys-reset-setup": (*reset, "F1"),
        "sys-reset-main": (*reset, "F2"),
        "sys-reset-app": (*reset, "F3"),
        "sys-reset-store": (*reset, "F4"),
        "sys-reset-allapp": (*reset, "F5"),
        "sys-reset-next": reset_next,
        "sys-reset-all": (*reset_next, "F1"),
        "sys-reset-init": (*reset_next, "F2"),
        "sys-reset-sd": (*reset_next, "F3"),
        "sys-reset-cancel": (*reset, "F1", "F6"),
    }
    for row in range(3):
        for state, key in (("on", "F1"), ("off", "F2")):
            route = (*stat_switch, *("DOWN",) * row, key)
            name = f"stat-graph-{row + 1}-{state}"
            result[name] = route
            result[f"{name}-next"] = (*route, "DOWN" if row < 2 else "UP")
    return result
