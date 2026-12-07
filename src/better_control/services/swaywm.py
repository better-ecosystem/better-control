#!/usr/bin/env python3

from pathlib import Path
import subprocess

from better_control.core.logger import LogLevel

CONFIG_FILES = [
    Path.home() / ".config/sway/config",
    Path.home() / ".config/sway/autostart"
]

def get_sway_startup_apps(logger=None):
    """Get apps started with exec in Sway."""
    startup_apps = {}
    for sway_config in CONFIG_FILES:
        if sway_config.exists():
            try:
                lines = sway_config.read_text(encoding="utf-8").splitlines(keepends=True)
            except OSError as error:
                if logger is not None:
                    logger.log(LogLevel.Warn, f"Could not read {sway_config}: {error}")
                continue
            for i, line in enumerate(lines):
                stripped = line.strip()
                # this is a workaround for sway files
                if (stripped.startswith("exec") or
                    stripped.startswith("# exec") or
                    stripped.startswith("#exec") or
                    stripped.startswith("exec_always") or
                    stripped.startswith("#exec_always") or
                    stripped.startswith("# exec_always")):
                    
                    enabled = not stripped.startswith("#")
                    cleared_line = stripped.lstrip("#").strip()
                    
                    parts = cleared_line.split(None, 1)
                    if len(parts) <= 1:
                        continue
                    command = parts[1].strip().strip('"')
                    if command:
                        startup_apps[command] = {
                            "name": command,
                            "type": "sway",
                            "path": sway_config,
                            "line_index": i,
                            "enabled": enabled
                        }
    return startup_apps

def toggle_sway_startup(command, logger=None):
    """Toggle a startup command in the Sway configuration."""
    apps = get_sway_startup_apps(logger)
    if command not in apps:
        if logger is not None:
            logger.log(LogLevel.Warn, f"Command '{command}' not found in Sway autostart apps")
        return False

    app_info = apps[command]
    config_path = app_info["path"]
    try:
        lines = config_path.read_text(encoding="utf-8").splitlines(keepends=True)
        index = app_info["line_index"]
        if app_info["enabled"]:
            lines[index] = f"# {lines[index].strip()}\n"
        else:
            lines[index] = lines[index].lstrip("# ").strip() + "\n"
        config_path.write_text("".join(lines), encoding="utf-8")
        subprocess.run(["swaymsg", "reload"], check=False, capture_output=True)
        return True
    except (OSError, IndexError) as error:
        if logger is not None:
            logger.log(LogLevel.Error, f"Could not toggle Sway autostart entry: {error}")
        return False

def set_better_control_floating_rule(logger=None):
    """Ask Sway to float the Better Control window."""
    try:
        subprocess.run(
            [
                "swaymsg",
                "for_window",
                '[app_id="^(better-control|better_control\\.py)$"]',
                "floating",
                "enable",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as error:
        if logger is not None:
            logger.log(LogLevel.Warn, f"Could not set Sway window rule: {error}")
