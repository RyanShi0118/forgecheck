import os
import unittest

from helpers import WF, line_of, read  # noqa: E402  (sets sys.path)

from forgecheck.rules import check_workflow, parse_uses
from forgecheck.yamlmap import WorkflowParseError

CI = os.path.join(WF, "ci.yml")
DEPLOY = os.path.join(WF, "deploy.yml")
REUSABLE = os.path.join(WF, "reusable.yml")


def run(path, target="forgejo", runs_on=None):
    return check_workflow(path, read(path), target=target, runs_on=runs_on)


def at(findings, rule, line):
    return [f for f in findings if f.rule == rule and f.line == line]


def check(text, **kw):
    return check_workflow("t.yml", text, **kw)


class FixtureDetection(unittest.TestCase):
    """Acceptance criterion 1: each rule fires at the exact line."""

    @classmethod
    def setUpClass(cls):
        cls.ci = run(CI)
        cls.deploy = run(DEPLOY)
        cls.ci_cb = run(CI, target="codeberg")
        cls.deploy_cb = run(DEPLOY, target="codeberg")

    def assertAt(self, findings, rule, path, needle, severity, nth=1, count=1):
        line = line_of(path, needle, nth)
        hits = at(findings, rule, line)
        self.assertEqual(len(hits), count, "%s at %s:%d -> %r" % (rule, os.path.basename(path), line, findings))
        for h in hits:
            self.assertEqual(h.severity, severity)
        return hits

    def test_fc001_runs_on_labels(self):
        # matrix values are reported at the matrix entry
        hits = self.assertAt(self.ci, "FC001", CI, "os: [ubuntu-latest", "warning", count=3)
        self.assertEqual(sum(1 for h in hits if h.fixable), 0)  # no --runs-on given
        self.assertAt(self.ci, "FC001", CI, "runs-on: ubuntu-22.04", "warning")
        # codeberg: error, and ubuntu labels become fixable with the default label
        hits = self.assertAt(self.ci_cb, "FC001", CI, "os: [ubuntu-latest", "error", count=3)
        self.assertEqual([h.fixable for h in sorted(hits, key=lambda h: h.col)], [True, False, False])
        self.assertIn("macOS", sorted(hits, key=lambda h: h.col)[1].hint)

    def test_fc002_unmirrored_actions(self):
        h = self.assertAt(self.ci, "FC002", CI, "dtolnay/rust-toolchain@stable", "error")[0]
        self.assertEqual(h.edit.replacement, "https://github.com/dtolnay/rust-toolchain@stable")
        h = self.assertAt(self.ci, "FC002", CI, "Swatinem/rust-cache@v2", "error")[0]
        self.assertEqual(h.edit.replacement, '"https://github.com/Swatinem/rust-cache@v2"')  # quotes kept
        # mirrored actions are fine
        self.assertEqual(at(self.ci, "FC002", line_of(CI, "actions/checkout@v4")), [])
        self.assertEqual(at(self.ci, "FC002", line_of(CI, "actions/setup-node@v4")), [])

    def test_fc003_artifact_v4(self):
        h = self.assertAt(self.ci, "FC003", CI, "actions/upload-artifact@v4", "error")[0]
        self.assertEqual(h.edit.replacement, "https://data.forgejo.org/forgejo/upload-artifact@v4")
        # SHA pin resolved through the `# v4.1.8` comment
        self.assertAt(self.ci, "FC003", CI, "actions/download-artifact@fa0a91b", "error")

    def test_fc004_unsupported_event(self):
        h = self.assertAt(self.deploy, "FC004", DEPLOY, "workflow_run:", "error")[0]
        self.assertIn("never runs", h.message)

    def test_fc005_fc006_permissions(self):
        h = self.assertAt(self.ci, "FC005", CI, "id-token: write", "error")[0]
        self.assertEqual(h.edit.replacement, "enable-openid-connect: true\n")
        self.assertAt(self.ci, "FC006", CI, "permissions:", "warning", nth=1)
        self.assertAt(self.ci, "FC006", CI, "permissions:", "warning", nth=2)

    def test_fc007_job_continue_on_error(self):
        self.assertAt(self.ci, "FC007", CI, "continue-on-error: true", "warning")

    def test_fc008_github_only_services(self):
        self.assertAt(self.deploy, "FC008", DEPLOY, "github/codeql-action/init@v3", "error")
        self.assertAt(self.deploy, "FC008", DEPLOY, "actions/deploy-pages@v4", "error")
        # no URL rewrite is offered for GitHub-only services
        self.assertEqual(at(self.deploy, "FC002", line_of(DEPLOY, "actions/deploy-pages@v4")), [])

    def test_fc009_remote_reusable_workflow(self):
        h = self.assertAt(self.deploy, "FC009", DEPLOY, "my-org/shared-workflows", "warning")[0]
        self.assertTrue(h.edit.replacement.startswith("https://github.com/my-org/"))
        self.assertEqual(at(self.deploy, "FC009", line_of(DEPLOY, "./.github/workflows/reusable.yml")), [])

    def test_fc010_missing_context_key(self):
        self.assertAt(self.ci, "FC010", CI, "github.repository_id", "warning")
        self.assertEqual([f for f in self.ci if f.rule == "FC010" and "event" in f.message], [])

    def test_fc011_gh_cli(self):
        self.assertAt(self.ci, "FC011", CI, "gh pr comment", "warning")

    def test_fc012_fc013_codeberg_only(self):
        self.assertAt(self.deploy_cb, "FC012", DEPLOY, "docker/setup-buildx-action@v3", "warning")
        self.assertAt(self.deploy_cb, "FC012", DEPLOY, "docker/build-push-action@v6", "warning")
        self.assertAt(self.deploy_cb, "FC013", DEPLOY, "timeout-minutes: 30", "info")
        self.assertEqual([f for f in self.deploy if f.rule in ("FC012", "FC013")], [])

    def test_fc014_cross_run_artifacts(self):
        self.assertAt(self.ci, "FC014", CI, "run-id:", "warning")

    def test_fc015_fetched_from_github(self):
        self.assertAt(self.ci, "FC015", CI, "https://github.com/reviewdog/action-shellcheck@v1", "info")

    def test_fc016_github_image_assumptions(self):
        self.assertAt(self.ci, "FC016", CI, "sudo apt-get update", "warning")
        self.assertEqual([f for f in self.ci_cb if f.rule == "FC016"], [])  # Codeberg uses an act image

    def test_reusable_clean(self):
        self.assertEqual(run(REUSABLE), [])


