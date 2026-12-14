"""Installing, removing and inspecting the LaunchAgent, and asking macOS for access again.

Copyright (c) 2026 Simon Eckmiller. MIT License.
"""
from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import __version__
from .config import AGENT_LABEL, APP_NAME, Config, Paths

PYTHON = "/usr/bin/python3"


def plist_path(home: Path) -> Path:
    return home / "Library" / "LaunchAgents" / (AGENT_LABEL + ".plist")


def agent_plist(paths: Paths, config: Config, python: str = PYTHON, app: Path = None) -> dict:
    """With Upgrade All.app the app is the program launchd starts, and so the program macOS asks about."""
    program = [str(app), "run"] if app else [python, "-m", "upgrade_all", "run"]
    return {
        "Label": AGENT_LABEL,
        "ProgramArguments": program,
        "WorkingDirectory": str(paths.app),
        "EnvironmentVariables": {"PYTHONPATH": str(paths.app), "PYTHONDONTWRITEBYTECODE": "1"},
        "StartInterval": int(float(config.interval_days) * 86400),
        "RunAtLoad": False,
        "ProcessType": "Background",
        "StandardOutPath": str(paths.logs / "launchd.out.log"),
        "StandardErrorPath": str(paths.logs / "launchd.err.log"),
    }


def launchctl(*args) -> int:
    return subprocess.run(["launchctl"] + list(args), capture_output=True).returncode


def to_trash(path: Path, home: Path, name: str) -> None:
    """An older copy goes to the Trash, never deleted."""
    old = home / ".Trash" / ("%s-%s" % (name, datetime.now().strftime("%Y-%m-%d_%H-%M-%S")))
    old.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(old))


def find_app(repo: Path, work: Path, run=subprocess.run) -> Path:
    """A ready-made Upgrade All.app next to the sources (signed release), else one built here, else None."""
    ready = repo / "macos" / APP_NAME
    if (ready / "Contents" / "MacOS" / "upgrade-all").is_file():
        return ready
    build = repo / "macos" / "build.sh"
    if not build.is_file() or not shutil.which("swiftc"):
        return None
    work.mkdir(parents=True, exist_ok=True)
    if run(["/bin/sh", str(build), str(work)]).returncode != 0:
        return None
    built = work / APP_NAME
    return built if built.is_dir() else None


def install_app(paths: Paths, home: Path, app: Path) -> Path:
    """Copies Upgrade All.app to ~/Applications and returns its executable."""
    target = paths.app_bundle
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        to_trash(target, home, "Upgrade All.app")
    # ditto keeps the signature intact (cp -R can lose extended attributes the signature covers).
    if subprocess.run(["ditto", str(app), str(target)]).returncode != 0:
        shutil.copytree(app, target, symlinks=True)
    print("App: %s" % target)
    return paths.app_executable


def read_password(run=subprocess.run) -> str:
    """The Mac password, typed once: in a terminal hidden at the prompt, otherwise in a macOS dialog."""
    if sys.stdin.isatty():
        import getpass
        return getpass.getpass("Password of %s (asked once, kept in your login keychain): " % os.environ.get("USER", "you"))
    script = ('display dialog "Upgrade All updates programs that change the system (for example drivers) without '
              'asking you each time. For that it keeps your Mac password in your login keychain, readable only by '
              'Upgrade All." default answer "" with hidden answer with title "Upgrade All" with icon caution '
              'buttons {"Cancel", "OK"} default button "OK"')
    done = run(["osascript", "-e", script, "-e", "text returned of result"], capture_output=True, text=True)
    return done.stdout.rstrip("\n") if done.returncode == 0 else ""


def check_password(executable: Path, run=subprocess.run) -> bool:
    """sudo with the stored password, through the same askpass path the runs use; forgets the ticket after."""
    env = dict(os.environ, SUDO_ASKPASS=str(executable))
    run(["sudo", "-k"], capture_output=True)
    ok = run(["sudo", "-A", "-v"], env=env, capture_output=True, stdin=subprocess.DEVNULL, timeout=60).returncode == 0
    run(["sudo", "-k"], capture_output=True)
    return ok


