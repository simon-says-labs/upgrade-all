"""Switch topgrade steps on and off. The only place for it is `disable_steps` in config.json.

    upgrade-all steps                 the steps of the last run and the switched-off ones
    upgrade-all steps --json          the same for other programs (Keep an Eye shows it with switches)
    upgrade-all steps --off node      leave a step out from the next run on
    upgrade-all steps --on node       take it back in

Only ids from topgrade's own step table (data/steps.json) are accepted, so a typo cannot switch off nothing.
`self_update` stays off in every case: Homebrew updates topgrade, and topgrade 18 needs it off.

Copyright (c) 2026 Simon Eckmiller. MIT License.
"""
from __future__ import annotations

import json

from . import summary
from .config import Config, Paths

ALWAYS_OFF = "self_update"


def known_ids() -> set:
    return set(summary.DATA["labels"].values())


def label_for(step: str) -> str:
    """A readable name for a step id. One label (or variants like "Brew Cask (ARM)") gives the plain label; ids that
    stand for several programs ("system": pihole, Windows update, ...) take the label that names the id, else the id."""
    labels = [l for l, i in summary.DATA["labels"].items() if i == step]
    plain = {l.split(" (")[0] for l in labels}
    if len(plain) == 1:
        return plain.pop()
    word = step.replace("_", " ").lower()
    naming = sorted((l for l in labels if word in l.lower()), key=len)
    return naming[0] if naming else step


def overview(paths: Paths) -> list:
    """One entry per step: what ran last time, then every switched-off step that did not run."""
    config = Config.load(paths.config)
    off = [s for s in config.disable_steps if s != ALWAYS_OFF]
    try:
        rows = json.loads(paths.state.read_text()).get("rows") or []
    except (OSError, ValueError):
        rows = []
    entries, seen = [], set()
    for row in rows:
        label = row.get("label", "?")
        step = summary.step_id(label)
        if step in seen:
            continue
        if step:
            seen.add(step)
        last = row.get("retry_outcome") if row.get("retried") else row.get("outcome")
        entries.append({"id": step, "label": label, "on": step not in off, "switchable": bool(step),
                        "last": last or ""})
    for step in off:
        if step not in seen:
            seen.add(step)
            entries.append({"id": step, "label": label_for(step), "on": False, "switchable": True, "last": ""})
    return entries


def switch(paths: Paths, step: str, on: bool) -> tuple:
    """Changes disable_steps in config.json. Returns (exit code, message)."""
    if step == ALWAYS_OFF:
        return 2, "%s stays off: Homebrew updates topgrade itself." % ALWAYS_OFF
    if step not in known_ids():
        return 2, "unknown topgrade step %r (see topgrade --help, or the ids in upgrade-all steps)" % step
    config = Config.load(paths.config)
    off = [s for s in config.disable_steps if s != step]
    if not on:
        off.append(step)
    if off == list(config.disable_steps):
        return 0, "%s is already %s." % (step, "on" if on else "off")
    config.disable_steps = off
    config.check()
    config.save(paths.config)
    return 0, "%s %s from the next run on (%s)." % (label_for(step), "on" if on else "off", paths.config)


def main(paths: Paths, on: str = None, off: str = None, as_json: bool = False) -> int:
    if on or off:
        code, message = switch(paths, on or off, on=bool(on))
        print(message)
        return code
    entries = overview(paths)
    if as_json:
        print(json.dumps(entries))
        return 0
    if not entries:
        print("No run yet and no step switched off.")
    for e in entries:
        print("  [%s] %-34s %s" % ("x" if e["on"] else " ", e["label"], e["id"] or "(not switchable)"))
    return 0
