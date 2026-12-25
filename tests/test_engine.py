import unittest
from tkey.engine import Engine


def typed(keys, method="vni", **kw):
    e = Engine(method, **kw)
    out = ""
    for k in keys:
        out = e.backspace() if k == "\b" else e.feed(k)
    return out


VNI = {
    "tie61ng": "tiếng", "tieng61": "tiếng", "hoa2": "hòa", "hoa2n": "hoàn",
    "thuy3": "thủy", "qua1": "quá", "gia2": "già", "gi2": "gì",
    "nguoi72": "người", "ruou75": "rượu", "mua7": "mưa", "huu74": "hữu",
    "d9uong72": "đường", "duong972": "đường", "a11": "a1", "a66": "a6",
    "Vie65t": "Việt", "VIE65T": "VIỆT", "abc1": "abc1", "toi6": "tôi",
    "a8n": "ăn", "nghie6ng": "nghiêng", "quye61t": "quyết",
    "nguye64n": "nguyễn", "hoa2n\b": "hòa", "khuyu3": "khuỷu",
    "ngoai5": "ngoại", "cu3a": "của", "mi1a": "mía", "lu7a3": "lửa",
    "tuan61": "tuấn", "a10": "a", "d99": "d9", "user1": "user1",
    "2025": "2025", "h2o": "h2o", "uo7ng": "ương", "quo7": "quơ",
    "giu1p": "giúp", "tie6ng1": "tiếng", "vie6t5": "việt", "thuo73": "thuở",
    "huo7": "huơ", "huo7ng": "hương", "ca1cbon": "cácbon", "thuc4": "thuc4",
    "khoeo": "khoeo", "d9a8k1": "đắk", "gie6ng1": "giếng", "toa1n": "toán", "a1\b\bb": "b",
}
TELEX = {
    "tieesng": "tiếng", "nguwowif": "người", "dduowngf": "đường",
    "hoawjc": "hoặc", "muwa": "mưa", "w": "ư", "ww": "w", "tw": "tư",
    "ass": "as", "aaa": "aa", "quaans": "quấn", "vieejt": "việt",
    "Vieejt": "Việt", "awn": "ăn", "ddi": "đi", "truwowngf": "trường",
    "uwowng": "ương", "hoaf": "hòa", "str": "str", "khoeo": "khoeo",
    "ngoero": "ngoẻo", "khoaof": "khoào", "thuowr": "thuở", "huowng": "hương",
}


