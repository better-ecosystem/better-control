#!/usr/bin/env python3

from pathlib import Path
import subprocess

from better_control.core.logger import LogLevel, Logger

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


def get_hyprland_displays() -> dict:
    """Get current displays and their transforms from hyprctl monitors
    Returns:
        dict: Dictionary with display names as keys and transforms as values for each display
    """
    try:
        result = subprocess.run(["hyprctl", "monitors"], capture_output=True, text=True)
        if result.returncode != 0:
            return {}
            
        displays = {}
        current_display = None

        for line in result.stdout.split('\n'):
            line = line.strip()
            if line.startswith('Monitor'):
                current_display = line.split()[1]
                displays[current_display] = {}

            elif current_display:
                if 'transform:' in line:
                    transform = int(line.split(':')[1].strip())
                    displays[current_display]['transform'] = transform
                elif 'scale:' in line:
                    scale = float(line.split(':')[1].strip())
                    displays[current_display]['scale'] = scale
                elif '@' in line and 'x' in line and 'at ' in line:
                    res_part = line.split('@')[0].strip()
                    width, height = map(int, res_part.split('x'))
                    displays[current_display]['resolution'] = {'width': width, 'height': height}

                    # Get refresh rate
                    refresh_part = line.split('@')[1].split(' at ')[0].strip()
                    refresh = int(float(refresh_part))
                    displays[current_display]['refresh_rate'] = refresh

                if ' at ' in line:
                        pos_part = line.split(' at ')[1].strip()
                        pos_x, pos_y = map(int, pos_part.split('x'))
                        displays[current_display]['position'] = {'x': pos_x, 'y': pos_y}

        return displays
    except Exception as e:
        print(f"Error getting Hyprland displays: {e}")
        return {}
    
def set_hyprland_transform(logging: Logger, display: str, orientation: str) -> bool:
    """Set display transform in Hyprland

    Args:
        display: Display name (e.g. 'eDP-1')
        orientation: Desired orientation ('normal: 0', 'right:1 ', 'inverted: 2', 'left: 3')
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        displays = get_hyprland_displays()
        if display not in displays:
            logging.log(LogLevel.Error, f"Display '{display}' not found")
            return False

        info = displays[display]
        
        resolution = info['resolution']
        refresh = info['refresh_rate']
        scale = info.get('scale', 1.0)
        if 'position' not in info:
            position = {'x': 0, 'y': 0}  # Default position
            logging.log(LogLevel.Warn, f"Position information missing for display '{display}', using (0,0)")
        else:
            position = info['position']
        current_transform = info.get('transform', 0)
        transform_map = {
            "normal": 0,
            "90°": 1,
            "180°": 2,
            "270°": 3,
            "flip": 4,
            "flip-vertical": 5,
            "flip-90°": 6,
            "flip-270°": 7,
            "rotate-ccw": (current_transform + 1) % 4,
            "rotate-cw": (current_transform - 1) % 4,
            "flip-ccw": ((current_transform + 1) % 4) + 4 if current_transform >= 4 else current_transform,
            "flip-cw": ((current_transform - 1) % 4) + 4 if current_transform >= 4 else current_transform
        }
        
        if orientation.lower() in ["rotate-cw", "rotate-ccw", "flip-cw", "flip-ccw"]:
            transform = transform_map[orientation.lower()]
        else:
            transform = transform_map.get(orientation.lower(), 0)

        pos_str = f"{position['x']}x{position['y']}"
        # hyprctl command to transform display
        # Legacy (.conf) parser syntax; Lua-parser Hyprland rejects `keyword`
        # with "keyword can't work with non-legacy parsers", handled below.
        cmd = [
            "hyprctl",
            "keyword",
            f"monitor {display},{resolution['width']}x{resolution['height']}@{refresh},"
            f"{pos_str},{scale},transform,{transform}"
        ]

        logging.log(LogLevel.Info, f"Running command: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)

        output = (result.stdout or "") + (result.stderr or "")
        if "non-legacy parsers" in output:
            logging.log(LogLevel.Info, "Lua Hyprland config detected, applying monitor change via eval")
            lua_code = (
                "hl.monitor({ "
                f'output = "{display}", '
                f'mode = "{resolution["width"]}x{resolution["height"]}@{refresh}", '
                f'position = "{pos_str}", '
                f"scale = {scale}, "
                f"transform = {transform} "
                "})"
            )
            result = subprocess.run(
                ["hyprctl", "eval", lua_code],
                capture_output=True,
                text=True,
                check=False,
            )
            output = (result.stdout or "") + (result.stderr or "")

        if result.returncode != 0:
            logging.log(LogLevel.Error, f"Command failed with: {output.strip()}")
            return False
        return True

    except Exception as e:
        print(f"Error setting Hyprland transform: {e}")
        return False


def get_hyprland_rotation():
    try:
        result = subprocess.run(["hyprctl", "monitors"], capture_output=True, text=True)
        output = result.stdout

        for line in output.splitlines():
            if "transform:" in line:
                transform_value = int(line.strip().split(":")[1].strip())
                transform_map = {
                    0: "normal",
                    1: "90°",
                    2: "180°",
                    3: "270°",
                    4: "flip",
                    5: "flip-vertical",
                    6: "flip-90°",
                    7: "flip-270°"
                }
                return transform_map.get(transform_value, f"unknown ({transform_value})")
    except Exception as e:
        return f"Error: {e}"