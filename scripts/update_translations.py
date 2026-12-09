#!/usr/bin/env python3
"""Maintain the gettext catalogs used by Better Control.

Commands:
    extract  regenerate ``locale/better_control.pot`` from the English strings
    compile  compile every ``.po`` file into a ``.mo`` file (needs msgfmt)
    check    validate keys, placeholders and compiled catalogs
    sync     extract, merge new strings into every catalog, then compile
"""

from __future__ import annotations

import argparse
import ast
import re
import shutil
import subprocess
import sys
from gettext import GNUTranslations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from better_control import __version__
from better_control.core.translations import (
    DEFAULT_LANGUAGE,
    DOMAIN,
    LANGUAGES,
    LOCALE_DIR,
    English,
)

POT_FILE = LOCALE_DIR / f"{DOMAIN}.pot"

PLURAL_FORMS = {
    "en": "nplurals=2; plural=(n != 1);",
    "es": "nplurals=2; plural=(n != 1);",
    "pt": "nplurals=2; plural=(n > 1);",
    "fr": "nplurals=2; plural=(n > 1);",
    "id": "nplurals=1; plural=0;",
    "it": "nplurals=2; plural=(n != 1);",
    "tr": "nplurals=2; plural=(n > 1);",
    "de": "nplurals=2; plural=(n != 1);",
    "ru": (
        "nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : "
        "n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);"
    ),
}

_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


def english_strings() -> dict[str, str]:
    return {
        key: value
        for key, value in vars(English()).items()
        if not key.startswith("_") and isinstance(value, str)
    }


def _quote(value: str) -> str:
    value = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\t", "\\t")
    )
    return f'"{value}"'


def _header(language: str | None = None) -> str:
    lines = [
        'msgid ""',
        'msgstr ""',
        f'"Project-Id-Version: better-control {__version__}\\n"',
        '"Report-Msgid-Bugs-To: https://github.com/better-ecosystem/better-control/issues\\n"',
        '"MIME-Version: 1.0\\n"',
        '"Content-Type: text/plain; charset=UTF-8\\n"',
        '"Content-Transfer-Encoding: 8bit\\n"',
    ]
    if language:
        lines.append(f'"Language: {language}\\n"')
        lines.append(f'"Plural-Forms: {PLURAL_FORMS[language]}\\n"')
    return "\n".join(lines)


def extract() -> None:
    strings = english_strings()
    lines = [
        "# Better Control translation template.",
        "# Generated from the English strings in core/translations.py.",
        "# Do not edit by hand; run scripts/update_translations.py extract.",
        _header(),
    ]
    for key in sorted(strings):
        lines += ["", f"msgctxt {_quote(key)}", f"msgid {_quote(strings[key])}", 'msgstr ""']
    POT_FILE.parent.mkdir(parents=True, exist_ok=True)
    POT_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {POT_FILE.relative_to(ROOT)}")


def _catalogs() -> list[tuple[str, Path, Path]]:
    catalogs = []
    for code in LANGUAGES:
        if code == DEFAULT_LANGUAGE:
            continue
        directory = LOCALE_DIR / code / "LC_MESSAGES"
        catalogs.append(
            (code, directory / f"{DOMAIN}.po", directory / f"{DOMAIN}.mo")
        )
    return catalogs


def compile_catalogs() -> None:
    msgfmt = shutil.which("msgfmt")
    if msgfmt is None:
        raise SystemExit("msgfmt is required; install the gettext package")
    for code, po_file, mo_file in _catalogs():
        if not po_file.is_file():
            raise SystemExit(f"missing catalog: {po_file.relative_to(ROOT)}")
        subprocess.run(
            [msgfmt, "--check-format", "-o", str(mo_file), str(po_file)],
            check=True,
        )
        print(f"compiled {po_file.relative_to(ROOT)}")


def _decode(line: str) -> str:
    value = ast.literal_eval(line)
    if not isinstance(value, str):
        raise TypeError(f"invalid PO string: {line}")
    return value