def set_password(paths: Paths, run=subprocess.run, password: str = None) -> int:
    """Asks once for the Mac password, keeps it in the keychain (via the app) and checks it with sudo."""
    executable = paths.app_executable
    if not executable.is_file():
        print("Upgrade All.app is not installed (%s); install first." % executable)
        return 2
    password = read_password(run) if password is None else password
    if not password:
        print("No password given; casks that need administrator rights keep failing quietly.")
        return 1
    stored = run([str(executable), "store-password"], input=password + "\n", text=True, capture_output=True)
    if stored.returncode != 0:
        print("Could not keep the password in the keychain: %s" % stored.stderr.strip())
        return 1
    try:
        (paths.support / "askpass.last").unlink()
    except OSError:
        pass
    if not check_password(executable, run):
        run([str(executable), "forget-password"], capture_output=True)
        print("sudo did not accept the password; nothing was kept.")
        return 1
    config = Config.load(paths.config)
    config.askpass_keychain = True
    config.save(paths.config)
    print("Password kept in the login keychain; only Upgrade All reads it.")
    return 0


def install_hooks(paths: Paths, folder: Path) -> list:
    """Copies the executable files of `folder` into the hooks folder (copies, never links: a link to an
    external or cloud disk fails in the background). Returns the names."""
    names = []
    paths.hooks.mkdir(parents=True, exist_ok=True)
    for source in sorted(Path(folder).iterdir()):
        if source.name.startswith(".") or not source.is_file():
            continue
        target = paths.hooks / source.name
        if target.is_symlink():  # an older link: removing the link leaves the file it pointed to untouched
            target.unlink()
        shutil.copy2(str(source), str(target))
        names.append(source.name)
    return names


def install(paths: Paths, home: Path, source: Path, with_agent: bool = True, with_app: bool = True,
            password: bool = False, hooks: Path = None) -> int:
    """Copies the program and Upgrade All.app, keeps an existing config, writes and loads the LaunchAgent."""
    if sys.platform != "darwin" and with_agent:
        print("The LaunchAgent needs macOS. Use --no-agent to install the files only.")
        return 2
    for folder in (paths.support, paths.logs, paths.reports, paths.hooks):
        folder.mkdir(parents=True, exist_ok=True)
    target = paths.app / "upgrade_all"
    if target.exists():  # an older copy of the program: to the Trash, never deleted
        to_trash(target, home, "upgrade-all-app")
    shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    if hooks:
        print("Extra steps: %s" % ", ".join(install_hooks(paths, hooks)))
    executable = None
    if with_app and sys.platform == "darwin":
        app = find_app(source.parent, paths.support / "build")
        if app:
            executable = install_app(paths, home, app)
        else:
            print("Upgrade All.app could not be built (needs swiftc from the Command Line Tools); the background "
                  "job starts python directly, so macOS asks again after updates.")
    if paths.config.exists():
        config = Config.load(paths.config)
        print("Kept settings: %s" % paths.config)
    else:
        config = Config()
        config.save(paths.config)
        print("Settings: %s" % paths.config)
    launcher = paths.support / "upgrade-all"
    launcher.write_text('#!/bin/sh\nPYTHONPATH="%s" exec %s -m upgrade_all "$@"\n' % (paths.app, PYTHON))
    launcher.chmod(0o755)
    print("Command: %s  (link it into your PATH if you like)" % launcher)
    if with_agent:
        plist = plist_path(home)
        plist.parent.mkdir(parents=True, exist_ok=True)
        with open(plist, "wb") as f:
            plistlib.dump(agent_plist(paths, config, app=executable), f)
        domain = "gui/%d" % os.getuid()
        launchctl("bootout", "%s/%s" % (domain, AGENT_LABEL))
        if launchctl("bootstrap", domain, str(plist)) != 0:
            print("Could not load %s" % plist)
            return 1
        launchctl("enable", "%s/%s" % (domain, AGENT_LABEL))
        print("LaunchAgent %s: every %g days" % (AGENT_LABEL, float(config.interval_days)))
    if password and executable:
        code = set_password(paths)
        if code:
            return code
    print("Upgrade All %s installed. Run it now with: %s run" % (__version__, launcher))
    return 0


