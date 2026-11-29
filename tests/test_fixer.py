import io
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from helpers import GITHUB_REPO, read  # noqa: E402

from forgecheck import cli, fixer
from forgecheck.rules import Edit, check_workflow

AUTO_FIX_RULES = {"FC002", "FC003", "FC005", "FC009"}


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def snapshot(directory):
    return {
        os.path.relpath(os.path.join(d, f), directory): read(os.path.join(d, f))
        for d, _, files in os.walk(directory)
        for f in files
    }


class ApplyEdits(unittest.TestCase):
    def test_bottom_up_and_overlap(self):
        text = "abcdef"
        self.assertEqual(fixer.apply_edits(text, [Edit(0, 1, "X"), Edit(4, 6, "YZW")]), "XbcdYZW")
        self.assertEqual(fixer.apply_edits(text, [Edit(1, 4, "1"), Edit(2, 3, "2")]), "ab2def")
        self.assertEqual(fixer.apply_edits(text, [Edit(3, 3, ">")]), "abc>def")


class FixEndToEnd(unittest.TestCase):
    """Acceptance criterion 3."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="forgecheck-test-")
        self.repo = os.path.join(self.tmp, "repo")
        shutil.copytree(GITHUB_REPO, self.repo)
        self.src = os.path.join(self.repo, ".github", "workflows")
        self.out = os.path.join(self.repo, ".forgejo", "workflows")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_fix_writes_every_workflow_and_is_faithful(self):
        before = snapshot(self.src)
        code, out, _ = run_cli(self.repo, "--fix", "--runs-on", "docker", "--no-color")
        self.assertEqual(code, 1, out)  # unfixable errors remain (FC004, FC008)
        self.assertIn("Still to do by hand", out)
        # every workflow copied, clean ones included; originals byte-identical
        self.assertEqual(sorted(os.listdir(self.out)), sorted(before))
        self.assertEqual(snapshot(self.src), before)

        for name, original in before.items():
            converted = read(os.path.join(self.out, name))
            # every comment line of the original survives
            for line in original.splitlines():
                if line.strip().startswith("#"):
                    self.assertIn(line, converted, name)
            # re-scan: no auto-fixable findings left, and no ubuntu label left
            findings = check_workflow(name, converted, runs_on="docker")
            self.assertEqual([f for f in findings if f.rule in AUTO_FIX_RULES and f.fixable], [], name)
            self.assertFalse(any(f.rule == "FC001" and "ubuntu" in f.message for f in findings), name)

        deploy = read(os.path.join(self.out, "deploy.yml"))
        self.assertIn("uses: ./.forgejo/workflows/reusable.yml", deploy)
        ci = read(os.path.join(self.out, "ci.yml"))
        self.assertIn("enable-openid-connect: true\npermissions:", ci)
        self.assertIn("uses: https://data.forgejo.org/forgejo/download-artifact@v4\n", ci)  # stale `# v4.1.8` dropped
        self.assertIn("[FC016 warning]", ci)  # manual follow-ups recorded in the header
        # follow-ups that an auto-fix cannot discharge stay visible after the fix
        rescan = {f.rule for f in check_workflow("ci.yml", ci, runs_on="docker")}
        self.assertIn("FC017", rescan)  # OIDC issuer changes even though enable-openid-connect was added
        rescan = check_workflow("deploy.yml", deploy, runs_on="docker")
        self.assertTrue(any(f.rule == "FC009" and not f.fixable for f in rescan))
        self.assertTrue(ci.startswith("# Converted from .github/workflows/ci.yml by forgecheck"))

    def test_fix_is_idempotent(self):
        run_cli(self.repo, "--fix", "--runs-on", "docker")
        first = snapshot(self.out)
        code, _, err = run_cli(self.repo, "--fix", "--runs-on", "docker")
        self.assertNotEqual(code, 2, err)
        self.assertEqual(snapshot(self.out), first)

    def test_refuses_foreign_forgejo_dir(self):
        os.makedirs(self.out)
        with open(os.path.join(self.out, "mine.yml"), "w") as fh:
            fh.write("on: push\njobs: {}\n")
        before = snapshot(self.repo)
        code, _, err = run_cli(self.repo, "--fix")
        self.assertEqual(code, 2)
        self.assertIn("refusing", err)
        self.assertEqual(snapshot(self.repo), before)

    def test_refuses_hand_edited_output(self):
        run_cli(self.repo, "--fix")
        path = os.path.join(self.out, "ci.yml")
        with open(path, "a") as fh:
            fh.write("# local tweak\n")
        before = snapshot(self.repo)
        code, _, err = run_cli(self.repo, "--fix")
        self.assertEqual(code, 2)
        self.assertIn("edited by hand", err)
        self.assertEqual(snapshot(self.repo), before)

    def test_out_dir_and_single_file(self):
        dest = os.path.join(self.tmp, "converted")
        code, _, err = run_cli(os.path.join(self.src, "reusable.yml"), "--fix")
        self.assertEqual(code, 2)
        self.assertIn("--out-dir", err)
        code, _, _ = run_cli(os.path.join(self.src, "reusable.yml"), "--fix", "--out-dir", dest)
        self.assertEqual(code, 0)
        self.assertEqual(os.listdir(dest), ["reusable.yml"])

    def test_dollar_slash_job_reference_is_relocated(self):
        path = os.path.join(self.src, "deploy.yml")
        with open(path, "a") as fh:
            fh.write("  plan:\n    uses: $/.github/workflows/reusable.yml\n")
        run_cli(self.repo, "--fix")
        self.assertIn("uses: ./.forgejo/workflows/reusable.yml\n", read(os.path.join(self.out, "deploy.yml")).split("plan:")[1])

    def test_codeberg_default_label(self):
        run_cli(self.repo, "--fix", "--target", "codeberg")
        self.assertIn("runs-on: codeberg-small", read(os.path.join(self.out, "deploy.yml")))


if __name__ == "__main__":
    unittest.main()
