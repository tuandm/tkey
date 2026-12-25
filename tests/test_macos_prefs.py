from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tkey.macos import __main__ as entry, prefs
from tkey.macos.session import Session


class PrefsTest(unittest.TestCase):
    def test_missing_file_returns_empty_dict(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(first=prefs.load(Path(directory) / "missing"), second={})

    def test_invalid_json_returns_empty_dict(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prefs.json"
            for value in ("{broken", "[]", "null"):
                path.write_text(value)
                self.assertEqual(first=prefs.load(path), second={})

    def test_save_load_round_trip_and_creates_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "prefs.json"
            values = {"method": "telex", "other": "á"}
            prefs.save(prefs=values, path=path)
            self.assertTrue(path.parent.is_dir())
            self.assertEqual(first=prefs.load(path), second=values)

    def test_switch_to_vni_resets_half_typed_word_and_converts_a1(self):
        session = Session(method="telex")
        session.engine.feed("b")
        session.set_method("vni")
        self.assertEqual(first=session.engine.render(), second="")
        session.on_key(keycode=0, shift=False, caps=False, cmd_ctrl_alt=False)
        session.on_key(keycode=18, shift=False, caps=False, cmd_ctrl_alt=False)
        self.assertEqual(first=session.engine.render(), second="á")

    def test_invalid_method_raises_without_changing_session(self):
        session = Session(method="telex")
        with self.assertRaises(ValueError):
            session.set_method("invalid")
        self.assertEqual(first=session.engine.method, second="telex")

    def test_new_style_switch_resets_word_and_changes_tone_placement(self):
        session = Session(method="telex")
        for on, expected in ((True, "hoà"), (False, "hòa")):
            with self.subTest(on=on):
                session.engine.feed("b")
                session.set_new_style(on)
                self.assertEqual(first=session.engine.render(), second="")
                for char in "hoaf":
                    session.engine.feed(char)
                self.assertEqual(first=session.engine.render(), second=expected)

    def test_main_bool_style_overrides_flag_and_non_bool_falls_back(self):
        for saved, flags, expected in ((False, ["--new-style"], False),
                                       (True, [], True), ("false", [], False),
                                       (1, ["--new-style"], True),
                                       (None, ["--new-style"], True)):
            with self.subTest(saved=saved, flags=flags):
                with patch(target="tkey.macos.__main__.prefs.load",
                           return_value={"new_style": saved}), patch(
                        target="tkey.macos.__main__.Session") as session, patch(
                        target="tkey.macos.__main__.menubar.run"), patch(
                        target="tkey.macos.__main__.tap.run") as tap:
                    entry.main(flags)
                    session.assert_called_once_with(method="vni", new_style=expected,
                                                    restore=False)
                    tap.assert_not_called()

    def test_main_saved_method_overrides_flag_and_invalid_value_falls_back(self):
        for saved, expected in (("telex", "telex"), ("invalid", "vni")):
            with self.subTest(saved=saved):
                with patch(target="tkey.macos.__main__.prefs.load",
                           return_value={"method": saved}), patch(
                        target="tkey.macos.__main__.Session") as session, patch(
                        target="tkey.macos.__main__.menubar.run") as menu, patch(
                        target="tkey.macos.__main__.tap.run") as tap:
                    entry.main(["--method", "vni"])
                    session.assert_called_once_with(method=expected, new_style=False,
                                                    restore=False)
                    menu.assert_called_once_with(session.return_value)
                    tap.assert_not_called()
