#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Create a matching Windows .cmd launcher and macOS .command launcher for one action of this kit.

The version, build id and allowed options come from open_gate_apply.py, so a new launcher starts out in step with the kit.

    python tools/new_launcher.py my_action --title "A7 IV my action" --what "what it does" --args="--nr-off-only"
"""
import argparse
import importlib.util
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPLY = ROOT / "windows/tools/camera_tests/CT6_memory_read_check/open_gate_apply.py"
SPDX = "SPDX-License-Identifier: GPL-3.0-only. Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>"
HOW = "Writes TEMPORARY settings into the camera's memory. A cold boot (battery out for 10 seconds) returns it to stock."


def load_apply():
    spec = importlib.util.spec_from_file_location("open_gate_apply", str(APPLY))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def validate_args(args):
    known = load_apply().KNOWN_OPTIONS
    bad = [a for a in args if a not in known]
    if bad:
        raise ValueError("not an option of this kit: %s" % " ".join(bad))


def render_windows(title, what, args, version, build, how=HOW):
    flags = (" ".join(args) + " ") if args else ""
    return "\n".join([
        "@echo off",
        "rem " + SPDX,
        'set "VERSION=%s"' % version,
        "title %s - kit %%VERSION%%" % title,
        "rem %s" % what,
        "rem %s" % how,
        'cd /d "%~dp0"',
        "echo ==== %s, kit %%VERSION%% ====" % title,
        "echo A7 IV open gate test kit %s (build %s) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern" % ("%VERSION%", build),
        "echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.",
        'if not exist ".venv\\Scripts\\python.exe" (',
        "  echo Python environment missing: run setup.cmd first.",
        "  pause",
        "  exit /b 1",
        ")",
        '".venv\\Scripts\\python.exe" -I -B "tools\\camera_tests\\CT6_memory_read_check\\open_gate_apply.py" %s%%*' % flags,
        "echo.",
        "echo (%s, kit %%VERSION%%, finished)" % title,
        "pause",
    ]) + "\n"


def render_macos(title, what, args, version, build, how=HOW):
    flags = (" ".join(args) + " ") if args else ""
    return "\n".join([
        "#!/bin/bash",
        "# " + SPDX,
        "# " + what,
        "# " + how,
        'VERSION="%s"' % version,
        "printf '\\033]0;%%s\\007' \"%s - kit $VERSION\"" % title,
        'echo "==== %s, kit $VERSION ===="' % title,
        'echo "A7 IV open gate test kit $VERSION (build %s) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern"' % build,
        'echo "GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk."',
        'cd "$(dirname "$0")" || exit 1',
        'exec "$PWD/run.sh" %s"$@"' % flags,
    ]) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("name", help="launcher name without extension (lowercase letters, digits and underscores)")
    parser.add_argument("--title", required=True, help="window title, without the kit version")
    parser.add_argument("--what", required=True, help="one line: what this launcher does")
    parser.add_argument("--how", default=HOW, help="one line: effect and how to undo it")
    parser.add_argument("--args", default="", help='options for open_gate_apply.py in quotes, for example --args="--nr-off-only"')
    parser.add_argument("--force", action="store_true", help="overwrite files that already exist")
    a = parser.parse_args()

    if not re.fullmatch(r"[a-z0-9_]+", a.name):
        raise SystemExit("Bad launcher name %r: use lowercase letters, digits and underscores only." % a.name)
    try:
        args = shlex.split(a.args)
    except ValueError as exc:
        raise SystemExit("Could not read --args: %s" % exc)
    try:
        validate_args(args)
    except ValueError as exc:
        raise SystemExit(str(exc))
    mod = load_apply()
    windows = ROOT / "windows" / (a.name + ".cmd")
    macos = ROOT / "macos" / (a.name + ".command")
    for path in (windows, macos):
        if path.exists() and not a.force:
            raise SystemExit("%s already exists (use --force to overwrite it)." % path.relative_to(ROOT))
    windows.write_text(render_windows(a.title, a.what, args, mod.KIT_VERSION, mod.KIT_BUILD, a.how), encoding="utf-8", newline="\n")
    macos.write_text(render_macos(a.title, a.what, args, mod.KIT_VERSION, mod.KIT_BUILD, a.how), encoding="utf-8", newline="\n")
    macos.chmod(0o755)
    print("Created %s and %s." % (windows.relative_to(ROOT), macos.relative_to(ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
