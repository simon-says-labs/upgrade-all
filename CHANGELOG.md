# Changelog

All notable changes to Upgrade All. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versioning: [Semantic Versioning](https://semver.org/).

## 1.3.0 - 2026-12-15

### Added
- `upgrade-all steps`: lists the topgrade steps of the last run and the switched-off ones; `--off <id>` and
  `--on <id>` switch a step off and back on (`disable_steps` in `config.json` stays the only place for it), `--json`
  for other programs such as a menu bar app. Only ids from topgrade's step table are accepted; `self_update` stays
  off.

## 1.2.0 - 2026-12-14

### Added
- `Upgrade All.app` (`macos/`): the LaunchAgent starts this small app, and the app starts python, topgrade, brew and
  the hooks as its children. macOS then asks about permissions (external disk, local network, quitting apps) for
  one program that stays the same, instead of for every new topgrade or Ollama version. Built by `install` with
  `swiftc`, or taken ready-made from `macos/Upgrade All.app` (signed release); `--no-app` keeps the old way.
- `install --password` and `upgrade-all password`: the Mac password once, checked with sudo, kept in the login
  keychain and read only by the app (`askpass_keychain`). A password that is no longer accepted is tried once and
  reported (`password_problem` in `state.json`).
- `install --hooks <folder>` copies extra steps into the hooks folder (copies replace older links).
- `upgrade-all step <name>`: one topgrade step in the foreground; `grant-access` runs it through the app.

## 1.1.0 - 2026-12-08

### Fixed
- Works with topgrade 18: `--no-self-update` was removed there and every run stopped with
  "unexpected argument '--no-self-update'". The self-update step is now switched off with `--disable self_update`
  (main run, retry and `grant-access`).
- The first run of a new major topgrade version no longer stops at the "Continue?" question about breaking
  changes, which fails without a terminal: runs set `TOPGRADE_SKIP_BRKC_NOTIFY=true`.

### Added
- Optional password dialog for casks that need administrator rights (`askpass_dialog`, `askpass_timeout_seconds`
  in `config.json`, off by default). Was already in the installed copy since 2026-10-23 but missing from the repo.

## 1.0.0 - 2026-10-06

First public release. Grew out of a personal script that has kept a Mac up to date every three days since
July 2026.

- Unattended topgrade run as a LaunchAgent, with configurable interval.
- Self-correction: topgrade is updated before the run, Homebrew services that still run a removed version are
  restarted, and every failed step is retried once with `--only`.
- Step table built from topgrade's source (`tools/update_steps.py`); the summary is understood in every language
  topgrade prints it in.
- Extra steps as hooks, with OK / skipped / failed and a summary line in the report.
- Self-contained HTML report in English, German, French, Italian and Spanish, light and dark.
- `grant-access` to let macOS ask again for access for a new topgrade version.
- Old runs go to the Trash, never deleted; `uninstall` moves the program to the Trash.