def uninstall(paths: Paths, home: Path, logs_too: bool = False) -> int:
    """Unloads the agent and moves the program (and on request the logs) to the Trash."""
    launchctl("bootout", "gui/%d/%s" % (os.getuid(), AGENT_LABEL))
    trash = home / ".Trash" / ("upgrade-all-%s" % datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
    trash.mkdir(parents=True, exist_ok=True)
    moved = []
    if paths.app_executable.is_file():
        subprocess.run([str(paths.app_executable), "forget-password"], capture_output=True)
    for path in [plist_path(home), paths.support, paths.app_bundle] + ([paths.logs] if logs_too else []):
        if path.exists():
            shutil.move(str(path), str(trash / path.name))
            moved.append(path)
    print("Moved to the Trash (%s):" % trash)
    for path in moved:
        print("  %s" % path)
    return 0


def status(paths: Paths, home: Path) -> int:
    loaded = launchctl("print", "gui/%d/%s" % (os.getuid(), AGENT_LABEL)) == 0
    print("Upgrade All %s" % __version__)
    print("  LaunchAgent: %s (%s)" % ("loaded" if loaded else "not loaded", plist_path(home)))
    print("  Settings:    %s" % paths.config)
    print("  Hooks:       %s" % paths.hooks)
    print("  Logs:        %s" % paths.logs)
    try:
        state = json.loads(paths.state.read_text())
        print("  Last run:    %s, %s (exit %s)" % (state["started"], state["outcome"], state["exit_code"]))
        print("  Next run:    about %s" % state.get("next_run", "?"))
        print("  Report:      %s" % state["report_file"])
    except (OSError, ValueError, KeyError):
        print("  Last run:    none yet")
    return 0


def grant_access(paths: Paths, config: Config, step: str = "", wait_seconds: int = 120) -> int:
    """Runs one topgrade step as a launchd job, so macOS asks for access for the CURRENT topgrade.

    From a terminal or an editor the app is the responsible process: macOS does not ask and
    topgrade gets no permission of its own.
    """
    topgrade = shutil.which("topgrade", path=os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin")
    if not topgrade:
        print("topgrade was not found.")
        return 2
    if not step:
        try:
            step = (json.loads(paths.state.read_text()).get("access_steps") or [config.access_probe_step])[0]
        except (OSError, ValueError):
            step = config.access_probe_step
    paths.logs.mkdir(parents=True, exist_ok=True)
    log = paths.logs / "grant-access.log"
    log.write_text("")
    label = "%s.grant-access.%d" % (AGENT_LABEL, os.getpid())
    print("topgrade: %s" % os.path.realpath(topgrade))
    print("Running the step %r as a background job. If macOS asks, click Allow." % step)
    if paths.app_executable.is_file():  # the same responsible program as the scheduled runs
        job = [str(paths.app_executable), "step", step]
    else:
        job = ["/usr/bin/env", "TOPGRADE_SKIP_BRKC_NOTIFY=true",
               topgrade, "--yes", "--no-ask-retry", "--disable", "self_update", "--only", step]
    if launchctl("submit", "-l", label, "-o", str(log), "-e", str(log), "--", *job) != 0:
        print("launchctl submit failed.")
        return 2
    from . import summary
    verdict = "unclear"
    for _ in range(max(1, wait_seconds // 5)):
        time.sleep(5)
        content = log.read_text(errors="replace")
        steps = summary.steps(content)
        if steps:
            verdict = "denied" if any(summary.outcome(s) == "failed" for _, s in steps) else "ok"
            break
        if summary.access_denied(content):
            verdict = "denied"
            break
    launchctl("remove", label)  # submitted jobs restart when they end; remove it as soon as we know
    if verdict == "ok":
        print("OK: the step works in the background now.")
        return 0
    if verdict == "denied":
        print("Still denied. If macOS showed a question, click Allow and run this again. Otherwise add this file "
              "under System Settings > Privacy & Security > Full Disk Access:\n  %s" % os.path.realpath(topgrade))
        return 1
    print("No result within %d seconds. Log: %s" % (wait_seconds, log))
    return 2
