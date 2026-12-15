"""Command line: upgrade-all install | run | status | steps | password | grant-access | step | uninstall | sample-report

Copyright (c) 2026 Simon Eckmiller. MIT License.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, agent, run, steps
from .config import Config, Paths


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="upgrade-all", description="Simon says: upgrade all! "
                                     "Keeps your Mac up to date with topgrade, unattended, and reports what happened.")
    parser.add_argument("--version", action="version", version="upgrade-all " + __version__)
    commands = parser.add_subparsers(dest="command", required=True)
    install = commands.add_parser("install", help="copy the program and set up the background job")
    install.add_argument("--no-agent", action="store_true", help="do not set up the LaunchAgent")
    install.add_argument("--no-app", action="store_true", help="start python directly instead of Upgrade All.app")
    install.add_argument("--password", action="store_true",
                         help="ask once for the Mac password and keep it in the keychain (casks with admin rights)")
    install.add_argument("--hooks", type=Path, help="copy the extra steps from this folder into the hooks folder")
    commands.add_parser("password", help="keep (again) the Mac password in the keychain, for casks with admin rights")
    one = commands.add_parser("step", help="run one topgrade step now, in the foreground (used by grant-access)")
    one.add_argument("name")
    commands.add_parser("run", help="update now (this is what the background job runs)")
    commands.add_parser("status", help="show the background job and the last run")
    switches = commands.add_parser("steps", help="list the topgrade steps, or switch one on or off (disable_steps)")
    which = switches.add_mutually_exclusive_group()
    which.add_argument("--on", metavar="STEP", help="take a switched-off step back in")
    which.add_argument("--off", metavar="STEP", help="leave a step out from the next run on")
    switches.add_argument("--json", action="store_true", help="print the list as JSON")
    access = commands.add_parser("grant-access", help="let macOS ask again for access for the current topgrade")
    access.add_argument("step", nargs="?", default="", help="topgrade step to run, e.g. skills or node")
    remove = commands.add_parser("uninstall", help="unload the background job and move the program to the Trash")
    remove.add_argument("--logs", action="store_true", help="move logs and reports to the Trash too")
    sample = commands.add_parser("sample-report", help="write a report with made-up data (for screenshots)")
    sample.add_argument("file", type=Path)
    sample.add_argument("--language", default="en")
    args = parser.parse_args(argv)

    paths, home = Paths.default(), Path.home()
    if args.command == "install":
        return agent.install(paths, home, Path(__file__).resolve().parent, with_agent=not args.no_agent,
                             with_app=not args.no_app, password=args.password, hooks=args.hooks)
    if args.command == "password":
        return agent.set_password(paths)
    if args.command == "step":
        return run.one_step(paths, args.name)
    if args.command == "run":
        return run.main(paths)
    if args.command == "status":
        return agent.status(paths, home)
    if args.command == "steps":
        return steps.main(paths, on=args.on, off=args.off, as_json=args.json)
    if args.command == "grant-access":
        return agent.grant_access(paths, Config.load(paths.config), args.step)
    if args.command == "uninstall":
        return agent.uninstall(paths, home, logs_too=args.logs)
    if args.command == "sample-report":
        from .sample import write_sample
        write_sample(args.file, args.language)
        print(args.file)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
