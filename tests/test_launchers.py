"""Consistency tests for the launchers, version files, option guard, doctor and launcher generator."""
import importlib.util
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CT6 = ROOT / "windows/tools/camera_tests/CT6_memory_read_check"
APPLY_PATH = CT6 / "open_gate_apply.py"
OPTIONS = ROOT / "desktop/kit_options.json"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


apply = _load("open_gate_apply", APPLY_PATH)
bump = _load("bump_version", ROOT / "tools/bump_version.py")
new_launcher = _load("new_launcher", ROOT / "tools/new_launcher.py")


def action_launchers():
    """[(path, command-line args)] for every action launcher (not setup or the desktop window)."""
    out = []
    skip = {"setup.cmd", "open_gate_window.cmd", "setup.command", "open_gate_window.command"}
    for path in sorted((ROOT / "windows").glob("*.cmd")):
        if path.name in skip:
            continue
        lines = [l for l in path.read_text(encoding="utf-8").splitlines() if "open_gate_apply.py" in l and not l.lstrip().lower().startswith(("echo", "rem"))]
        assert len(lines) == 1, (path, lines)
        m = re.search(r'open_gate_apply\.py"?\s+(.*)$', lines[0])
        out.append((path, shlex.split(m.group(1).replace("%*", ""))))
    for path in sorted((ROOT / "macos").glob("*.command")):
        if path.name in skip:
            continue
        lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("exec ") and "run.sh" in l]
        assert len(lines) == 1, (path, lines)
        m = re.search(r'run\.sh"?\s+(.*)$', lines[0])
        out.append((path, shlex.split(m.group(1).replace('"$@"', ""))))
    return out


class LauncherTests(unittest.TestCase):
    def test_versions_and_build_match(self):
        self.assertEqual(bump.check(), [])

    def test_launcher_options_are_known(self):
        for path, args in action_launchers():
            for flag in args:
                if flag.startswith("-"):
                    self.assertIn(flag, apply.KNOWN_OPTIONS, "%s: %s" % (path.name, flag))
        opts = json.loads(OPTIONS.read_text(encoding="utf-8"))
        for group in ("actions", "choices", "boxes"):
            for entry in opts.get(group, []):
                for item in [entry.get("args", []), entry.get("off", [])] + [o.get("args", []) for o in entry.get("options", [])]:
                    for flag in item:
                        if flag.startswith("-"):
                            self.assertIn(flag, apply.KNOWN_OPTIONS, "kit_options.json: %s" % flag)
        for flag in opts.get("extra", []):
            self.assertIn(flag, apply.KNOWN_OPTIONS, "kit_options.json extra: %s" % flag)

    def test_removed_launchers_and_flags_are_gone(self):
        for name in ("nr_chroma_off_apply.command", "nr_chroma_off_putback.command", "nr_restore_stock.command"):
            self.assertFalse((ROOT / "macos" / name).exists(), name)
        checked = [p for p, _ in action_launchers()] + [OPTIONS, ROOT / "README.md"]
        for path in checked:
            text = path.read_text(encoding="utf-8")
            for bad in ("nr_chroma_off", "nr_restore_stock", "--nrc-off", "--nr-restore", "nrcoff_v1", "nrflags_v1"):
                self.assertNotIn(bad, text, "%s: %s" % (path.name, bad))

    def test_windows_and_macos_launchers_match(self):
        windows = {p.stem for p in (ROOT / "windows").glob("*.cmd")} - {"setup", "open_gate_window"}
        macos = {p.stem for p in (ROOT / "macos").glob("*.command")} - {"setup", "open_gate_window"}
        self.assertEqual(windows, macos)

    def test_launcher_selftests_pass(self):
        for path, args in action_launchers():
            r = subprocess.run(
                [sys.executable, "-I", "-B", str(APPLY_PATH), *args, "--selftest"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(r.returncode, 0, "%s %s\n%s\n%s" % (path.name, args, r.stdout[-400:], r.stderr[-400:]))

    def test_unknown_options_are_refused(self):
        for args in (["--nr-off-only", "--nrc-off", "--selftest"], ["--nr-restore", "--selftest"], ["--nr-off-only", "-x", "--selftest"]):
            r = subprocess.run(
                [sys.executable, "-I", "-B", str(APPLY_PATH), *args],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            self.assertEqual(r.returncode, 1, args)
            self.assertIn("Unknown option", r.stdout + r.stderr, args)
            self.assertIn("Nothing was sent", r.stdout + r.stderr, args)

    def test_doctor_runs_offline_and_sends_nothing(self):
        r = subprocess.run(
            [sys.executable, "-I", "-B", str(APPLY_PATH), "--doctor"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-800:])
        self.assertIn("PASS  Python", r.stdout)
        self.assertIn("PASS  Pinned helper libraries", r.stdout)
        self.assertIn("Nothing was sent", r.stdout)

    def test_new_launcher_template(self):
        mod = new_launcher.load_apply()
        w = new_launcher.render_windows("A7 IV test - kit", "Test action.", ["--nr-off-only"], mod.KIT_VERSION, mod.KIT_BUILD)
        m = new_launcher.render_macos("A7 IV test - kit", "Test action.", ["--nr-off-only"], mod.KIT_VERSION, mod.KIT_BUILD)
        self.assertIn('set "VERSION=%s"' % mod.KIT_VERSION, w)
        self.assertIn("--nr-off-only %*", w)
        self.assertIn(mod.KIT_BUILD, w)
        self.assertIn('VERSION="%s"' % mod.KIT_VERSION, m)
        self.assertIn('run.sh" --nr-off-only "$@"', m)
        self.assertIn(mod.KIT_BUILD, m)
        with tempfile.NamedTemporaryFile("w", suffix=".command", delete=False, encoding="utf-8") as f:
            f.write(m)
            tmp = Path(f.name)
        try:
            r = subprocess.run(["bash", "-n", str(tmp)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        finally:
            tmp.unlink()
        with self.assertRaises(ValueError):
            new_launcher.validate_args(["--not-an-option"])
        r = subprocess.run(
            [sys.executable, "-I", "-B", str(ROOT / "tools/new_launcher.py"), "test_cli_name", "--title", "T", "--what", "W", "--args=--nrc-off"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not an option of this kit", r.stdout + r.stderr)
        self.assertFalse((ROOT / "windows/test_cli_name.cmd").exists())
        self.assertFalse((ROOT / "macos/test_cli_name.command").exists())


if __name__ == "__main__":
    unittest.main()
