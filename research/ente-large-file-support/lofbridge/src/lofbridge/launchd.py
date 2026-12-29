"""LaunchAgent generation for macOS. This module only renders text; it never touches launchctl itself."""
from __future__ import annotations

import plistlib
import sys

from .config import Config


def program_arguments(cfg: Config, config_path: str, python: str | None = None) -> list[str]:
    args = [python or sys.executable, "-m", "lofbridge", "run", "--once", "--config", config_path]
    if cfg.macos.keep_awake:
        args = ["/usr/bin/caffeinate", *cfg.macos.caffeinate_flags, *args]
    return args


def render_plist(cfg: Config, config_path: str, python: str | None = None) -> bytes:
    m, paths = cfg.macos, cfg.paths.resolve()
    d = {
        "Label": m.label,
        "ProgramArguments": program_arguments(cfg, config_path, python),
        "StartInterval": m.start_interval_s,
        "RunAtLoad": m.run_at_load,
        "KeepAlive": False,  # StartInterval restarts it; the run lock stops overlapping runs
        "ProcessType": "Standard",
        "Nice": m.nice,
        "ExitTimeOut": m.exit_timeout_s,
        "ThrottleInterval": 60,
        "WorkingDirectory": str(paths["state_dir"]),
        "StandardOutPath": str(paths["logs"] / "launchd.out.log"),
        "StandardErrorPath": str(paths["logs"] / "launchd.err.log"),
        "EnvironmentVariables": {"PATH": m.path, **m.env},
    }
    return plistlib.dumps(d, fmt=plistlib.FMT_XML, sort_keys=True)


def install_script(cfg: Config, plist_path: str) -> str:
    """Shell lines the owner runs once. launchctl bootstrap targets the logged-in user's GUI session."""
    label = cfg.macos.label
    return "\n".join([
        f"mkdir -p {cfg.paths.resolve()['logs']}",
        f"cp lofbridge.plist {plist_path}",
        f"plutil -lint {plist_path}",
        f"launchctl bootstrap gui/$(id -u) {plist_path}",
        f"launchctl kickstart -k gui/$(id -u)/{label}   # start it now",
        f"# stop and remove: launchctl bootout gui/$(id -u)/{label}",
    ]) + "\n"


POWER_ADVICE = """\
Keeping a MacBook working while the screen is locked
 1. Lid OPEN, on AC power, display off or locked: caffeinate -i holds the Mac awake; the LaunchAgent keeps running.
 2. Lid closed needs Apple's closed-display mode: AC power plus an external display and keyboard or mouse.
    caffeinate cannot hold a laptop awake through a lid close.
 3. A LaunchAgent runs only while you are logged in. After a reboot with FileVault, nothing runs until the
    password is typed at the pre-boot screen; use `sudo fdesetup authrestart` for planned restarts.
 4. A LaunchAgent may be refused access to servers on your local network (macOS Local Network privacy). If the
    confirm step cannot reach the Ente server, run `lofbridge run --loop` from Terminal instead.
"""
