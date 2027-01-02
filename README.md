# tkey

A Vietnamese input daemon for Linux that works below the compositor, the way
Unikey works on Windows. No preedit underline, no ibus or fcitx.

## How it works

1. It grabs the real keyboards through evdev.
2. It replays every key through one virtual keyboard (uinput).
3. To fix a word it sends Backspace and the new characters in that same
   stream, so they cannot arrive out of order.
4. Vietnamese characters are typed as real keys: the XKB option `tkey:vn`
   adds the 134 Vietnamese characters on levels 3-8 of a-z, on any layout.
   The daemon refuses to start when the live keymap lacks them.

## Install

The instructions below are for Linux.

Tested on Ubuntu 24.04 with GNOME on Wayland. X11 sessions are not supported.

    git clone https://github.com/tuandm/tkey.git
    cd tkey
    ./install.sh                      # VNI
    TKEY_METHOD=telex ./install.sh    # or Telex

`install.sh` first checks the machine and names any package that is missing.
On Ubuntu:

    sudo apt install python3-evdev python3-gi gir1.2-dbusmenu-glib-0.4 x11-xkb-utils

It asks for sudo once, to write one udev rule. It ends each step with PASS,
FAIL or NOTE. Log out and in once afterwards, so GNOME loads the extension
that keeps tkey off in terminals. Keep the folder where it is: the service
runs from it. `./install.sh uninstall` removes everything.

What it puts on the machine:

| Where | What |
|---|---|
| `~/.config/xkb/` | the `tkey:vn` keyboard option |
| `/etc/udev/rules.d/70-tkey.rules` | lets the logged-in user read keyboards and mice and write `/dev/uinput`. Any program running as you can then read every keystroke. |
| `~/.config/systemd/user/tkey.service` | starts tkey at login |
| `~/.local/share/gnome-shell/extensions/tkey-focus@tkey` | reports the focused app (GNOME only) |

Other desktops (KDE, Sway, Hyprland) and other distros (Fedora, Arch) are not
tested. There `install.sh` installs the files and prints how to add the
`tkey:vn` option by hand; tkey then stays on in terminals too.

## macOS

The macOS port uses CGEventTap to intercept keys and Unicode injection to
write Vietnamese text. Requires Python 3.9 or newer.

    ./install_macos.sh install                         # VNI
    ./install_macos.sh install --method telex --new-style
    ./install_macos.sh uninstall

Add `--restore-english` to install to restore raw keys when a word stops being Vietnamese.

The installer creates a dedicated venv and a LaunchAgent that starts tkey at
login. Keep the repository in place. A failed permission check prints a warning
and installation continues: the check runs under the current terminal and may
differ from the background agent. Grant Accessibility and Input Monitoring to
`~/.local/share/tkey/venv/bin/python` in System Settings. The agent logs
"grant Accessibility and Input Monitoring" and retries every 30 seconds until
granted. Re-running install changes the method and style to the supplied
options. Startup output and errors go to `~/Library/Logs/tkey.log`.

The menu bar shows VN when enabled and EN when disabled. Use its toggle menu
or tap Ctrl+Shift+Alt together, without another key, to toggle Vietnamese.
The icon starts near the right of the menu bar and can be moved with Cmd-drag.
Switch Telex or VNI and new style from the menu bar; both choices are remembered.
Password fields using secure input are not converted.

Run the end-to-end self-test with `python -m tkey.macos --selftest`.
Stop the tkey agent first; the self-test needs Accessibility permission and a free keyboard.

## Use

| Key | Does |
|---|---|
| Ctrl+Shift+Alt (tap, no other key) | Vietnamese on/off |
| both Shift + Esc (Linux only) | stop the daemon |

Options: `--method vni|telex`, `--new-style` (hoà, thuỷ), `--delay-us N` (Linux only).
Opt in with `--restore-english` to restore raw keys when a word stops being Vietnamese.

## Checks

    python3 -m unittest tests.test_engine tests.test_daemon tests.test_against_bamboo
    python3 -m tools.check_xkb
    python3 -m tools.diff_bamboo vni       # every difference from bamboo, key by key

`tests/test_daemon.py` runs key events through the daemon and then through
libxkbcommon, so it proves the text an application would receive.
`tests/test_against_bamboo.py` types every syllable of bamboo's dictionary four
ways in VNI and Telex (19,863 sequences each) and requires the same word.

## Changelog and releases

Every pull request that changes what users notice adds a line under
`## [Unreleased]` in `CHANGELOG.md`, in the group Added, Changed, Fixed or
Removed. Keep each entry on one line: GitHub shows line breaks in release notes.

To release:

1. Choose the version: a fix raises the last number, a new feature the middle one.
2. In `CHANGELOG.md`, add a heading such as `## [0.1.0] - 2027-01-31` directly
   below `## [Unreleased]`, so the entries move under it. Merge that to `main`.
3. Tag that commit. This needs write access to `tuandm/tkey`; a tag pushed to a fork
   does not release here:

       git switch main && git pull
       git tag v0.1.0
       git push origin v0.1.0

The tag starts a workflow that checks the changelog entry, runs the tests on
Ubuntu and macOS, and creates the GitHub release with that entry as its notes.
If a step fails, nothing is released. Follow the run under Actions, `release`.
For a temporary fault choose "Re-run failed jobs". To fix the code or the
changelog, merge the fix, remove the tag with `git push --delete origin v0.1.0`
and `git tag -d v0.1.0`, then do step 3 again. A tag with a hyphen, such as
`v0.2.0-rc.1`, becomes a pre-release and may use the Unreleased entries.

## Known limits

- It knows the focused application (GNOME only), not the field. Turn it off for passwords.
- A mouse click resets the current word; a touchpad tap or touch does not.
- No spell check beyond the syllable shape; no macros.
- Mid-word, with the tone typed before the final consonant, bamboo shows
  "muố" as "múô" for one keystroke; tkey shows "muố". The finished word is equal.

## Tray icon and autostart

`./install.sh` writes `~/.config/systemd/user/tkey.service` and enables it, so
tkey starts at every login. The daemon starts `tkey.tray`, a VN icon in the top
bar (needs the AppIndicator shell extension, on by default in Ubuntu):

- red with yellow letters = Vietnamese on; grey outline = off
- click = menu (switch, quit); middle click = switch

    systemctl --user status tkey      # is it running
    journalctl --user -u tkey -n 20   # why it stopped
    systemctl --user restart tkey     # after changing the code

## Off in terminals

`shell/tkey-focus@tkey` is a small GNOME Shell extension. It writes the focused
window's application id to `$XDG_RUNTIME_DIR/tkey-focus`. The daemon reads that
file on every key press and stays off (icon grey) when the id contains one of
the names in `--off-in` (default: ghostty, terminal, kitty, ...). A focus
change also starts a new word. Without the extension tkey is on everywhere.

A terminal inside another app (an editor's terminal pane) has that app's id,
so tkey cannot tell it apart.
