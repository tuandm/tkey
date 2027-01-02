# Changelog

Changes that users notice, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2027-01-01

### Added

- Linux: Vietnamese input on Wayland for VNI and Telex, with a tray icon, an installer, and a GNOME extension that keeps tkey off in terminals.
- macOS: the same engine with a menu bar item, an installer that starts tkey at login, and a self-test.
- macOS: choose VNI or Telex and the new tone style from the menu bar. Both choices are remembered.
- `--restore-english`: puts back the typed keys when a word cannot be Vietnamese, such as `web` or `meeting`. Off by default.
- Telex: `uw` followed by `o` gives `ươ`, so `nguwoif` gives `người`.

### Fixed

- macOS: fast typing no longer drops spaces or doubles vowels.
- macOS: changing to another app starts a new word, also after a swipe between Spaces.
- macOS: running the installer again no longer fails with `Bootstrap failed: 5`.
- With `--restore-english`, a word accepts tones again after backspace removes a typo.
