# Contributing

## Features

Feel free to propose PRs and suggest new features or improvements.

## Translations

English source strings live in `English` in
`src/better_control/core/translations.py`. Translations live in
`src/better_control/locale/<code>/LC_MESSAGES/better_control.po` and are
compiled to `.mo` files by `scripts/update_translations.py`. Both the `.po`
sources and the compiled `.mo` files are committed. The compile and update
commands need GNU gettext (`msgfmt` and `msgmerge`); the check command only
needs Python.

To add or change a string:

1. Add or edit the value in `English`.
2. Regenerate the template and merge it into every catalog:

   ```sh
   make translations-update
   ```

   This runs `msgmerge`, so new strings are added as untranslated entries.
3. Translate the `msgstr` values in the `.po` files.
4. Compile and validate:

   ```sh
   make translations
   make translations-check
   ```

To add a language:

1. Add the language code and native name to `LANGUAGES` in
   `core/translations.py`.
2. Copy an existing catalog to
   `locale/<code>/LC_MESSAGES/better_control.po`, update its `Language`
   header, and translate the entries.
3. Run `make translations` and `make translations-check`.

Keep the `{placeholders}` in each `msgstr` identical to the English `msgid`;
the check target rejects mismatches.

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
