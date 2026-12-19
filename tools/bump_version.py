#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
"""Keep the kit version and build id in one place.

The source of truth is KIT_VERSION and KIT_BUILD in open_gate_apply.py. This script checks that every launcher,
ct1_common.py and desktop/kit_options.json carry the same values, and can update them all at once.

    python tools/bump_version.py --check
    python tools/bump_version.py --version 2.4
    python tools/bump_version.py --version 2.4 --build 0123456789abcdef0123456789abcdef
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPLY = ROOT / "windows/tools/camera_tests/CT6_memory_read_check/open_gate_apply.py"
COMMON = ROOT / "windows/tools/camera_tests/CT1_usb_first_contact/ct1_common.py"
OPTIONS = ROOT / "desktop/kit_options.json"

# (version pattern, build pattern); group 1 is the text before the value, group 2 the value, group 3 the text after it.
CMD = (rb'(set "VERSION=)([^"\r\n]+)(")', rb'(\(build )([0-9a-f]{32})(\))')
COMMAND = (rb'(^VERSION=")([^"\r\n]+)(")', rb'(\(build )([0-9a-f]{32})(\))')
PY = (rb'(^KIT_VERSION = ")([^"]+)(")', rb'(^KIT_BUILD = ")([0-9a-f]{32})(")')
JSON = (rb'("version": ")([^"]+)(")', rb'("kit_build": ")([0-9a-f]{32})(")')


def targets():
    out = [(p, CMD, True) for p in sorted((ROOT / "windows").glob("*.cmd"))]
    out += [(p, COMMAND, True) for p in sorted((ROOT / "macos").glob("*.command"))]
    out += [(APPLY, PY, True), (COMMON, PY, False), (OPTIONS, JSON, False)]
    return out


def read_value(data, pattern):
    m = re.search(pattern, data, re.M)
    return m.group(2) if m else None


def current_source():
    text = APPLY.read_text(encoding="utf-8")
    version = re.search(r'^KIT_VERSION = "([^"]+)"', text, re.M)
    build = re.search(r'^KIT_BUILD = "([0-9a-f]{32})"', text, re.M)
    if not version or not build:
        raise SystemExit("%s: KIT_VERSION or KIT_BUILD not found" % APPLY.relative_to(ROOT))
    return version.group(1), build.group(1)


def check():
    """Return a list of mismatches between the source values and every target file."""
    version, build = current_source()
    problems = []
    for path, (vpat, bpat), _launcher in targets():
        rel = path.relative_to(ROOT).as_posix()
        data = path.read_bytes()
        got_v = read_value(data, vpat)
        got_b = read_value(data, bpat)
        if got_v is None or got_v.decode("utf-8", "replace") != version:
            problems.append("%s: version %s, expected %s" % (rel, "missing" if got_v is None else got_v.decode("utf-8", "replace"), version))
        if got_b is None or got_b.decode("ascii", "replace") != build:
            problems.append("%s: build id %s, expected %s" % (rel, "missing" if got_b is None else got_b.decode("ascii", "replace"), build))
    return problems


def update(version, build):
    for path, (vpat, bpat), _launcher in targets():
        data = path.read_bytes()
        data = re.sub(vpat, lambda m: m.group(1) + version.encode() + m.group(3), data, flags=re.M)
        data = re.sub(bpat, lambda m: m.group(1) + build.encode() + m.group(3), data, flags=re.M)
        path.write_bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="only check that every file matches open_gate_apply.py")
    group.add_argument("--version", help="new kit version (for example 2.4)")
    parser.add_argument("--build", help="new build id: 32 lowercase hex characters (default: keep the current build id)")
    args = parser.parse_args()

    if args.check:
        problems = check()
        if problems:
            print("Version check FAILED:")
            for line in problems:
                print("  " + line)
            return 1
        version, build = current_source()
        print("OK: every launcher and file says kit %s (build %s)." % (version, build))
        return 0

    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", args.version):
        raise SystemExit("Not a version number: %s (use, for example, 2.4)" % args.version)
    old_version, old_build = current_source()
    build = args.build or old_build
    if not re.fullmatch(r"[0-9a-f]{32}", build):
        raise SystemExit("Not a build id: %s (32 lowercase hex characters)" % build)
    update(args.version, build)
    problems = check()
    if problems:
        print("Updated, but the check FAILED:")
        for line in problems:
            print("  " + line)
        return 1
    print("Updated kit %s (build %s) to kit %s (build %s) in %d files." % (
        old_version, old_build, args.version, build, len(targets())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
