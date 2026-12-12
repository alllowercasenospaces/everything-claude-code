import plistlib

from lofbridge.config import Config, load_config
from lofbridge.launchd import POWER_ADVICE, install_script, render_plist


def parsed(cfg=None):
    return plistlib.loads(render_plist(cfg or Config(), "/etc/lofbridge.yaml", python="/usr/bin/python3"))


def test_the_plist_is_valid_and_wraps_the_run_in_caffeinate():
    d = parsed()
    assert d["Label"] == "local.lofbridge"
    assert d["ProgramArguments"] == ["/usr/bin/caffeinate", "-i", "-m", "-s", "/usr/bin/python3", "-m", "lofbridge",
                                     "run", "--once", "--config", "/etc/lofbridge.yaml"]
    assert d["StartInterval"] == 900 and d["RunAtLoad"] is True and d["KeepAlive"] is False
    assert d["ExitTimeOut"] == 60 and d["Nice"] == 10
    assert "/opt/homebrew/bin" in d["EnvironmentVariables"]["PATH"]  # launchd's own PATH would not find ffmpeg


def test_keep_awake_can_be_turned_off_and_flags_changed():
    d = parsed(load_config({"macos": {"keep_awake": False}}))
    assert d["ProgramArguments"][0] == "/usr/bin/python3"
    d = parsed(load_config({"macos": {"caffeinate_flags": ["-i"]}}))
    assert d["ProgramArguments"][:3] == ["/usr/bin/caffeinate", "-i", "/usr/bin/python3"]


def test_logs_land_in_the_state_directory_and_no_secrets_are_added():
    cfg = load_config({"paths": {"state_dir": "/var/lofbridge"}, "macos": {"env": {"ENTE_CLI_HOME": "/var/ente"}}})
    d = parsed(cfg)
    assert d["StandardOutPath"] == "/var/lofbridge/logs/launchd.out.log"
    assert d["EnvironmentVariables"]["ENTE_CLI_HOME"] == "/var/ente"
    assert set(d["EnvironmentVariables"]) == {"PATH", "ENTE_CLI_HOME"}


def test_install_script_uses_the_gui_domain_and_never_runs_anything_itself():
    text = install_script(Config(), "~/Library/LaunchAgents/local.lofbridge.plist")
    assert "launchctl bootstrap gui/$(id -u)" in text and "launchctl kickstart -k gui/$(id -u)/local.lofbridge" in text
    assert "bootout" in text and "sudo" not in text


def test_power_advice_states_the_lid_and_filevault_limits():
    assert "lid" in POWER_ADVICE.lower() and "FileVault" in POWER_ADVICE and "Local Network" in POWER_ADVICE
