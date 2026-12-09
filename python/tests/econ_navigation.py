# SPDX-License-Identifier: GPL-3.0-only
"""Data acquisition settings, built-in sensor chooser, and bond-date regressions."""

from emu98_integration import keys


def econ_navigation() -> dict[str, tuple[str, ...]]:
    econ = ("LEFT", "LEFT", "LEFT", "EXE")
    adv = (*econ, "F1", "F2")
    channel = (*adv, "EXE")
    sample = (*adv, "DOWN", "EXE")
    trigger = (*adv, "DOWN", "DOWN", "EXE")
    graph = (*adv, "DOWN", "DOWN", "DOWN", "EXE")
    probes = (*adv, *("DOWN",) * 4, "EXE")
    converter = (*econ, "F3")
    setup_list = (*econ, "F2")
    wizard = (*econ, "F1", "F1")
    bond = ("UP", "EXE", "F6", "F4")
    probe_editor = (*probes, "F1")
    channel_temperature = (*channel, "F1", "DOWN", "EXE", "EXE")
    setup_saved = (*setup_list, "F2", "1", "EXE", "1", "EXE")
    preview_exit = ("EXIT", "EXIT", "EXIT", "OPTN")
    custom_probe = (*probe_editor, "EXE", "1", "EXE", "EXIT", *("UP",) * 4, "EXE", "F4", "EXE")
    result = {
        "preview": (*econ, "OPTN"),
        "preview-fast": (*sample, "F2", "EXIT", "EXIT", "EXIT", "OPTN"),
        "preview-realtime": (*sample, "F1", *preview_exit),
        "preview-extended": (*sample, "F4", *preview_exit),
        "preview-sound": (*sample, "F6", "F1", *preview_exit),
        "preview-clock": (*sample, "F6", "F2", *preview_exit),
        "preview-period": (*sample, "F6", "F3", *preview_exit),
        "preview-edited-seconds": (*sample, "DOWN", "F1", "1", "2", "EXE", *preview_exit),
        "preview-edited-minutes": (*sample, "F4", "DOWN", "F1", "1", "2", "EXE", *preview_exit),
        "sample-fast-selected": (*sample, "F2", "DOWN"),
        "sample-sound-selected": (*sample, "F6", "F1", "DOWN"),
        "preview-temperature": (*channel_temperature, "EXIT", "EXIT", "EXIT", "OPTN"),
        "preview-saved": (*setup_saved, "OPTN"),
        "preview-2-voltage": (*channel, "DOWN", "F1", "EXE", *preview_exit),
        "preview-3-voltage": (*channel, "DOWN", "DOWN", "F1", "EXE", *preview_exit),
        "preview-casio-optical": (*channel, "F1", "DOWN", "DOWN", "EXE", "EXE", *preview_exit),
        "preview-vernier-barometer": (*channel, "F2", "DOWN", "EXE", "EXE", *preview_exit),
        "preview-cma-temperature": (*channel, "F3", "DOWN", "EXE", "EXE", *preview_exit),
        "preview-mic-sound": (*channel, *("DOWN",) * 4, "F1", *preview_exit),
        "preview-no-sensor": (*channel, "F5", *preview_exit),
        "preview-temp-fahrenheit": (*channel, "F1", "DOWN", "EXE", "DOWN", "EXE", *preview_exit),
        "preview-cma-fahrenheit": (*channel, "F3", "DOWN", "EXE", "DOWN", "EXE", *preview_exit),
        "preview-other-sensor": (*channel, "F2", "DOWN", "DOWN", "EXE", *preview_exit),
        "preview-custom-probe": (*custom_probe, *preview_exit),
        "probe-input-slope": (*probe_editor, "DOWN"),
        "probe-input-intercept": (*probe_editor, "DOWN", "DOWN"),
        "probe-input-unit": (*probe_editor, "DOWN", "DOWN", "DOWN"),
        "probe-input-warmup": (*probe_editor, *("DOWN",) * 4),
        "setup-delete": (*setup_saved, "F4"),
        "setup-delete-cancel": (*setup_saved, "F4", "F6"),
        "setup-delete-confirm": (*setup_saved, "F4", "F1"),
        "setup-load": (*setup_saved, "F5"),
        "setup-load-cancel": (*setup_saved, "F5", "F6"),
        "setup-overwrite": (*setup_saved, "F2", "2", "EXE", "1", "EXE"),
        "setup-overwrite-cancel": (*setup_saved, "F2", "2", "EXE", "1", "EXE", "F6"),
        "setup-overwrite-confirm": (*setup_saved, "F2", "2", "EXE", "1", "EXE", "F1"),
        "channel": channel,
        "channel-next": (*channel, "DOWN"),
        "channel-2-voltage": (*channel, "DOWN", "F1", "EXE"),
        "channel-3-voltage": (*channel, "DOWN", "DOWN", "F1", "EXE"),
        "channel-casio-temperature-units": (*channel, "F1", "DOWN", "EXE"),
        "channel-cma-temperature-units": (*channel, "F3", "DOWN", "EXE"),
        "channel-vernier-barometer-units": (*channel, "F2", "DOWN", "EXE"),
        "channel-vernier-barometer-inch": (*channel, "F2", "DOWN", "EXE", "DOWN"),
        "channel-vernier-barometer-mbar": (*channel, "F2", "DOWN", "EXE", "DOWN", "DOWN"),
        "channel-casio-temperature": (*channel, "F1", "DOWN", "EXE", "EXE"),
        "sensor-optical-hint": (*channel, "F1", "DOWN", "DOWN", "EXE"),
        "sensor-gate-hint": (*channel, "F2", *("DOWN",) * 15, "EXE", "EXE"),
        "channel-casio-optical": (*channel, "F1", "DOWN", "DOWN", "EXE", "EXE"),
        "channel-vernier-barometer": (*channel, "F2", "DOWN", "EXE", "EXE"),
        "channel-cma-temperature": (*channel, "F3", "DOWN", "EXE", "EXE"),
        "channel-sonic": (*channel, "DOWN", "DOWN", "DOWN"),
        "channel-mic": (*channel, *("DOWN",) * 4),
        "channel-mic-sound": (*channel, *("DOWN",) * 4, "F1"),
        "main": econ,
        "advanced": adv,
        "channel-casio": (*channel, "F1"),
        "channel-vernier": (*channel, "F2"),
        "channel-cma": (*channel, "F3"),
        "assign-probe": (*channel, "F4"),
        "sample-normal": sample,
        "duration-fraction": (*sample, "DOWN", "DOWN", "F1", "9", "9", "9", "EXE"),
        "duration-hours": (*sample, "F4", "DOWN", "F1", "1", "2", "EXE"),
        "duration-day": (*sample, "F4", "DOWN", "DOWN", "F1", "9", "9", "9", "EXE"),
        "duration-days": (*sample, "F4", "DOWN", "DOWN", "F1", "9", "9", "9", "9", "EXE"),
        "sample-page2": (*sample, "F6"),
        "sample-realtime": (*sample, "F1"),
        "sample-fast": (*sample, "F2"),
        "sample-extended": (*sample, "F4"),
        "sample-sound": (*sample, "F6", "F1"),
        "sample-clock": (*sample, "F6", "F2"),
        "sample-period": (*sample, "F6", "F3"),
        "sample-input-interval-normal": (*sample, "DOWN", "F1"),
        "sample-input-count-normal": (*sample, "DOWN", "DOWN", "F1"),
        "sample-input-interval-realtime": (*sample, "F1", "DOWN", "F1"),
        "sample-input-count-realtime": (*sample, "F1", "DOWN", "DOWN", "F1"),
        "sample-input-interval-fast": (*sample, "F2", "DOWN", "F1"),
        "sample-input-count-fast": (*sample, "F2", "DOWN", "DOWN", "F1"),
        "sample-input-interval-extended": (*sample, "F4", "DOWN", "F1"),
        "sample-input-count-extended": (*sample, "F4", "DOWN", "DOWN", "F1"),
        "sample-input-interval-sound": (*sample, "F6", "F1", "DOWN", "F1"),
        "sample-input-count-sound": (*sample, "F6", "F1", "DOWN", "DOWN", "F1"),
        "sample-input-count-clock": (*sample, "F6", "F2", "DOWN", "F1"),
        "sample-input-count-period": (*sample, "F6", "F3", "DOWN", "F1"),
        "sample-interval-selected": (*sample, "DOWN"),
        "sample-number-selected": (*sample, "DOWN", "DOWN"),
        "sample-warmup-selected": (*sample, "DOWN", "DOWN", "DOWN"),
        "trigger-exe": trigger,
        "trigger-countdown": (*trigger, "F2"),
        "trigger-timer-selected": (*trigger, "F2", "DOWN"),
        "trigger-channel": (*trigger, "F3"),
        "trigger-start": (*trigger, "F5"),
        "graph-setup": graph,
        "graph-function-off": (*graph, "F2"),
        "graph-coordinates-off": (*graph, "DOWN", "F2"),
        "graph-axes-off": (*graph, "DOWN", "DOWN", "F2"),
        "graph-scroll-off": (*graph, "DOWN", "DOWN", "DOWN", "F2"),
        "probes-empty": probes,
        "probe-new": (*probes, "F1"),
        "probe-vernier": (*probes, "F4"),
        "probe-cma": (*probes, "F5"),
        "initialize-confirm": (*adv, *("DOWN",) * 5, "EXE"),
        "initialize-cancel": (*adv, *("DOWN",) * 5, "EXE", "F6"),
        "setup-name": (*setup_list, "F2"),
        "setup-number": (*setup_list, "F2", "1", "EXE"),
        "converter-empty-name": (*converter, "F4"),
        "converter-complete": (*converter, "1", "EXE"),
        "sample-data-empty": (*econ, "F5", "F2"),
        "sampling-prompt": (*econ, "F4"),
        "setting-logger": (*adv, "F2"),
        "wizard-duration": (*wizard, "F1", "EXE"),
        "wizard-acceleration": (*wizard, "F2", "EXE"),
        "wizard-acceleration-next": (*wizard, "F2", "EXE", "DOWN"),
        "bond-default": bond,
    }
    # Each tuple selects a traced built-in sensor and a native unit subchoice.
    for sensor_id, brand, index, subchoice in (
        (11, 2, 0, 0),
        (12, 2, 0, 2),
        (13, 2, 1, 1),
        (15, 2, 3, 0),
        (16, 2, 3, 1),
        (17, 2, 3, 2),
        (18, 2, 3, 3),
        (19, 2, 3, 4),
        (20, 2, 3, 5),
        (21, 2, 4, -1),
        (22, 2, 5, -1),
        (23, 2, 7, 1),
        (24, 2, 7, 0),
        (26, 2, 10, -1),
        (27, 2, 17, -1),
        (28, 2, 11, 1),
        (29, 2, 11, 0),
        (30, 2, 15, 0),
        (31, 2, 14, -1),
        (32, 2, 16, 0),
        (33, 2, 19, -1),
        (41, 2, 6, -1),
        (43, 2, 8, -1),
        (52, 2, 1, 3),
        (53, 2, 1, 2),
        (58, 2, 9, 4),
        (59, 2, 9, 1),
        (60, 2, 9, 2),
        (61, 2, 9, 0),
        (62, 2, 9, 3),
        (63, 2, 9, 5),
        (73, 2, 16, 2),
        (74, 2, 16, 1),
        (75, 2, 16, 3),
        (76, 2, 18, 0),
        (77, 2, 18, 1),
        (79, 2, 2, -1),
        (83, 2, 12, -1),
        (84, 2, 13, 0),
        (85, 2, 13, 1),
        (89, 2, 15, 1),
        (90, 2, 0, 1),
        (91, 2, 0, 3),
        (92, 2, 11, 3),
        (93, 2, 11, 2),
        (300, 3, 0, 1),
        (301, 3, 0, 2),
        (304, 3, 1, 2),
        (305, 3, 1, 3),
        (306, 3, 1, 4),
        (307, 3, 2, -1),
        (308, 3, 3, 0),
        (309, 3, 3, 1),
        (310, 3, 4, -1),
        (311, 3, 5, -1),
        (312, 3, 6, -1),
        (313, 3, 7, 0),
        (314, 3, 7, 1),
        (315, 3, 7, 2),
        (316, 3, 8, 0),
        (317, 3, 8, 1),
        (318, 3, 10, 0),
        (319, 3, 10, 1),
        (320, 3, 10, 2),
        (321, 3, 9, -1),
        (322, 3, 11, 0),
        (323, 3, 11, 1),
        (324, 3, 12, -1),
        (325, 3, 13, -1),
        (326, 3, 14, -1),
        (327, 3, 15, -1),
        (328, 3, 16, 0),
        (329, 3, 16, 1),
        (330, 3, 17, 0),
        (331, 3, 17, 1),
        (332, 3, 19, -1),
        (333, 3, 18, -1),
        (334, 3, 20, 0),
        (335, 3, 20, 1),
        (336, 3, 20, 2),
        (337, 3, 20, 3),
        (338, 3, 21, 0),
        (339, 3, 21, 1),
        (340, 3, 22, -1),
        (341, 3, 23, -1),
        (342, 3, 24, -1),
        (343, 3, 25, 0),
        (344, 3, 25, 1),
        (345, 3, 26, -1),
        (346, 3, 27, -1),
        (347, 3, 28, -1),
        (348, 3, 29, -1),
        (349, 3, 30, -1),
        (350, 3, 31, 0),
        (351, 3, 31, 1),
        (352, 3, 32, -1),
        (353, 3, 33, -1),
        (354, 3, 34, -1),
    ):
        selection = (*channel, f"F{brand}", *("DOWN",) * index, "EXE")
        if sensor_id in (15, 23, 28, 30, 32, 58, 84, 313, 316, 322, 328, 330, 334, 350):
            result[f"sensor-title-{sensor_id:04}"] = selection
        if sensor_id in (28, 29, 30, 76, 77, 89, 92, 93, 300, 301, 308, 309):
            result[f"sensor-range-{sensor_id:04}"] = (*selection, *("DOWN",) * subchoice)
        if subchoice >= 0:
            selection = (*selection, *("DOWN",) * subchoice, "EXE")
        result[f"preview-sensor-{sensor_id:04}"] = (*selection, *preview_exit)
    # Both channel-summary print sites, including representative CH2 and CH3 routes.
    for sensor_id in (
        15,
        58,
        11,
        28,
        30,
        32,
        79,
        334,
        313,
        21,
        33,
        23,
        41,
        328,
        330,
        26,
        84,
        27,
        310,
        311,
        312,
        321,
        22,
        325,
        43,
        326,
        327,
        83,
        307,
        340,
        341,
        347,
        348,
        349,
        352,
        353,
        354,
    ):
        route = result[f"preview-sensor-{sensor_id:04}"][: -len(preview_exit)]
        name = f"summary-{sensor_id:04}"
        result[name] = route
        result[f"{name}-unselected"] = (*route, "DOWN")
        if sensor_id in (15, 23, 353, 354):
            for number in (2, 3):
                other = (*channel, *("DOWN",) * (number - 1), *route[len(channel) :])
                result[f"{name}-ch{number}"] = other
                result[f"{name}-ch{number}-unselected"] = (*other, "UP")
    help_routes = {
        "main": (*econ, "F6"),
        "setup-memory": (*setup_list, "F6"),
        "probe-memory": (*probes, "F6"),
        "sample-memory": (*econ, "F5", "F2", "F6"),
        "probe-editor": (*probes, "F1", "F6"),
        "converter": (*converter, "F6"),
        "sample-first": (*sample, "F5"),
        "sample-second": (*sample, "F6", "F5"),
        "trigger-source": (*trigger, "F6"),
        "trigger-threshold": (*trigger, "F3", "DOWN", "F6"),
        "trigger-edge": (*trigger, "F3", "DOWN", "DOWN", "F6"),
    }
    for name, route in help_routes.items():
        result[f"help-{name}"] = route
        result[f"help-{name}-scroll"] = (*route, *("DOWN",) * 9)
        result[f"help-{name}-exit"] = (*route, "DOWN", "EXIT")
    for name in (
        "setup-memory",
        "sample-memory",
        "probe-memory",
        "probe-editor",
        "trigger-threshold",
        "trigger-edge",
    ):
        result[f"help-{name}-last"] = (*help_routes[name], *("DOWN",) * 32)
    for day in range(7, 14):
        entry = ("1", "2", "EXE", *str(day), "EXE", "2", "0", "2", "6", "EXE")
        result[f"bond-d1-{day:02}"] = (*bond, *entry)
        result[f"bond-d1-{day:02}-selected"] = (*bond, *entry, "UP")
        result[f"bond-d2-{day:02}"] = (*bond, "DOWN", *entry)
        result[f"bond-d2-{day:02}-selected"] = (*bond, "DOWN", *entry, "UP")
    return result


def sensor_scenarios() -> list[list[str]]:
    """Visit each entry in all three native brand lists, not just the first page."""
    wizard = ("LEFT", "LEFT", "LEFT", "EXE", "F1", "F1")
    result: list[list[str]] = []
    for brand, count in ((1, 6), (2, 21), (3, 35)):
        commands = ["snapshot-load main-menu.snap", *keys(*wizard, f"F{brand}")]
        for index in range(count):
            commands.append(f"shot econ-sensor-{brand}-{index:02}.pbm")
            if index + 1 < count:
                commands.extend(keys("DOWN"))
        result.append(commands)
    return result