def parse_po(path: Path) -> dict[str, tuple[str, str]]:
    """Return ``{context: (msgid, msgstr)}`` for a catalog."""
    entries: dict[str, tuple[str, str]] = {}
    context: str | None = None
    msgid: str | None = None
    msgstr: str | None = None
    field: str | None = None

    def flush() -> None:
        nonlocal context, msgid, msgstr, field
        if context is not None and msgid is not None and msgstr is not None:
            entries[context] = (msgid, msgstr)
        context, msgid, msgstr, field = None, None, None, None

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            if not line:
                flush()
            continue
        if line.startswith("msgctxt "):
            flush()
            context, field = _decode(line[8:].strip()), "msgctxt"
        elif line.startswith("msgid "):
            msgid, field = _decode(line[6:].strip()), "msgid"
        elif line.startswith("msgstr "):
            msgstr, field = _decode(line[7:].strip()), "msgstr"
        elif line.startswith('"') and field is not None:
            value = _decode(line)
            if field == "msgctxt":
                context = (context or "") + value
            elif field == "msgid":
                msgid = (msgid or "") + value
            else:
                msgstr = (msgstr or "") + value
        else:
            raise ValueError(f"{path}: unexpected line: {raw_line}")
    flush()
    return entries


def _placeholders(value: str) -> set[str]:
    return set(_PLACEHOLDER.findall(value))


def _is_txt_expression(node: ast.expr) -> bool:
    if isinstance(node, ast.Name):
        return node.id == "txt"
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
        and node.attr == "txt"
    )


def check_ui_keys(strings: dict[str, str]) -> list[str]:
    """Find ``txt.<key>`` accesses whose key is missing from English."""
    errors = []
    for path in (SRC / "better_control").rglob("*.py"):
        if path.name == "translations.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.ctx, ast.Load)
                and _is_txt_expression(node.value)
                and node.attr not in strings
            ):
                errors.append(
                    f"{path.relative_to(ROOT)}:{node.lineno}: unknown translation key {node.attr!r}"
                )
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "getattr"
                and len(node.args) >= 2
                and _is_txt_expression(node.args[0])
                and isinstance(node.args[1], ast.Constant)
                and isinstance(node.args[1].value, str)
                and node.args[1].value not in strings
            ):
                errors.append(
                    f"{path.relative_to(ROOT)}:{node.lineno}: unknown translation key {node.args[1].value!r}"
                )
    return errors


def check_catalogs() -> None:
    strings = english_strings()
    errors: list[str] = check_ui_keys(strings)

    if not POT_FILE.is_file():
        errors.append(f"missing {POT_FILE.relative_to(ROOT)}")
    else:
        template = parse_po(POT_FILE)
        if set(template) != set(strings):
            errors.append("better_control.pot is out of date; run extract")
        for key, (msgid, _) in template.items():
            if key in strings and msgid != strings[key]:
                errors.append(f"pot: English text changed for {key!r}")

    for code, po_file, mo_file in _catalogs():
        if not po_file.is_file():
            errors.append(f"missing {po_file.relative_to(ROOT)}")
            continue
        entries = parse_po(po_file)
        missing = set(strings) - set(entries)
        extra = set(entries) - set(strings)
        if missing:
            errors.append(f"{code}: missing keys: {', '.join(sorted(missing))}")
        if extra:
            errors.append(f"{code}: unknown keys: {', '.join(sorted(extra))}")
        for key, (msgid, msgstr) in entries.items():
            if key not in strings:
                continue
            if msgid != strings[key]:
                errors.append(f"{code}: English text changed for {key!r}")
            if msgstr and _placeholders(msgstr) != _placeholders(strings[key]):
                errors.append(f"{code}: placeholder mismatch for {key!r}")

        if not mo_file.is_file():
            errors.append(f"missing {mo_file.relative_to(ROOT)}; run compile")
            continue
        try:
            with mo_file.open("rb") as handle:
                catalog = GNUTranslations(handle)
        except OSError as error:
            errors.append(f"{code}: cannot read {mo_file.name}: {error}")
            continue
        for key, (msgid, msgstr) in entries.items():
            expected = msgstr or msgid
            actual = catalog.pgettext(key, msgid)
            if actual != expected:
                errors.append(
                    f"{code}: {mo_file.name} is stale for {key!r}; run compile"
                )
                break

    if errors:
        for error in errors:
            print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)
    print(f"checked {len(strings)} strings in {len(LANGUAGES) - 1} catalogs")


def sync() -> None:
    extract()
    msgmerge = shutil.which("msgmerge")
    if msgmerge is None:
        raise SystemExit("msgmerge is required; install the gettext package")
    for _, po_file, _ in _catalogs():
        subprocess.run(
            [msgmerge, "--backup=none", "--update", str(po_file), str(POT_FILE)],
            check=True,
        )
        print(f"merged {po_file.relative_to(ROOT)}")
    compile_catalogs()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("extract", "compile", "check", "sync"),
        help="operation to perform",
    )
    args = parser.parse_args()
    if args.command == "extract":
        extract()
    elif args.command == "compile":
        compile_catalogs()
    elif args.command == "check":
        check_catalogs()
    else:
        sync()


if __name__ == "__main__":
    main()
