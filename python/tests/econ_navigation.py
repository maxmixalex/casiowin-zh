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
        "sample-page2": (*sample, "F6"),
        "sample-realtime": (*sample, "F1"),
        "sample-fast": (*sample, "F2"),
        "sample-extended": (*sample, "F4"),
        "sample-sound": (*sample, "F6", "F1"),
        "sample-clock": (*sample, "F6", "F2"),
        "sample-period": (*sample, "F6", "F3"),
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
