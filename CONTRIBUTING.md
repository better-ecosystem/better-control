# Contributing

## Features

Feel free to propose PRs and suggest new features or improvements.

## Translations

Translations live in `src/better_control/core/translations.py`. Every language
class inherits from `English`, so only the strings that differ need to be
defined.

1. Add a class that subclasses `English` and calls `super().__init__()` before
   overriding strings:

   ```python
   class Dutch(English):
       def __init__(self):
           super().__init__()
           self.settings_title = "Instellingen"
   ```

2. Register the language code in `src/better_control/app.py` (`LANGUAGES`) and
   in `src/better_control/core/translations.py` (`get_translations`).

3. Add the language to the combo box in
   `src/better_control/ui/tabs/settings_tab.py`.

4. Run a quick completeness check:

   ```sh
   PYTHONPATH=src python3 - <<'EOF'
   from better_control.core.translations import Dutch, English
   assert not set(vars(English())) - set(vars(Dutch()))
   EOF
   ```

## Versioning

The version is stored in three places:

- `src/better_control/__init__.py` (`__version__`)
- `pyproject.toml` (`project.version`)
- `betterctl.sh` (the version printed by the installer)

Update all three, then run `uv lock` when `uv` is available.

## Running from a checkout

System dependencies are listed in the README. Python runtime dependencies are
declared in `pyproject.toml`. For development:

```sh
uv venv --python /usr/bin/python3
uv sync
uv run better-control
```

Without installing, the source tree also runs with:

```sh
PYTHONPATH=src python3 -m better_control
```
