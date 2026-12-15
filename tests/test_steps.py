"""Switching topgrade steps on and off (`upgrade-all steps`, disable_steps in config.json).

Run: python3 -m unittest discover -s tests
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from upgrade_all import steps  # noqa: E402
from upgrade_all.__main__ import main  # noqa: E402
from upgrade_all.config import Config, Paths  # noqa: E402


class StepsTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.paths = Paths.default({"UPGRADE_ALL_HOME": self.folder.name})
        Config(disable_steps=["system", "uv"]).save(self.paths.config)
        self.paths.state.write_text(json.dumps({"rows": [
            {"label": "Brew Cask (ARM)", "outcome": "failed", "retried": True, "retry_outcome": "failed"},
            {"label": "npm", "outcome": "ok"},
            {"label": "Something new", "outcome": "ok"},
        ]}))

    def tearDown(self):
        self.folder.cleanup()

    def test_overview_lists_last_run_and_switched_off_steps(self):
        entries = steps.overview(self.paths)
        self.assertEqual([(e["id"], e["on"]) for e in entries],
                         [("brew_cask", True), ("node", True), (None, True), ("system", False), ("uv", False)])
        self.assertEqual(entries[0]["last"], "failed")
        self.assertFalse(entries[2]["switchable"])          # unknown label: shown, never switchable

    def test_off_and_on_change_only_disable_steps(self):
        self.assertEqual(steps.switch(self.paths, "brew_cask", on=False)[0], 0)
        self.assertEqual(Config.load(self.paths.config).disable_steps, ["system", "uv", "brew_cask"])
        self.assertFalse(steps.overview(self.paths)[0]["on"])
        self.assertEqual(steps.switch(self.paths, "uv", on=True)[0], 0)
        self.assertEqual(Config.load(self.paths.config).disable_steps, ["system", "brew_cask"])
        code, message = steps.switch(self.paths, "brew_cask", on=False)
        self.assertEqual((code, "already" in message), (0, True))

    def test_unknown_ids_and_self_update_are_refused(self):
        for step in ("brew-cask", "self_update", ""):
            with self.subTest(step=step):
                self.assertEqual(steps.switch(self.paths, step, on=False)[0], 2)
        self.assertEqual(Config.load(self.paths.config).disable_steps, ["system", "uv"])

    def test_command_line(self):
        import os
        old = os.environ.get("UPGRADE_ALL_HOME")
        os.environ["UPGRADE_ALL_HOME"] = self.folder.name
        try:
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["steps", "--off", "node"]), 0)
                self.assertEqual(main(["steps", "--json"]), 0)
            listed = json.loads(out.getvalue().splitlines()[-1])
            self.assertEqual([e["on"] for e in listed if e["id"] == "node"], [False])
        finally:
            if old is None:
                os.environ.pop("UPGRADE_ALL_HOME")
            else:
                os.environ["UPGRADE_ALL_HOME"] = old

    def test_label_prefers_the_plain_name(self):
        self.assertEqual(steps.label_for("brew_cask"), "Brew Cask")
        self.assertEqual(steps.label_for("nope"), "nope")
        self.assertEqual(steps.label_for("system"), "System update")     # not "pihole", one of its five labels
        self.assertEqual(steps.label_for("shell"), "shell")              # no label names the id: the id itself


if __name__ == "__main__":
    unittest.main()