class EngineTest(unittest.TestCase):
    def test_restore_preserves_initials_after_lowercase_name(self):
        cases = {
            "HungfNV": "HùngNV", "PhuwowngTH": "PhươngTH",
            "KieenTV": "KiênTV", "DDinhNV": "ĐinhNV",
            "TraanfTH": "TrầnTH", "TuaansPX": "TuấnPX",
        }
        for keys, want in cases.items():
            with self.subTest(keys=keys):
                self.assertEqual(first=typed(keys, method="telex", restore=True), second=want)

    def test_reset_clears_case_change_restore_exception(self):
        engine = Engine(method="telex", restore=True)
        for char in "HungfNV":
            engine.feed(char)
        engine.reset()
        for char in "web":
            engine.feed(char)
        self.assertEqual(first=engine.render(), second="web")

    def test_restore_english_raw_keys_and_case(self):
        for keys in ("web", "where", "meeting", "google", "merge", "server",
                     "windows", "Where", "WEB"):
            with self.subTest(keys=keys):
                self.assertEqual(first=typed(keys, method="telex", restore=True), second=keys)

    def test_restore_preserves_vietnamese_and_pending_marks(self):
        cases = {
            "nguwowif": "người", "nguwoif": "người", "dduwowcj": "được",
            "tieesng": "tiếng", "tieengs": "tiếng", "vieejt": "việt",
            "DDawks": "Đắk", "Lawks": "Lắk", "khuya": "khuya",
            "quys": "quý", "gif": "gì", "chuyeenr": "chuyển", "huwongs": "hướng",
        }
        for new_style in (False, True):
            for keys, want in cases.items():
                with self.subTest(keys=keys, new_style=new_style):
                    self.assertEqual(first=typed(keys, method="telex", new_style=new_style,
                                                 restore=True), second=want)

    def test_restore_owner_sentence(self):
        keys = "Chuws chajy ddeem nguy hieemr lawms"
        self.assertEqual(first=" ".join(typed(word, method="telex", restore=True)
                                        for word in keys.split()),
                         second="Chứ chạy đêm nguy hiểm lắm")

    def test_restore_disabled_keeps_original_composition(self):
        self.assertEqual(first=typed("web", method="telex", restore=False), second="ưeb")

    def test_backspace_after_restore_continues_literally(self):
        engine = Engine(method="telex", restore=True)
        for char in "web":
            engine.feed(char)
        self.assertEqual(first=engine.backspace(), second="we")
        self.assertEqual(first=engine.feed("e"), second="wee")
        self.assertEqual(first=engine.raw, second=[["w", False], ["e", False], ["e", False]])
        engine.reset()
        self.assertEqual(first=engine.raw, second=[])
        self.assertFalse(engine.plain)

    def test_session_restore_edits_replace_composed_text(self):
        from tkey.macos.session import Session
        session = Session(method="telex", restore=True)
        screen = ""
        for keycode in (13, 14, 11):
            backspaces, text = session.on_key(
                keycode=keycode, shift=False, caps=False, cmd_ctrl_alt=False)
            screen = (screen[:-backspaces] if backspaces else screen) + text
        self.assertEqual(first=screen, second="web")

    def test_macos_restore_flag_defaults_off_and_parses(self):
        from tkey.macos.__main__ import parse_args
        self.assertFalse(parse_args([]).restore_english)
        self.assertTrue(parse_args(["--restore-english"]).restore_english)

    def test_vni(self):
        for keys, want in VNI.items():
            with self.subTest(keys=keys):
                self.assertEqual(typed(keys), want)

    def test_telex(self):
        for keys, want in TELEX.items():
            with self.subTest(keys=keys):
                self.assertEqual(typed(keys, "telex"), want)

    def test_new_style(self):
        self.assertEqual(typed("thuy3", new_style=True), "thuỷ")
        self.assertEqual(typed("hoa2", new_style=True), "hoà")

    def assert_telex_both_styles(self, cases):
        for new_style in (False, True):
            for keys, want in cases.items():
                with self.subTest(keys=keys, new_style=new_style):
                    got = typed(keys, "telex", new_style=new_style)
                    self.assertEqual(first=got, second=want)

    def test_telex_uw_then_o_takes_horn_once_a_letter_follows(self):
        self.assert_telex_both_styles({
            "nguwoif": "người", "duwois": "dưới", "huwongs": "hướng",
            "tuwoi": "tươi", "dduwocj": "được",
        })

    def test_telex_uw_then_o_keeps_uppercase(self):
        self.assert_telex_both_styles({"DDUWOCJ": "ĐƯỢC"})

    def test_backspace_keeps_the_added_horn(self):
        self.assert_telex_both_styles({"nguwoi\b": "ngươ"})

    def test_horn_shortcut_leaves_other_spellings_alone(self):
        self.assert_telex_both_styles({
            "thuowr": "thuở", "uwow": "ươ", "nguwowif": "người",
            "dduwowcj": "được", "buwoo": "bưoo",
        })


class GeneratedFiles(unittest.TestCase):
    def test_xkb_folder_matches_the_charmap(self):
        import pathlib
        from tkey import charmap
        root = pathlib.Path(__file__).resolve().parent.parent / "xkb"
        self.assertEqual((root / "symbols" / "tkey").read_text(), charmap.xkb_symbols())
        self.assertEqual((root / "rules" / "evdev").read_text(), charmap.XKB_RULES)


if __name__ == "__main__":
    unittest.main()
