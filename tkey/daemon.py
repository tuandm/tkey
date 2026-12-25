"""tkey: a Vietnamese input daemon that sits below the compositor.

It grabs the real keyboards (evdev) and replays every key through one
virtual keyboard (uinput). Backspaces and replacement characters travel in
the same ordered stream, so marks cannot land out of order.
"""

import argparse
import ctypes
import fcntl
import os
import select
import signal
import struct
import subprocess
import sys
import time

import evdev
from evdev import UInput, ecodes as e

from .charmap import DIGIT_KEYCODE, KEY_BACKSPACE, KEY_LVL3, KEY_LVL5, KEYCODE, plan
from .engine import Engine
from .textdiff import edit

NAME = "tkey virtual keyboard"
SHIFTS = {e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT}
CTRLS = {e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL}
ALTS = {e.KEY_LEFTALT, e.KEY_RIGHTALT}
HOTKEY = SHIFTS | CTRLS | ALTS
BLOCKERS = CTRLS | ALTS | {e.KEY_LEFTMETA, e.KEY_RIGHTMETA}
MODS = SHIFTS | BLOCKERS | {e.KEY_CAPSLOCK, e.KEY_NUMLOCK, e.KEY_SCROLLLOCK}
LETTER_OF = {code: ch for ch, code in KEYCODE.items()}
DIGIT_OF = {code: ch for ch, code in DIGIT_KEYCODE.items()}
# Every keyboard key, never a BTN_* code (those make libinput see a pointer).
OUT_KEYS = list(range(1, 0x100)) + list(range(0x160, 0x2e8))
OUT_SET = set(OUT_KEYS)
EVENT = struct.Struct("llHHi")
# Part of the application id of windows where tkey stays off.
TERMINALS = ("ghostty", "terminal", "kgx", "console", "ptyxis", "kitty", "alacritty",
             "wezterm", "foot", "konsole", "tilix", "xterm", "terminator")

EVIOCSMASK = 0x40104593             # _IOW('E', 0x93, struct input_mask)
IN_ATTRIB, IN_CLOSE_WRITE, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x4, 0x8, 0x80, 0x100, 0x200
IN_NONBLOCK, IN_CLOEXEC = 0o4000, 0o2000000
RESCAN_S = 30                       # safety net if a device event is missed


class Watch:
    """inotify: the kernel wakes us when a directory changes, so no polling."""

    def __init__(self):
        self.libc = ctypes.CDLL(None, use_errno=True)
        self.fd = self.libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "inotify_init1")
        self.dirs = {}

    def add(self, directory, mask):
        wd = self.libc.inotify_add_watch(self.fd, os.fsencode(directory), mask)
        if wd >= 0:
            self.dirs[wd] = directory
        return wd >= 0

    def read(self):
        """Paths that changed since the last call."""
        try:
            data = os.read(self.fd, 65536)
        except BlockingIOError:
            return []
        out, off = [], 0
        while off + 16 <= len(data):
            wd, _mask, _cookie, size = struct.unpack_from("iIII", data, off)
            name = data[off + 16:off + 16 + size].split(b"\0", 1)[0].decode(errors="replace")
            out.append(os.path.join(self.dirs.get(wd, ""), name))
            off += 16 + size
        return out


def buttons_only(dev):
    """Ask the kernel not to send this client pointer motion: a fast mouse
    would otherwise wake us thousands of times a second for nothing."""
    for etype in (e.EV_REL, e.EV_ABS, e.EV_MSC):
        none = ctypes.create_string_buffer(8)
        try:
            fcntl.ioctl(dev.fd, EVIOCSMASK, struct.pack("IIQ", etype, len(none), ctypes.addressof(none)))
        except OSError:
            pass


