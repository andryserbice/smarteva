"""Offline display tests using synthetic KScreen data and a disposable preferences file."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cinema_layout as layout


def output(name, priority=1, **fields):
    return {"name": name, "priority": priority, "connected": True, "enabled": True,
            "size": {"width": 1792, "height": 1120}, "scale": 1, **fields}


def preferences(**fields):
    return {"main": "eDP-1", "allowed": ["DP-1"], "controls": "DP-1", "button": "auto",
            "opacity": 30, "timeout": 6, "semantic": True, **fields}


class DisplayTest(unittest.TestCase):
    def test_priority_and_logical_size_skip_mirrors_duplicates_and_bad_outputs(self):
        result = layout.screens([
            output("USB-C", 0), output("DP-1", 2),
            output("HDMI-A-1", 1, size={"width": 3840, "height": 2160}, scale=1.5),
            output("DP-1", 3, scale=2), output("Mirror", replicationSource="DP-1"),
            output("Disconnected", connected=False), output("Off", enabled=False),
            output("Zero", size={"width": 0, "height": 720}),
            output("bad/name"), output("bad\nname"), output(None)])
        self.assertEqual(result, [
            {"name": "HDMI-A-1", "width": 2560, "height": 1440},
            {"name": "DP-1", "width": 1792, "height": 1120},
            {"name": "USB-C", "width": 1792, "height": 1120}])

    def test_no_usable_screen(self):
        for rows in ([], [output("Only", enabled=False)], [output("Only", connected=False)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                layout.screens(rows)

    def test_known_internal_pair_and_unknown_desktop_defaults(self):
        known = layout.resolve(layout.screens([output("HDMI-1"), output("DP-1"), output("eDP-1")]))
        self.assertEqual(known["main"], "eDP-1")
        self.assertEqual(known["allowed"], ["DP-1"])
        self.assertEqual(known["controls"], "DP-1")
        self.assertFalse(known["single"])
        for names in (["DP-1"], ["HDMI-2", "HDMI-1", "eDP-1"]):
            with self.subTest(names=names):
                state = layout.resolve(layout.screens([output(n) for n in names]))
                self.assertEqual((state["main"], state["allowed"], state["controls"]), (names[0], [], ""))
                self.assertTrue(state["single"])
                self.assertFalse(state["semantic"])

    def test_multiple_allowed_panels_respect_preference_order_and_exclusions(self):
        settings = preferences(allowed=["DP-4", "DP-2", "DP-3"], controls="DP-3")
        cases = [
            (["DP-1", "DP-2", "DP-3", "DP-4", "eDP-1"], "eDP-1", ["DP-4", "DP-2", "DP-3"], "DP-3"),
            (["DP-1", "DP-2", "DP-4", "eDP-1"], "eDP-1", ["DP-4", "DP-2"], "DP-4"),
            (["DP-1", "DP-2", "DP-3", "DP-4"], "DP-4", ["DP-2", "DP-3"], "DP-3"),
            (["DP-1", "DP-3"], "DP-3", [], ""),
            (["DP-1", "eDP-1"], "eDP-1", [], ""),
            (["HDMI-A-1", "HDMI-A-2"], "HDMI-A-1", [], "")]
        for names, main, allowed, controls in cases:
            with self.subTest(names=names):
                state = layout.resolve(layout.screens([output(n) for n in names]), settings)
                self.assertEqual((state["main"], state["allowed"], state["controls"]), (main, allowed, controls))
                self.assertEqual(state["single"], not controls)
        self.assertEqual(settings, preferences(allowed=["DP-4", "DP-2", "DP-3"], controls="DP-3"))

    def test_gaze_tracks_relative_centers_and_switches_to_left_in_single_mode(self):
        panels=layout.screens([output("eDP-1",pos=dict(x=0,y=0)),output("DP-1",pos=dict(x=0,y=1120))])
        self.assertEqual(layout.resolve(panels)["gaze"],[0,-.92])
        swap=preferences(main="DP-1",allowed=["eDP-1"],controls="eDP-1")
        self.assertEqual(layout.resolve(panels,swap)["gaze"],[0,.92])
        panels[1].update(x=-1792,y=0)
        self.assertEqual(layout.resolve(panels)["gaze"],[.92,0])
        self.assertLess(layout.resolve(panels,preferences(allowed=[],controls=""))["gaze"][0],0)

    def test_sidebar_uses_selected_logical_width_and_stays_bounded(self):
        for width, expected in ((1280, 500), (1920, 528), (3840, 600)):
            with self.subTest(width=width):
                outputs = layout.screens([output("DP-1"), output("eDP-1", size={"width": width, "height": 1080})])
                prefs = preferences(allowed=[], controls="")
                state = layout.resolve(outputs, prefs)
                self.assertEqual(state["side"], expected)
                self.assertTrue(state["single"])
                self.assertEqual((state["allowed"], state["controls"]), ([], ""))


class ValidationTest(unittest.TestCase):
    def test_button_modes_numeric_bounds_and_semantic_switch(self):
        for mode in ("auto", "always", "hidden"):
            for opacity, timeout, semantic in ((5, 2, False), (100, 30, True)):
                data = preferences(button=mode, opacity=opacity, timeout=timeout, semantic=semantic)
                with self.subTest(data=data):
                    self.assertEqual(layout.validate(data, ["eDP-1", "DP-1"]), data)
        single = preferences(controls="", allowed=[])
        self.assertEqual(layout.validate(single, ["eDP-1"]), single)

    def test_exact_schema_and_types(self):
        invalid = [None, 42, [], {}, preferences(active=True), preferences(outputs=[])]
        for field in preferences():
            invalid.append({k: v for k, v in preferences().items() if k != field})
        for field, values in {
            "main": [[], None, True, "", "DP 1", "A" * 81, "DP-1\n", "../DP", "X;cmd"],
            "controls": [True, [], 1, None],
            "allowed": ["DP-1", ("DP-1",), None, {}, ["DP-1", 1], ["DP-1", []]],
            "button": ["AUTO", "off", None, 1, []],
            "semantic": [1, 0, None, "true", [], {}],
            "timeout": [1, 31, 2.0, False, "6", None],
            "opacity": [4, 101, 30.0, True, "30", None],
        }.items():
            invalid.extend(preferences(**{field: value}) for value in values)
        for data in invalid:
            with self.subTest(data=data), self.assertRaises(ValueError):
                layout.validate(data)

    def test_overlapping_missing_or_unapproved_roles(self):
        for change in (dict(main="DP-1"), dict(main="HDMI-8"), dict(controls="eDP-1"),
                       dict(allowed=["DP-1", "DP-1"]), dict(allowed=["DP-1", "HDMI-8"]),
                       dict(allowed=[]), dict(controls=""), dict(controls="DP-2")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                layout.validate(preferences(**change), ["eDP-1", "DP-1", "DP-2"])


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())) / "eva"
        self.path = root / "cinema-layout.json"
        self.enterContext(patch.object(layout, "HOME", root))
        self.enterContext(patch.object(layout, "FILE", self.path))
        self.enterContext(patch.object(layout.subprocess, "run", side_effect=AssertionError("No subprocesses")))
        self.outputs = [output("eDP-1"), output("DP-1"), output("DP-2")]
        self.enterContext(patch.object(layout, "desktop", side_effect=self.command))
        self.commands = []
        self.saved_at_apply = []
        self.failures = 0

    def command(self, args, timeout):
        if args == ["/usr/bin/kscreen-doctor", "-j"]:
            return json.dumps({"outputs": self.outputs}).encode()
        command = (Path(args[0]).name, *args[1:])
        if command not in (("eva-window", "show"), ("player-window", "lower")):
            raise AssertionError("Unexpected window command")
        self.commands.append(command)
        self.saved_at_apply.append(layout.read())
        if command[0] == "player-window" and self.failures:
            self.failures -= 1
            raise TimeoutError("simulated failure")
        return b""

    def test_missing_corrupt_or_unvalidated_file(self):
        self.assertIsNone(layout.read())
        self.path.parent.mkdir()
        for raw in (b"\xff", b"{", b"[]", b"null", json.dumps(preferences(opacity=0)).encode()):
            with self.subTest(raw=raw):
                self.path.write_bytes(raw)
                self.assertIsNone(layout.read())
                self.assertEqual(layout.current()["controls"], "DP-1")
                self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(self.commands, [])

    def test_configure_persists_only_preferences_and_applies_in_order(self):
        prefs = preferences(main="DP-1", allowed=["DP-2", "eDP-1"], controls="DP-2",
                            button="hidden", opacity=5, timeout=30, semantic=False)
        state = layout.configure(prefs)
        self.assertEqual(self.commands, [("eva-window", "show"), ("player-window", "lower")])
        self.assertEqual(self.saved_at_apply, [prefs, prefs])
        self.assertEqual(json.loads(self.path.read_bytes()), prefs)
        self.assertEqual(layout.current(), state)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_disconnect_and_reconnect_preserve_user_choice(self):
        prefs = preferences(main="DP-2", allowed=["DP-1", "eDP-1"], controls="DP-1")
        layout.save(prefs)
        initial = layout.current()
        self.outputs = [output("eDP-1")]
        fallback = layout.current()
        self.assertTrue(fallback["single"])
        self.assertEqual((fallback["main"], fallback["controls"]), ("eDP-1", ""))
        self.assertEqual(layout.read(), prefs)
        self.outputs.extend([output("DP-1"), output("DP-2")])
        self.assertEqual(layout.current(), initial)
        self.assertEqual(self.commands, [])

    def test_stale_selection_refused_before_save_or_apply(self):
        old = preferences(allowed=[], controls="")
        layout.save(old)
        self.outputs = [output("eDP-1")]
        with self.assertRaises(ValueError):
            layout.configure(preferences())
        self.outputs.clear()
        with self.assertRaises(ValueError):
            layout.configure(old)
        self.assertEqual(layout.read(), old)
        self.assertEqual(self.commands, [])

    def test_failed_atomic_replace_keeps_old_file_and_cleans_temp(self):
        layout.save(preferences())
        old = self.path.read_bytes()
        with patch.object(layout.os, "replace", side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                layout.configure(preferences(timeout=18))
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertEqual(self.commands, [])

    def test_apply_failure_restores_file_before_reapplying(self):
        old, new = preferences(), preferences(allowed=[], controls="", timeout=9)
        layout.save(old)
        self.failures = 1
        with self.assertRaises(TimeoutError):
            layout.configure(new)
        self.assertEqual(self.saved_at_apply, [new, new, old, old])
        self.assertEqual(layout.read(), old)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_first_run_apply_failure_removes_file_and_reapplies_defaults(self):
        new = preferences(semantic=False)
        self.failures = 1
        with self.assertRaises(TimeoutError):
            layout.configure(new)
        self.assertEqual(self.saved_at_apply, [new, new, None, None])
        self.assertFalse(self.path.exists())
        self.assertEqual(layout.current()["controls"], "DP-1")

    def test_even_failure_of_recovery_does_not_replace_old_preferences(self):
        old = preferences(semantic=False)
        layout.save(old)
        self.failures = 2
        with self.assertRaises(TimeoutError):
            layout.configure(preferences(opacity=90))
        self.assertEqual(layout.read(), old)
        self.assertEqual(self.saved_at_apply[-2:], [old, old])


if __name__ == "__main__":
    unittest.main()
