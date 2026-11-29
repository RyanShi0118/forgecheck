"""End-to-end smoke tests through a real subprocess (installed console script if available)."""

import json
import os
import shutil
import subprocess
import sys
import unittest

from helpers import FIXTURES, GITHUB_REPO, SRC  # noqa: E402


def _command():
    exe = os.path.join(os.path.dirname(sys.executable), "forgecheck")
    if os.environ.get("FORGECHECK_USE_SCRIPT") and os.path.exists(exe):
        return [exe], dict(os.environ)
    env = dict(os.environ)
    env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
    return [sys.executable, "-m", "forgecheck"], env


def forgecheck(*args):
    cmd, env = _command()
    env.pop("NO_COLOR", None)
    p = subprocess.run(cmd + list(args), capture_output=True, text=True, env=env, timeout=60)
    return p.returncode, p.stdout, p.stderr


class CliEndToEnd(unittest.TestCase):
    def test_findings_exit_1_text(self):
        code, out, err = forgecheck(GITHUB_REPO)
        self.assertEqual(code, 1, err)
        self.assertIn("FC002", out)
        self.assertNotIn("\033[", out)  # not a TTY: no color
        self.assertNotIn("Traceback", err)

    def test_clean_exit_0(self):
        code, out, _ = forgecheck(os.path.join(FIXTURES, "clean"))
        self.assertEqual(code, 0)
        self.assertIn("No migration problems found", out)

    def test_json_schema_and_counts_match_text(self):
        """Acceptance criterion 4."""
        code, out, _ = forgecheck(GITHUB_REPO, "--format", "json", "--target", "codeberg")
        self.assertEqual(code, 1)
        doc = json.loads(out)
        self.assertEqual(set(doc), {"tool", "version", "target", "files_scanned", "summary", "findings"})
        self.assertEqual((doc["tool"], doc["version"], doc["target"], doc["files_scanned"]), ("forgecheck", 1, "codeberg", 3))
        keys = {"rule", "severity", "file", "line", "col", "message", "hint", "doc", "fixable"}
        for f in doc["findings"]:
            self.assertEqual(set(f), keys)
        counted = {s: sum(1 for f in doc["findings"] if f["severity"] == s) for s in ("error", "warning", "info")}
        self.assertEqual(doc["summary"], counted)
        _, text, _ = forgecheck(GITHUB_REPO, "--target", "codeberg")
        last = text.strip().splitlines()[-1]
        self.assertTrue(
            last.startswith("%d errors, %d warnings, %d info" % (counted["error"], counted["warning"], counted["info"])),
            last,
        )

    def test_markdown(self):
        code, out, _ = forgecheck(GITHUB_REPO, "--format", "markdown")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("## Forgejo migration report"))
        self.assertIn("- [ ] **error** `FC002`", out)

    def test_min_severity(self):
        _, out, _ = forgecheck(GITHUB_REPO, "--format", "json", "--min-severity", "error")
        self.assertTrue(all(f["severity"] == "error" for f in json.loads(out)["findings"]))

    def test_broken_yaml_exit_2_no_traceback(self):
        """Acceptance criterion 5."""
        code, out, err = forgecheck(os.path.join(FIXTURES, "broken"))
        self.assertEqual(code, 2)
        self.assertIn("invalid YAML (line 2)", err)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertNotIn("Traceback", err + out)

    def test_missing_path_exit_2(self):
        code, _, err = forgecheck("/definitely/not/here")
        self.assertEqual(code, 2)
        self.assertIn("path not found", err)
        self.assertNotIn("Traceback", err)

    def test_precedence_note(self):
        import tempfile

        tmp = tempfile.mkdtemp()
        try:
            repo = os.path.join(tmp, "r")
            shutil.copytree(GITHUB_REPO, repo)
            os.makedirs(os.path.join(repo, ".forgejo", "workflows"))
            with open(os.path.join(repo, ".forgejo", "workflows", "x.yml"), "w") as fh:
                fh.write("on: push\njobs:\n  a:\n    runs-on: docker\n    steps: [{run: echo}]\n")
            code, out, _ = forgecheck(repo)
            self.assertEqual(code, 0)
            self.assertIn("Forgejo ignores", out)
            self.assertIn("in 1 file", out)
        finally:
            shutil.rmtree(tmp)

    def test_non_workflow_yaml_is_not_an_all_clear(self):
        import tempfile

        tmp = tempfile.mkdtemp()
        try:
            with open(os.path.join(tmp, "docker-compose.yml"), "w") as fh:
                fh.write("services:\n  db:\n    image: postgres\n")
            code, out, err = forgecheck(tmp)
            self.assertEqual(code, 2)
            self.assertIn("no workflows found", err)
            self.assertNotIn("No migration problems", out)
        finally:
            shutil.rmtree(tmp)

    def test_version(self):
        code, out, _ = forgecheck("--version")
        self.assertEqual(code, 0)
        self.assertIn("forgecheck 0.1.0", out)


if __name__ == "__main__":
    unittest.main()
