"""Migration rules: GitHub Actions workflow -> Forgejo Actions.

Each rule cites the source of the behaviour it reports (see knowledge.py).
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import knowledge as K
from . import yamlmap as Y

SEVERITY_ORDER = {"info": 0, "warning": 1, "error": 2}
TARGETS = ("forgejo", "codeberg")


@dataclass
class Edit:
    start: int
    end: int
    replacement: str


@dataclass
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    col: int
    message: str
    hint: str = ""
    doc: str = ""
    edit: Optional[Edit] = field(default=None, repr=False)

    @property
    def fixable(self) -> bool:
        return self.edit is not None

    def to_dict(self) -> Dict:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "file": self.file,
            "line": self.line,
            "col": self.col,
            "message": self.message,
            "hint": self.hint,
            "doc": self.doc,
            "fixable": self.fixable,
        }


@dataclass
class Uses:
    raw: str
    kind: str  # relative | url | local | docker | expr | invalid
    host: str = ""
    repo: str = ""  # owner/repo, lower-cased
    path: str = ""  # owner/repo[/sub/path] as written
    ref: str = ""


_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_.-]*[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_MAJOR_RE = re.compile(r"^v?(\d+)(?:[.\-].*)?$")
_COMMENT_VERSION_RE = re.compile(r"#\s*v?(\d+)(?:\.\d+)*\b")
_CONTEXT_KEY_RE = re.compile(r"\b(?:github|forgejo|forge)\.([A-Za-z_]+)")
_GH_CLI_RE = re.compile(
    r"(?:^|(?<=[\s;&|(`$]))gh\s+(?:api|pr|issue|release|run|repo|workflow|auth|secret|variable|label|gist|cache)\b",
    re.M,
)
_SUDO_RE = re.compile(r"(?:^|(?<=[\s;&|(`]))sudo\s", re.M)
_SYSTEMCTL_RE = re.compile(
    r"(?:^|(?<=[\s;&|(`]))(?:systemctl\s+(?:start|restart|enable)\b|service\s+\S+\s+(?:start|restart)\b)",
    re.M,
)


def parse_uses(value: str) -> Uses:
    v = value.strip()
    if "${{" in v:
        return Uses(v, "expr")
    if v.startswith("./") or v.startswith("../"):
        return Uses(v, "local")
    if v.startswith("docker://"):
        return Uses(v, "docker")
    path, _, ref = v.partition("@")
    host = ""
    kind = "relative"
    if "://" in path:
        kind = "url"
        rest = path.split("://", 1)[1]
        host, _, path = rest.partition("/")
        host = host.lower()
    parts = [p for p in path.split("/") if p]
    if len(parts) < 2 or not _OWNER_RE.match(parts[0]) or not _REPO_RE.match(parts[1]):
        return Uses(v, "invalid")
    repo = ("%s/%s" % (parts[0], parts[1])).lower()
    if repo.endswith(".git"):
        repo = repo[:-4]
    return Uses(v, kind, host=host, repo=repo, path=path, ref=ref)


def _major_version(ref: str, trailing: str) -> Optional[int]:
    """Major version of an action ref; SHA pins are resolved via a `# vX` comment."""
    if _SHA_RE.match(ref or ""):
        m = _COMMENT_VERSION_RE.search(trailing or "")
        return int(m.group(1)) if m else None
    m = _MAJOR_RE.match(ref or "")
    return int(m.group(1)) if m else None


class _Checker:
    def __init__(self, file: str, text: str, target: str, runs_on: Optional[str]):
        self.file = file
        self.text = text
        self.target = target
        self.codeberg = target == "codeberg"
        self.runs_on = runs_on or (K.CODEBERG_DEFAULT_LABEL if self.codeberg else None)
        self.findings: List[Finding] = []
        self.github_vm_job = False
        self.checked_out = False
        self.job = None

    # -- helpers ---------------------------------------------------------
    def add(self, rule, severity, node, message, hint="", doc="", edit=None, line=None):
        self.findings.append(
            Finding(
                rule=rule,
                severity=severity,
                file=self.file,
                line=line if line is not None else Y.line_of(node),
                col=Y.col_of(node) if line is None else 1,
                message=message,
                hint=hint,
                doc=doc,
                edit=edit,
            )
        )

    def scalar_edit(self, node, new_value) -> Optional[Edit]:
        if not Y.is_scalar(node) or node.style in ("|", ">") or "\n" in node.value:
            return None
        start, end, repl = Y.replace_scalar_text(self.text, node, new_value)
        return Edit(start, end, repl)

    # -- entry point -----------------------------------------------------
    def run(self, root) -> List[Finding]:
        if not Y.is_map(root):
            return self.findings
        on_item = Y.get_item(root, "on")
        if on_item:
            self.check_events(on_item[0], on_item[1])
        self.check_permissions(root, level="workflow")
        jobs = Y.get(root, "jobs")
        for job_key, job in Y.pairs(jobs):
            if Y.is_map(job):
                self.check_job(job_key.value, job)
        self.check_context_keys(root)
        return self.findings

    # -- FC004 -----------------------------------------------------------
    def check_events(self, key_node, on):
        events = []  # (name, node)
        if Y.is_scalar(on):
            events.append((on.value, on))
        elif Y.is_seq(on):
            events.extend((n.value, n) for n in Y.items(on) if Y.is_scalar(n))
        elif Y.is_map(on):
            events.extend((k.value, k) for k, _ in Y.pairs(on))
        unsupported = [(n, node) for n, node in events if n in K.UNSUPPORTED_EVENTS]
        never_runs = bool(events) and len(unsupported) == len(events)
        for name, node in unsupported:
            self.add(
                "FC004",
                "error",
                node,
                "Event `%s` does not exist in Forgejo, so it never triggers this workflow%s."
                % (name, " (and no other trigger is defined: the workflow never runs)" if never_runs else ""),
                hint="Supported events: push, pull_request, pull_request_target, issues, issue_comment, "
                "release, schedule, workflow_dispatch, workflow_call (plus create, delete, fork, "
                "pull_request_review, pull_request_review_comment, registry_package, gollum).",
                doc=K.DOC_EVENTS,
            )
        for name, node in events:
            if name not in K.UNSUPPORTED_EVENTS and name not in K.SUPPORTED_EVENTS:
                self.add(
                    "FC004",
                    "warning",
                    node,
                    "Event `%s` is not a known Forgejo event." % name,
                    hint="Check the spelling, or see the list of supported events.",
                    doc=K.DOC_EVENTS,
                )

    # -- FC005 / FC006 ---------------------------------------------------
    def check_permissions(self, parent, level):
        item = Y.get_item(parent, "permissions")
        if not item:
            return
        key, perms = item
        id_token = Y.get(perms, "id-token")
        has_oidc_key = Y.get_item(parent, "enable-openid-connect") is not None
        if Y.scalar(id_token) == "write" and not has_oidc_key:
            edit = None
            if not parent.flow_style:
                start = Y.line_start(self.text, key.start_mark.index)
                indent = " " * key.start_mark.column
                edit = Edit(start, start, "%senable-openid-connect: true\n" % indent)
            self.add(
                "FC005",
                "error",
                id_token,
                "`permissions: id-token: write` does not enable OIDC tokens on Forgejo.",
                hint="Add `enable-openid-connect: true` at the %s level (Forgejo >= %s)."
                % (level, K.MIN_FORGEJO_VERSION),
                doc=K.DOC_OIDC,
                edit=edit,
            )
        if Y.scalar(id_token) == "write":
            self.add(
                "FC017",
                "warning",
                id_token,
                "OIDC tokens on Forgejo are issued by your instance (`iss` = `<instance URL>/api/actions`, "
                "default `aud` = `<instance URL>/<owner>`), not by GitHub.",
                hint="Create a new trust relationship for that issuer in every system that accepted GitHub's "
                "tokens (cloud IAM roles, registries); services that only trust GitHub's issuer will reject them.",
                doc=K.DOCS + "/security-openid-connect/",
            )
        self.add(
            "FC006",
            "warning",
            key,
            "`permissions` is ignored by Forgejo%s; the automatic token's scope is decided by "
            "Forgejo (read-only for pull requests from forks)."
            % ("" if level == "job" else " (it is not part of Forgejo's workflow syntax)"),
            hint="Remove it, or keep it only for the GitHub copy of the workflow. Do not rely on it "
            "to restrict the token.",
            doc=K.DOC_GITHUB_DIFF,
        )

    # -- per job ---------------------------------------------------------
    def check_job(self, job_id, job):
        self.job = job
        github_labels = self.check_runs_on(job)
        # FC016 only applies to jobs still written for GitHub's VM image.
        self.github_vm_job = bool(github_labels) and Y.get(job, "container") is None
        self.check_permissions(job, level="job")
        coe = Y.get_item(job, "continue-on-error")
        if coe:
            self.add(
                "FC007",
                "warning",
                coe[0],
                "Job-level `continue-on-error` is ignored by Forgejo: a failing job `%s` fails the run."
                % job_id,
                hint="Move `continue-on-error: true` onto the individual steps that may fail "
                "(step-level is supported).",
                doc=K.DOC_GITHUB_DIFF,
            )
        uses = Y.get(job, "uses")
        if Y.is_scalar(uses):
            self.check_reusable(uses)
        if self.codeberg:
            tm = Y.get(job, "timeout-minutes")
            try:
                minutes = int(Y.scalar(tm)) if tm is not None else None
            except (TypeError, ValueError):
                minutes = None
            if minutes is not None and minutes > K.CODEBERG_MAX_MINUTES:
                self.add(
                    "FC013",
                    "info",
                    tm,
                    "Job `%s` allows %d minutes, but Codeberg's hosted runners stop jobs after "
                    "2/5/10 minutes (tiny/small/medium)." % (job_id, minutes),
                    hint="Split the job, or connect your own runner to Codeberg for long builds.",
                    doc=K.DOC_CODEBERG,
                )
        self.checked_out = False
        for step in Y.items(Y.get(job, "steps")):
            if Y.is_map(step):
                self.check_step(step)

    # -- FC001 -----------------------------------------------------------
    def check_runs_on(self, job):
        runs_on = Y.get(job, "runs-on")
        if runs_on is None:
            return []
        label_nodes = []
        if Y.is_scalar(runs_on):
            m = re.match(r"^\$\{\{\s*matrix\.([A-Za-z0-9_\-]+)\s*\}\}$", runs_on.value.strip())
            if m:
                values = self._matrix_values(job, m.group(1))
                self.matrix_values = values
                found = [n for n in values if self._check_label(n, matrix=values)]
                self.matrix_values = None
                return found
            else:
                label_nodes.append(runs_on)
        elif Y.is_seq(runs_on):
            label_nodes.extend(n for n in Y.items(runs_on) if Y.is_scalar(n))
        elif Y.is_map(runs_on):
            labels = Y.get(runs_on, "labels")
            label_nodes.extend(n for n in ([labels] if Y.is_scalar(labels) else Y.items(labels)) if Y.is_scalar(n))
        return [n for n in label_nodes if self._check_label(n)]

    def _matrix_values(self, job, key):
        matrix = Y.get(Y.get(job, "strategy"), "matrix")
        out = [n for n in Y.items(Y.get(matrix, key)) if Y.is_scalar(n)]
        for inc in Y.items(Y.get(matrix, "include")):
            v = Y.get(inc, key)
            if Y.is_scalar(v):
                out.append(v)
        return out

    def _matrix_fix_blocker(self, node, values):
        """Why rewriting a matrix-sourced label is unsafe, or None."""
        label = node.value.strip()
        job_text = self.text[self.job.start_mark.index:self.job.end_mark.index]
        if job_text.count(label) > 1:
            return "`%s` is also referenced elsewhere in this job (e.g. `if: matrix.os == '%s'`)" % (label, label)
        others = [n.value.strip() for n in values if n is not node]
        if self.runs_on in others or any(o.lower().startswith(K.GITHUB_LINUX_LABEL_PREFIXES) for o in others):
            return "several matrix entries would collapse into `%s`" % self.runs_on
        return None

    def _check_label(self, node, matrix=None):
        label = node.value.strip()
        low = label.lower()
        linux = low.startswith(K.GITHUB_LINUX_LABEL_PREFIXES)
        other_os = low.startswith(K.GITHUB_OTHER_OS_LABEL_PREFIXES)
        if not (linux or other_os):
            return False
        severity = "error" if self.codeberg else "warning"
        if self.codeberg:
            msg = ("`%s` is a GitHub-hosted runner label; Codeberg's hosted runners only accept "
                   "codeberg-tiny, codeberg-small and codeberg-medium (and their -lazy variants)." % label)
        else:
            msg = ("`%s` is a GitHub-hosted runner label. On Forgejo the job only runs if one of your "
                   "runners was registered with exactly this label; otherwise it waits forever." % label)
        edit = None
        blocker = None
        if linux and self.runs_on:
            blocker = self._matrix_fix_blocker(node, matrix) if matrix is not None else None
            if blocker is None:
                edit = self.scalar_edit(node, self.runs_on)
        if other_os:
            hint = ("Forgejo runners are Linux-first: there is no hosted %s runner. You need a runner you "
                    "register yourself on that OS, or drop this matrix entry."
                    % ("macOS" if low.startswith("macos") else "Windows"))
        elif self.codeberg:
            hint = "Use `runs-on: %s` (auto-fixable), or a label of a runner you connected yourself." % self.runs_on
        else:
            hint = ("Use a label your runner declares, e.g. `docker` as used throughout Forgejo's docs. "
                    "Re-run with `--fix --runs-on LABEL` to rewrite it.")
        if blocker:
            hint = "Not auto-fixed: %s. Change the label and every comparison together." % blocker
        self.add("FC001", severity, node, msg, hint=hint,
                 doc=K.DOC_CODEBERG if self.codeberg else K.DOC_RUNS_ON, edit=edit)
        return True

    # -- FC009 -----------------------------------------------------------
    def check_reusable(self, node):
        value = node.value.strip()
        if value.startswith("$/"):
            self.add(
                "FC018",
                "error",
                node,
                "`%s` uses GitHub's `$/` same-repository syntax, which Forgejo does not support." % value,
                hint="Use `./%s` (auto-fixable)." % value[2:],
                doc=K.DOC_JOB_USES,
                edit=self.scalar_edit(node, "./" + value[2:]),
            )
            return
        u = parse_uses(value)
        if u.kind == "url" and u.host in ("github.com", "www.github.com"):
            self.add(
                "FC009",
                "warning",
                node,
                "Reusable workflow `%s` is fetched from GitHub; forgecheck cannot see its jobs, so its "
                "`runs-on` labels and `uses:` lines are unchecked." % u.path,
                hint="Run forgecheck on that repository too, or vendor the workflow into `.forgejo/workflows/`.",
                doc=K.DOC_JOB_USES,
            )
            return
        if u.kind != "relative":
            return
        self.add(
            "FC009",
            "warning",
            node,
            "Reusable workflow `%s` will be looked up on your Forgejo instance, not on GitHub." % u.raw,
            hint="Point it at GitHub explicitly (`https://github.com/%s`, auto-fixable; this disables "
            "Forgejo's workflow expansion) or migrate that repository too." % u.raw,
            doc=K.DOC_JOB_USES,
            edit=self.scalar_edit(node, "https://github.com/" + u.raw),
        )

    # -- steps -----------------------------------------------------------
    def check_step(self, step):
        uses_node = Y.get(step, "uses")
        if Y.is_scalar(uses_node):
            self.check_step_uses(step, uses_node)
            u = parse_uses(uses_node.value)
            if u.repo == "actions/checkout" and Y.get(Y.get(step, "with"), "path") is None \
                    and Y.get(Y.get(step, "with"), "repository") is None:
                self.checked_out = True
        run = Y.get(step, "run")
        if Y.is_scalar(run):
            self.check_run(run)

    def check_step_uses(self, step, node):
        value = node.value.strip()
        if value.startswith("$/"):
            fixable = self.checked_out
            self.add(
                "FC018",
                "error",
                node,
                "`%s` uses GitHub's `$/` same-repository syntax, which Forgejo does not support." % value,
                hint=("Use `./%s` (auto-fixable: the repository is checked out earlier in this job)." % value[2:])
                if fixable else
                ("Use `./%s` and make sure `actions/checkout` runs earlier in this job (not auto-fixed: no "
                 "earlier checkout found)." % value[2:]),
                doc=K.DOC_USES,
                edit=self.scalar_edit(node, "./" + value[2:]) if fixable else None,
            )
            return
        u = parse_uses(node.value)
        if u.kind == "invalid":
            self.add(
                "FC019",
                "info",
                node,
                "forgecheck does not recognise the `uses:` value `%s`; check it by hand." % value,
                doc=K.DOC_USES,
            )
            return
        if u.kind not in ("relative", "url"):
            return
        trailing = Y.rest_of_line(self.text, node.end_mark.index)
        on_github = u.kind == "relative" or u.host in ("github.com", "www.github.com")

        # FC008: GitHub-only services: rewriting the URL would not help.
        for prefix, service in K.GITHUB_ONLY_ACTIONS.items():
            if on_github and (u.repo == prefix or u.repo.startswith(prefix + "/")):
                self.add(
                    "FC008",
                    "error",
                    node,
                    "`%s` most likely depends on %s, which has no Forgejo equivalent." % (u.raw, service),
                    hint="Replace this step (e.g. deploy with your own script or a Forgejo-aware action) "
                    "or keep this job on GitHub.",
                    doc=K.DOC_GITHUB_DIFF,
                )
                return

        # FC003: artifact actions v4+.
        if u.repo in K.ARTIFACT_ACTIONS and (on_github or u.host in K.FORGEJO_ACTION_HOSTS):
            major = _major_version(u.ref, trailing)
            replacement = K.ARTIFACT_ACTIONS[u.repo]
            if major is not None and major >= 4:
                edit = self.scalar_edit(node, replacement)
                stale = re.match(r"^\s+#\s*v?\d+(?:\.\d+)*\s*$", trailing)
                if edit is not None and _SHA_RE.match(u.ref) and stale:
                    edit = Edit(edit.start, node.end_mark.index + len(trailing.rstrip()), edit.replacement)
                self.add(
                    "FC003",
                    "error",
                    node,
                    "`%s` v%d does not work on Forgejo: artifact actions must be v3 or Forgejo's patched v4."
                    % (u.repo, major),
                    hint="Use `%s` (auto-fixable)." % replacement,
                    doc=K.DOC_ARTIFACTS,
                    edit=edit,
                )
            elif major is None:
                self.add(
                    "FC003",
                    "info",
                    node,
                    "Cannot tell which version `%s` points to; Forgejo needs v3 or its patched v4." % u.raw,
                    hint="If this is v4 or later, switch to `%s`." % replacement,
                    doc=K.DOC_ARTIFACTS,
                )
            if u.repo == "actions/download-artifact":
                self._check_cross_run_download(step)
            return

        if u.kind == "relative":
            # FC002: relative uses resolve against DEFAULT_ACTIONS_URL.
            if u.repo not in K.DATA_FORGEJO_REPOS:
                fixed = "https://github.com/" + u.raw
                self.add(
                    "FC002",
                    "error",
                    node,
                    "`%s` is resolved against %s (Forgejo's default actions URL), where `%s` does not exist "
                    "(snapshot %s)." % (u.raw, K.DEFAULT_ACTIONS_URL, u.repo, K.SNAPSHOT_DATE),
                    hint=("Use the full URL `%s` (auto-fixable). Forgejo's docs strongly recommend fully "
                      "qualified URLs%s." % (fixed, "; Codeberg's own default is not published, and the full URL "
                                             "works either way" if self.codeberg else "")),
                    doc=K.DOC_USES,
                    edit=self.scalar_edit(node, fixed),
                )
        elif on_github:
            # FC015: fetchable is not the same as working.
            self.add(
                "FC015",
                "info",
                node,
                "`%s` is fetched from GitHub. It will download, but smoke-test it: actions that call the "
                "GitHub API or assume GitHub's runner image may fail." % u.path,
                hint="Prefer a Forgejo-maintained equivalent on data.forgejo.org if one exists.",
                doc=K.DOC_USES,
            )

        if self.codeberg and u.repo in K.DOCKER_DAEMON_ACTIONS:
            self.add(
                "FC012",
                "warning",
                node,
                "`%s` needs a Docker daemon, which Codeberg's hosted runners do not support." % u.repo,
                hint="Build images with podman/buildah (see codeberg.org/actions/buildah-simple) or use "
                "your own runner.",
                doc=K.DOC_CODEBERG,
            )

    def _check_cross_run_download(self, step):
        with_ = Y.get(step, "with")
        item = Y.get_item(with_, "run-id")
        if item:
            self.add(
                "FC014",
                "warning",
                item[0],
                "Downloading artifacts from another workflow run (`run-id`) is not possible on Forgejo.",
                hint="Pass data between jobs of the same run, or publish to the package registry.",
                doc=K.DOC_ARTIFACT_CROSS_RUN,
            )

    # -- FC011 / FC016 ---------------------------------------------------
    def check_run(self, node):
        script = node.value
        m = _GH_CLI_RE.search(script)
        if m:
            self.add(
                "FC011",
                "warning",
                node,
                "This step calls the GitHub CLI (`gh`), which talks to github.com by default and is not in "
                "Forgejo's default runner image.",
                hint="Use Forgejo's API (`${{ forgejo.api_url }}` with `${{ secrets.FORGEJO_TOKEN }}`), or a "
                "Forgejo CLI such as `fj`/`tea`.",
                doc=K.DOC_GITHUB_DIFF,
                line=Y.line_in_scalar(node, m.start()),
            )
        if not self.github_vm_job:
            return
        m = _SYSTEMCTL_RE.search(script)
        if m:
            self.add(
                "FC016",
                "warning",
                node,
                "This step starts a system service. GitHub's VM images ship preinstalled services "
                "(e.g. MySQL); Forgejo jobs run in containers without them.",
                hint="Declare the service under `jobs.<job_id>.services` (e.g. a mariadb or postgres "
                "image) and connect to it by its service name.",
                doc=K.DOC_REFERENCE + "#jobsjob_idservices",
                line=Y.line_in_scalar(node, m.start()),
            )
        service_line = Y.line_in_scalar(node, m.start()) if m else None
        if not self.codeberg:
            m = _SUDO_RE.search(script)
            if m and Y.line_in_scalar(node, m.start()) != service_line:
                self.add(
                    "FC016",
                    "warning",
                    node,
                    "This step uses `sudo`. Most Forgejo runners use a Debian image with just Node.js, "
                    "where `sudo` is usually not installed.",
                    hint="Drop `sudo` (container jobs usually run as root) or set `container.image` to an "
                    "image that has the tools you need.",
                    doc=K.DOC_GITHUB_DIFF,
                    line=Y.line_in_scalar(node, m.start()),
                )

    # -- FC010 -----------------------------------------------------------
    def check_context_keys(self, root):
        seen = set()
        for node in Y.walk_scalars(root):
            for m in _CONTEXT_KEY_RE.finditer(node.value):
                key = m.group(1)
                if key not in K.MISSING_GITHUB_CONTEXT_KEYS:
                    continue
                line = Y.line_in_scalar(node, m.start())
                if (line, key) in seen:
                    continue
                seen.add((line, key))
                self.add(
                    "FC010",
                    "warning",
                    node,
                    "`%s` is not provided by the Forgejo runner; it will evaluate to an empty value."
                    % m.group(0),
                    hint="See the list of keys the forgejo/github context provides.",
                    doc=K.DOC_CONTEXT,
                    line=line,
                )


def check_workflow(file: str, text: str, target: str = "forgejo", runs_on: Optional[str] = None) -> List[Finding]:
    """Analyse one workflow file. Raises yamlmap.WorkflowParseError on invalid YAML."""
    if target not in TARGETS:
        raise ValueError("unknown target %r" % target)
    root = Y.compose(text)
    findings = _Checker(file, text, target, runs_on).run(root)
    findings.sort(key=lambda f: (f.line, f.col, f.rule))
    return findings