class RuleUnits(unittest.TestCase):
    def test_parse_uses_forms(self):
        u = parse_uses("actions/cache/restore@v4")
        self.assertEqual((u.kind, u.repo, u.ref), ("relative", "actions/cache", "v4"))
        u = parse_uses("https://GitHub.com/Owner/Repo.git@abc")
        self.assertEqual((u.kind, u.host, u.repo), ("url", "github.com", "owner/repo"))
        self.assertEqual(parse_uses("./.github/actions/x").kind, "local")
        self.assertEqual(parse_uses("docker://alpine:3").kind, "docker")
        self.assertEqual(parse_uses("${{ matrix.action }}").kind, "expr")
        self.assertEqual(parse_uses("nonsense").kind, "invalid")
        self.assertEqual(parse_uses("$/.github/workflows/plan.yml").kind, "invalid")

    def test_on_key_is_not_yaml11_boolean(self):
        # `on:` must be read as the string "on", and `true` events are not confused.
        f = check("on:\n  merge_group:\njobs: {}\n")
        self.assertEqual([x.rule for x in f], ["FC004"])

    def test_event_forms(self):
        self.assertEqual([x.rule for x in check("on: workflow_run\njobs: {}\n")], ["FC004"])
        f = check("on: [push, repository_dispatch]\njobs: {}\n")
        self.assertEqual(len(f), 1)
        self.assertNotIn("never runs", f[0].message)
        self.assertEqual(check("on: [push, pull_request, workflow_dispatch, schedule]\njobs: {}\n"), [])
        f = check("on: [pushh]\njobs: {}\n")
        self.assertEqual((f[0].rule, f[0].severity), ("FC004", "warning"))

    def test_artifact_versions(self):
        tpl = "on: push\njobs:\n  a:\n    runs-on: docker\n    steps:\n      - uses: %s\n"
        self.assertEqual(check(tpl % "actions/upload-artifact@v3"), [])
        self.assertEqual(check(tpl % "https://data.forgejo.org/forgejo/upload-artifact@v4"), [])
        f = check(tpl % "https://data.forgejo.org/actions/upload-artifact@v4.3.1")
        self.assertEqual((f[0].rule, f[0].severity), ("FC003", "error"))
        f = check(tpl % ("actions/upload-artifact@" + "a" * 40))
        self.assertEqual((f[0].rule, f[0].severity), ("FC003", "info"))
        f = check(tpl % (("actions/upload-artifact@" + "b" * 40) + "  # v3.2.2"))
        self.assertEqual(f, [])

    def test_runs_on_forms(self):
        tpl = "on: push\njobs:\n  a:\n    runs-on: %s\n    steps: [{run: echo}]\n"
        self.assertEqual(check(tpl % "docker"), [])
        self.assertEqual(check(tpl % "[self-hosted, linux]"), [])
        self.assertEqual(len(check(tpl % "[ubuntu-latest]")), 1)
        self.assertEqual(len(check(tpl % "{group: big, labels: [ubuntu-24.04-arm]}")), 1)
        f = check(tpl % "ubuntu-latest", runs_on="docker")
        self.assertTrue(f[0].fixable)

    def test_expressions_and_local_uses_skipped(self):
        tpl = "on: push\njobs:\n  a:\n    runs-on: docker\n    steps:\n      - uses: %s\n"
        for u in ("./local-action", "docker://alpine:3", "${{ matrix.a }}", "https://code.forgejo.org/actions/checkout@v4"):
            self.assertEqual(check(tpl % u), [], u)

    def test_oidc_already_enabled(self):
        text = "on: push\nenable-openid-connect: true\npermissions:\n  id-token: write\njobs: {}\n"
        self.assertEqual([f.rule for f in check(text)], ["FC006", "FC017"])

    def test_fc016_skipped_for_container_and_forgejo_labels(self):
        script = "      - run: sudo systemctl start mysql\n"
        base = "on: push\njobs:\n  a:\n    runs-on: %s\n%s    steps:\n" + script
        self.assertEqual(check(base % ("lxc-bookworm", "")), [])
        self.assertEqual([f.rule for f in check(base % ("ubuntu-latest", "    container: node:22\n"))], ["FC001"])
        f = check(base % ("ubuntu-latest", ""))
        self.assertEqual(sorted(x.rule for x in f), ["FC001", "FC016"])  # one finding per line

    def test_matrix_label_not_rewritten_when_compared(self):
        text = (
            "on: push\njobs:\n  t:\n    runs-on: ${{ matrix.os }}\n    strategy:\n      matrix:\n"
            "        os: [ubuntu-latest, macos-latest]\n    steps:\n"
            "      - if: matrix.os == 'ubuntu-latest'\n        run: echo linux\n"
        )
        f = [x for x in check(text, runs_on="docker") if "ubuntu" in x.message]
        self.assertEqual(len(f), 1)
        self.assertFalse(f[0].fixable)
        self.assertIn("Not auto-fixed", f[0].hint)
        # two ubuntu entries would collapse into one label
        text2 = text.replace("[ubuntu-latest, macos-latest]", "[ubuntu-22.04, ubuntu-24.04]").replace(
            "      - if: matrix.os == 'ubuntu-latest'\n        run: echo linux\n", "      - run: echo\n")
        self.assertFalse(any(x.fixable for x in check(text2, runs_on="docker")))
        # a lone, unreferenced ubuntu entry is fixed
        text3 = text.replace("      - if: matrix.os == 'ubuntu-latest'\n        run: echo linux\n", "      - run: echo\n")
        self.assertEqual(sum(x.fixable for x in check(text3, runs_on="docker")), 1)

    def test_dollar_slash_and_unknown_uses(self):
        tpl = "on: push\njobs:\n  a:\n    runs-on: docker\n    steps:\n%s"
        f = check(tpl % "      - uses: $/.github/actions/setup\n")
        self.assertEqual([(x.rule, x.severity, x.fixable) for x in f], [("FC018", "error", False)])
        f = check(tpl % "      - uses: actions/checkout@v4\n      - uses: $/.github/actions/setup\n")
        self.assertEqual([(x.rule, x.fixable) for x in f], [("FC018", True)])
        self.assertEqual(f[0].edit.replacement, "./.github/actions/setup")
        f = check(tpl % "      - uses: actions/checkout@v4\n        with: {path: sub}\n      - uses: $/x\n")
        self.assertFalse(f[0].fixable)  # checkout into a sub-directory: ./ would not resolve
        f = check(tpl % "      - uses: weird\n")
        self.assertEqual([(x.rule, x.severity) for x in f], [("FC019", "info")])
        f = check("on: push\njobs:\n  p:\n    uses: $/.github/workflows/plan.yml\n")
        self.assertEqual([(x.rule, x.fixable) for x in f], [("FC018", True)])

    def test_invalid_yaml(self):
        with self.assertRaises(WorkflowParseError):
            check("on: [push\n")

    def test_non_mapping_documents(self):
        self.assertEqual(check(""), [])
        self.assertEqual(check("- just\n- a list\n"), [])
        self.assertEqual(check("jobs: 3\n"), [])

    def test_aliases_do_not_loop(self):
        text = "on: push\nx: &a [1]\ny: *a\njobs: {}\n"
        self.assertEqual(check(text), [])


if __name__ == "__main__":
    unittest.main()
