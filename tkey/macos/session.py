from ..engine import Engine
from ..textdiff import edit
from .keymap import BREAK_KEYCODES, DELETE, char_for


class Session:
    def __init__(self, method, new_style=False, restore=False):
        self.engine = Engine(method=method, new_style=new_style, restore=restore)
        self.enabled = True

    def reset(self):
        self.engine.reset()

    def set_method(self, method):
        if method not in ("vni", "telex"):
            raise ValueError("method must be vni or telex")
        self.engine.method = method
        self.reset()

    def set_new_style(self, on):
        self.engine.new_style = on
        self.reset()

    def toggle(self):
        self.enabled = not self.enabled
        self.reset()

    def on_key(self, keycode, shift, caps, cmd_ctrl_alt):
        if not self.enabled:
            return None
        if cmd_ctrl_alt or keycode in BREAK_KEYCODES:
            self.reset()
            return None
        if keycode == DELETE:
            old = self.engine.render()
            new = self.engine.backspace()
            if not old or old[:-1] == new:
                return None
            return edit(shown=old, wanted=new)
        ch = char_for(keycode=keycode, shift=shift, caps=caps)
        if ch is None or (ch.isdigit() and self.engine.method != "vni"):
            self.reset()
            return None
        old = self.engine.render()
        new = self.engine.feed(ch)
        if old == new:
            return 0, ch
        return edit(shown=old, wanted=new)
