#!/usr/bin/env python3

from pathlib import Path
import subprocess

from better_control.core.logger import LogLevel

CONFIG_FILES = [
    Path.home() / ".config/hypr/hyprland.conf",
    Path.home() / ".config/hypr/autostart.conf"
        ]

def get_hyprland_startup_apps(logger=None):
    """Retrieve apps started with exec-once in Hyprland."""
    startup_apps = {}
    for hypr_config in CONFIG_FILES:
        if hypr_config.exists():
            try:
                lines = hypr_config.read_text(encoding="utf-8").splitlines(keepends=True)
            except OSError as error:
                if logger is not None:
                    logger.log(LogLevel.Warn, f"Could not read {hypr_config}: {error}")
                continue

            for i, line in enumerate(lines):
                stripped = line.strip()
                if "exec-once" in stripped:
                    enabled = not stripped.startswith("#")
                    
                    cleared_line = stripped.lstrip("#").strip()
                    if "=" in cleared_line:
                        parts = cleared_line.split("=", 1)
                        command = parts[1].strip().strip('"')
                    else:
                        parts = cleared_line.split(None, 1)
                        if len(parts) > 1:
                            command = parts[1].strip().strip('"')
                        else:
                            continue
                    startup_apps[command] = {
                        "name": command,
                        "type": "hyprland",
                        "path": hypr_config,
                        "line_index": i,
                        "enabled": enabled
                    }
    return startup_apps

def toggle_hyprland_startup(command, logger=None):
    """Toggle a startup command in the Hyprland configuration."""
    apps = get_hyprland_startup_apps(logger)
    if command not in apps:
        if logger is not None:
            logger.log(LogLevel.Warn, f"Command '{command}' not found in Hyprland autostart apps")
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
        subprocess.run(["hyprctl", "reload"], check=False, capture_output=True)
        return True
    except (OSError, IndexError) as error:
        if logger is not None:
            logger.log(LogLevel.Error, f"Could not toggle Hyprland autostart entry: {error}")
        return False
    
def set_better_control_floating_rule(logger=None):
    """Best-effort runtime float rule for the better-control window.

    Hyprland 0.55+ with the Lua config parser rejects `hyprctl keyword`
    with "keyword can't work with non-legacy parsers. Use eval.", so fall
    back to `hyprctl eval 'hl.window_rule(...)'` in that case.
    Output is captured so the message never leaks onto the terminal.
    """
    def _log(level, msg):
        if logger is not None:
            try:
                logger.log(level, msg)
            except Exception:
                pass

    try:
        result = subprocess.run(
            ["hyprctl", "keyword", "windowrule", "float on,match:class ^(better-control)$"],
            capture_output=True,
            text=True,
            check=False,
        )
        output = (result.stdout or "") + (result.stderr or "")
        if "non-legacy parsers" in output:
            _log(LogLevel.Info, "Lua Hyprland config detected, setting float rule via eval")
            subprocess.run(
                ["hyprctl", "eval", 'hl.window_rule({ match = { class = "better-control" }, float = true })'],
                capture_output=True,
                text=True,
                check=False,
            )
    except Exception as e:
        _log(LogLevel.Warn, f"Failed to set hyprland window rule: {e}")
