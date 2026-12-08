"""A password dialog for `sudo -A`, so casks that need administrator rights can update unattended.

Homebrew starts every `sudo` with `-A` when SUDO_ASKPASS is set (Library/Homebrew/system_command.rb).
sudo then runs the program named there instead of asking in a terminal. The program written here shows
a macOS dialog with a hidden field and prints the typed text on stdout, where only sudo reads it.
Cancel, or no answer within the time limit, makes it exit 1: sudo fails, the step fails, the run goes on.

Copyright (c) 2026 Simon Eckmiller. MIT License.
"""
from __future__ import annotations

import os
from pathlib import Path

# The prompt comes in as an argument, never pasted into the script text.
SCRIPT = """#!/bin/sh
# Written by Upgrade All on every run. Edits are overwritten.
exec /usr/bin/osascript - "${1:-sudo}" <<'APPLESCRIPT'
on run argv
    set r to display dialog ("Upgrade All needs your password to update a program that changes the system." & return & return & item 1 of argv) default answer "" with hidden answer with title "Upgrade All" with icon caution buttons {"Cancel", "OK"} default button "OK" giving up after %(seconds)d
    if gave up of r then error number -128
    return text returned of r
end run
APPLESCRIPT
"""


def write(path: Path, seconds: int) -> Path:
    """Writes the helper, owner only, and returns its path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(SCRIPT % {"seconds": int(seconds)})
    os.chmod(path, 0o700)
    return path