def layout_ready():
    """True when the compositor's live keymap can type Vietnamese.

    Without the `tkey:vn` XKB option every Vietnamese character would come
    out as the plain letter of its key, so the daemon must not start.
    Returns None when it cannot tell (no Xwayland to ask).
    """
    display = os.environ.get("DISPLAY")
    if not display:
        return None
    try:
        out = subprocess.run(["xkbcomp", display, "-"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not out:
        return None
    return "ecircumflexacute" in out or "U1EBF" in out.upper()


def is_keyboard(dev):
    keys = dev.capabilities().get(e.EV_KEY, [])
    return dev.name != NAME and e.KEY_A in keys and e.KEY_SPACE in keys


def is_pointer(dev):
    return e.BTN_LEFT in dev.capabilities().get(e.EV_KEY, [])


class Daemon:
    tray = None              # child process showing the VN icon
    blocked = False          # the focused window is on the off list
    focus_path = None        # file the tkey-focus shell extension writes
    focus = None             # its last content
    off_in = TERMINALS

    def __init__(self, args):
        self.args = args
        self.engine = Engine(args.method, args.new_style, restore=args.restore_english)
        self.enabled = True
        self.caps = False
        self.held = set()        # physical modifier keys down
        self.swallowed = set()   # presses we consumed; drop their release
        self.down = set()        # keys currently pressed on the virtual keyboard
        self.combo = False       # Ctrl+Shift+Alt pressed with nothing else: toggle on release
        self.wake_r = None       # readable when a signal arrived
        self.want_toggle = False
        self.off_in = tuple(n for n in args.off_in.lower().split(",") if n)
        self.focus_path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "tkey-focus")
        self.keyboards = {}
        self.pointers = {}
        self.ui = UInput(
            {e.EV_KEY: OUT_KEYS, e.EV_LED: [e.LED_CAPSL, e.LED_NUML, e.LED_SCROLLL]},
            name=NAME,
        )

    # ---- output ----------------------------------------------------------

    def key(self, code, value):
        (self.down.add if value else self.down.discard)(code)
        self._write(code, value)

    def _write(self, code, value):
        self.ui.write(e.EV_KEY, code, value)
        self.ui.syn()
        if self.args.delay_us:
            time.sleep(self.args.delay_us / 1e6)

    def tap(self, code):
        self.key(code, 1)
        self.key(code, 0)

    def rewrite(self, backspaces, text):
        """Delete `backspaces` characters, then type `text`, as one burst."""
        # Fast typing leaves earlier keys physically down. The kernel drops a
        # press of a key that is already down, so let go of them all first.
        for k in [k for k in self.down if k not in MODS]:
            self.key(k, 0)
        shifts = [k for k in self.held if k in SHIFTS]
        for k in shifts:
            self.key(k, 0)
        for _ in range(backspaces):
            self.tap(KEY_BACKSPACE)
        for ch in text:
            code, shift, l3, l5 = plan(ch, self.caps)
            mods = [m for m, on in ((e.KEY_LEFTSHIFT, shift), (KEY_LVL3, l3), (KEY_LVL5, l5)) if on]
            for m in mods:
                self.key(m, 1)
            self.tap(code)
            for m in reversed(mods):
                self.key(m, 0)
        for k in shifts:
            self.key(k, 1)

    # ---- input -----------------------------------------------------------

    def on_key(self, code, value):
        if value == 2:                      # autorepeat: the app repeats on its own
            if code not in MODS:
                self.engine.reset()
            return
        if value == 0:
            self.held.discard(code)
            if self.combo and code in HOTKEY:
                self.combo = False
                self.toggle()
            if code in self.swallowed:
                self.swallowed.discard(code)
                return
            self.key(code, 0)
            return

        if code in MODS:
            self.held.add(code)
            self.combo = (
                code in HOTKEY
                and all(self.held & group for group in (SHIFTS, CTRLS, ALTS))
                and not (self.held - HOTKEY - {e.KEY_CAPSLOCK})
            )
            self.key(code, 1)
            return
        self.combo = False
        self.check_focus()

        if code == e.KEY_ESC and SHIFTS <= self.held:
            print("panic key: both Shifts + Esc", flush=True)
            raise SystemExit(0)

        if not self.enabled or self.blocked or self.held & BLOCKERS:
            self.engine.reset()
            self.key(code, 1)
            return

        if code == KEY_BACKSPACE:
            old = self.engine.render()
            self.key(code, 1)
            new = self.engine.backspace()
            self.fix(old[:-1], new)
            return

        ch = self.char_of(code)
        if ch is None:
            self.engine.reset()
            self.key(code, 1)
            return

        old = self.engine.render()
        new = self.engine.feed(ch)
        if new == old + ch:
            self.key(code, 1)
        else:
            self.swallowed.add(code)
            self.fix(old, new)

    def char_of(self, code):
        shift = bool(self.held & SHIFTS)
        if code in LETTER_OF:
            ch = LETTER_OF[code]
            return ch.upper() if shift != self.caps else ch
        if code in DIGIT_OF and not shift and self.engine.method == "vni":
            return DIGIT_OF[code]
        return None

    def fix(self, shown, wanted):
        """The screen shows `shown`; make it show `wanted`."""
        if shown == wanted:
            return
        backspaces, text = edit(shown=shown, wanted=wanted)
        self.rewrite(backspaces=backspaces, text=text)

    def check_focus(self):
        """Read which application has the keyboard; stay off in terminals."""
        if not self.focus_path:
            return
        try:
            with open(self.focus_path) as f:
                focus = f.read().strip().lower()
        except OSError:
            focus = ""              # no extension (or lock screen): never block
        if focus == self.focus:
            return
        self.focus = focus
        self.engine.reset()         # another window: the old word is not ours
        blocked = any(name in focus for name in self.off_in)
        if blocked != self.blocked:
            self.blocked = blocked
            self.tell_tray()

    def toggle(self):
        self.enabled = not self.enabled
        self.engine.reset()
        if not self.tell_tray():
            self.notify()

    def notify(self):
        label = "Tiếng Việt" if self.enabled else "English"
        try:
            subprocess.Popen(
                ["notify-send", "-t", "700", "-h", "string:x-canonical-private-synchronous:tkey",
                 "-h", "int:transient:1", f"tkey: {label}"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError:
            pass

    # ---- tray ------------------------------------------------------------

    def start_tray(self):
        """The icon lives in a child process; it signals back to toggle or quit."""
        try:
            self.tray = subprocess.Popen([sys.executable, "-m", "tkey.tray", str(os.getpid())],
                                         stdin=subprocess.PIPE)
        except OSError:
            self.tray = None
        self.tell_tray()

    def tell_tray(self):
        """Send the state to the icon. False when there is no icon to show it."""
        if not self.tray or self.tray.poll() is not None:
            return False
        try:
            self.tray.stdin.write(b"1\n" if self.enabled and not self.blocked else b"0\n")
            self.tray.stdin.flush()
        except OSError:
            return False
        return True

    def watch_signals(self):
        self.wake_r, wake_w = os.pipe()
        os.set_blocking(self.wake_r, False)
        os.set_blocking(wake_w, False)
        signal.set_wakeup_fd(wake_w)
        signal.signal(signal.SIGUSR1, lambda *_: setattr(self, "want_toggle", True))
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    # ---- devices ---------------------------------------------------------

    def scan(self):
        for path in evdev.list_devices():
            if path in self.keyboards or path in self.pointers:
                continue
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            if is_keyboard(dev):
                deadline = time.time() + 5
                while dev.active_keys() and time.time() < deadline:
                    time.sleep(0.02)        # never grab with a key still down
                if e.LED_CAPSL in dev.leds():
                    self.caps = True
                dev.grab()
                self.keyboards[path] = dev
                print(f"grabbed {path} {dev.name}", flush=True)
            elif is_pointer(dev):
                buttons_only(dev)
                self.pointers[path] = dev
            else:
                dev.close()

    def drop(self, path):
        dev = self.keyboards.pop(path, None) or self.pointers.pop(path, None)
        if dev:
            try:
                dev.close()
            except OSError:
                pass

    def on_led(self):
        """The compositor sets LEDs on the virtual keyboard; mirror them."""
        data = os.read(self.ui.fd, EVENT.size * 16)
        for off in range(0, len(data) - EVENT.size + 1, EVENT.size):
            _, _, etype, code, value = EVENT.unpack_from(data, off)
            if etype != e.EV_LED:
                continue
            if code == e.LED_CAPSL:
                self.caps = bool(value)
            for dev in self.keyboards.values():
                try:
                    dev.set_led(code, value)
                except OSError:
                    pass

    def watch_files(self):
        """Wake on a focus change or a new input device. None if inotify fails."""
        try:
            watch = Watch()
        except OSError:
            return None
        if self.focus_path:
            watch.add(os.path.dirname(self.focus_path), IN_CLOSE_WRITE | IN_MOVED_TO | IN_DELETE)
        # IN_ATTRIB: udev grants our access a moment after the node appears.
        watch.add("/dev/input", IN_CREATE | IN_ATTRIB)
        return watch

    def run(self):
        self.scan()
        if not self.keyboards:
            sys.exit("no readable keyboard: run install.sh for the udev rule")
        stop_at = time.time() + self.args.timeout if self.args.timeout else None
        watch = self.watch_files()
        period = RESCAN_S if watch else 1
        next_scan = time.time() + period
        led_fd = self.ui.fd
        extra = [led_fd] + ([self.wake_r] if self.wake_r is not None else []) + ([watch.fd] if watch else [])
        self.check_focus()
        while True:
            now = time.time()
            if stop_at and now > stop_at:
                raise SystemExit(f"--timeout {self.args.timeout}s reached")
            fds = {d.fd: (p, d) for p, d in list(self.keyboards.items()) + list(self.pointers.items())}
            wait = max(0, min(next_scan, stop_at or next_scan) - now)
            ready, _, _ = select.select(list(fds) + extra, [], [], wait)
            if watch and watch.fd in ready:
                changed = watch.read()
                if self.focus_path in changed:
                    self.check_focus()
                if any(c.startswith("/dev/input/event") for c in changed):
                    next_scan = 0
                ready.remove(watch.fd)
            elif not watch:
                self.check_focus()
            for fd in ready:
                if fd == self.wake_r:
                    os.read(fd, 64)
                    if self.want_toggle:
                        self.want_toggle = False
                        self.toggle()
                    continue
                if fd == led_fd:
                    self.on_led()
                    continue
                path, dev = fds[fd]
                try:
                    events = list(dev.read())
                except OSError:
                    self.drop(path)
                    continue
                for ev in events:
                    if ev.type != e.EV_KEY:
                        continue
                    if path in self.pointers:
                        if ev.value == 1:
                            self.engine.reset()     # a click may move the caret
                    elif ev.code in OUT_SET:
                        self.on_key(ev.code, ev.value)
            if time.time() >= next_scan:
                next_scan = time.time() + period
                self.scan()

    def close(self):
        for dev in self.keyboards.values():
            try:
                dev.ungrab()
            except OSError:
                pass
        self.ui.close()
        if self.tray and self.tray.poll() is None:
            self.tray.terminate()


def main():
    ap = argparse.ArgumentParser(prog="tkey")
    ap.add_argument("--method", choices=("vni", "telex"), default=os.environ.get("TKEY_METHOD", "vni"))
    ap.add_argument("--new-style", action="store_true", help="hoà, thuỷ instead of hòa, thủy")
    ap.add_argument("--restore-english", action="store_true")
    ap.add_argument("--timeout", type=float, default=0, help="exit after N seconds (safe first runs)")
    ap.add_argument("--delay-us", type=int, default=0, help="pause between synthetic key events")
    ap.add_argument("--skip-layout-check", action="store_true")
    ap.add_argument("--off-in", default=os.environ.get("TKEY_OFF_IN", ",".join(TERMINALS)),
                    help="comma list: tkey stays off when the focused window's app id contains one of these")
    ap.add_argument("--no-tray", action="store_true", help="no VN icon in the top bar")
    args = ap.parse_args()
    ready = layout_ready()
    if ready is False and not args.skip_layout_check:
        sys.exit("the `tkey:vn` keyboard option is not active, so Vietnamese characters\n"
                 "would come out as plain letters. Run ./install.sh, then try again.")
    if ready is None:
        print("warning: could not read the live keymap; continuing", flush=True)
    daemon = Daemon(args)
    daemon.watch_signals()
    if not args.no_tray:
        daemon.start_tray()
    try:
        daemon.run()
    except KeyboardInterrupt:
        pass
    finally:
        daemon.close()


if __name__ == "__main__":
    main()
