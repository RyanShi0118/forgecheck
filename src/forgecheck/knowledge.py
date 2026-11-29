"""Sourced facts about Forgejo Actions that the rules rely on.

Every constant here is tied to a primary source (see RESEARCH.md, "Rule sources").
Snapshot date for network-derived data: 2026-11-29. Verified against the Forgejo
docs branches v15.0 (LTS), v16.0, v17.0 and next.
"""

SNAPSHOT_DATE = "2026-11-29"
MIN_FORGEJO_VERSION = "15.0"

DOCS = "https://forgejo.org/docs/latest/user/actions"
DOC_REFERENCE = DOCS + "/reference/"
DOC_GITHUB_DIFF = DOCS + "/github-actions/"
DOC_ARTIFACTS = DOCS + "/advanced-features/#artifacts"
DOC_RUNS_ON = DOC_REFERENCE + "#jobsjob_idruns-on"
DOC_USES = DOC_REFERENCE + "#jobsjob_idstepsuses"
DOC_JOB_USES = DOC_REFERENCE + "#jobsjob_iduses"
DOC_OIDC = DOC_REFERENCE + "#enable-openid-connect"
DOC_EVENTS = DOC_REFERENCE + "#on"
DOC_CONTEXT = DOC_REFERENCE + "#forgejo"
DOC_CODEBERG = "https://codeberg.org/actions/meta"
DOC_ARTIFACT_CROSS_RUN = "https://codeberg.org/forgejo/forgejo/issues/8004"

DEFAULT_ACTIONS_URL = "https://data.forgejo.org"

# Public repositories that exist on data.forgejo.org (Forgejo's default
# DEFAULT_ACTIONS_URL) in the orgs that matter for GitHub-style `uses:` lines.
# Source: data.forgejo.org API /api/v1/orgs/{org}/repos, taken on SNAPSHOT_DATE.
# A relative `uses: owner/repo@ref` resolves only if owner/repo is in here.
DATA_FORGEJO_REPOS = frozenset("""
actions/cache actions/cascading-pr actions/checkout actions/download-artifact
actions/forgejo-release actions/git-backporting actions/git-pages actions/go-hashfiles
actions/go-versions actions/renovate-config actions/setup-forgejo actions/setup-go
actions/setup-node actions/setup-python actions/upload-artifact
ansible-actions/ansible-lint-action ansible-actions/j2lint-action ansible-actions/yamllint-action
aquasecurity/trivy-action aws-actions/amazon-ecr-login aws-actions/configure-aws-credentials
azure/setup-helm camptocamp/setup-dagger
docker/actions-toolkit docker/bake-action docker/build-push-action docker/login-action
docker/metadata-action docker/setup-buildx-action docker/setup-qemu-action
extractions/setup-just
forgejo/create-or-update-comment forgejo/download-artifact forgejo/forgejo-build-publish
forgejo/forgejo-curl forgejo/hello-world-docker-action forgejo/release-notes-assistant
forgejo/reply forgejo/set-milestone forgejo/test-setup-forgejo-docker forgejo/upload-artifact
git-pages/git-pages git-pages/git-pages-cli
helm/chart-testing-action helm/kind-action
infrastructure/issue-action infrastructure/next-digest infrastructure/wakeup-on-logs
oven-sh/setup-bun peter-evans/create-pull-request pnpm/action-setup pre-commit/action
redhat-actions/buildah-build redhat-actions/push-to-registry
sigstore/cosign-installer tj-actions/changed-files webfactory/ssh-agent
""".split())

# Hosts that are Forgejo instances serving the Forgejo-maintained action forks.
FORGEJO_ACTION_HOSTS = ("data.forgejo.org", "code.forgejo.org")

# Artifact actions: upstream v4+ does not work on Forgejo ("must use v3 or patched v4").
# Source: advanced-features.md#artifacts (v15.0 .. next).
ARTIFACT_ACTIONS = {
    "actions/upload-artifact": "https://data.forgejo.org/forgejo/upload-artifact@v4",
    "actions/download-artifact": "https://data.forgejo.org/forgejo/download-artifact@v4",
}

# Events Forgejo can trigger. Sources: reference.md (documented) and
# forgejo/forgejo modules/actions/github.go (event mapping in the server).
SUPPORTED_EVENTS = frozenset("""
push pull_request pull_request_target pull_request_review pull_request_review_comment
pull_request_comment issues issue_comment release schedule workflow_dispatch workflow_call
create delete fork gollum registry_package
""".split())

# GitHub Actions events with no Forgejo mapping: workflows triggered only by these never run.
UNSUPPORTED_EVENTS = frozenset("""
workflow_run merge_group repository_dispatch check_run check_suite deployment
deployment_status discussion discussion_comment label milestone page_build public
status watch branch_protection_rule member project project_card project_column
""".split())

# GitHub-hosted runner labels. Forgejo runner labels depend entirely on how each
# runner was registered (reference.md#jobsjob_idruns-on).
GITHUB_LINUX_LABEL_PREFIXES = ("ubuntu-",)
GITHUB_OTHER_OS_LABEL_PREFIXES = ("macos-", "windows-")

# Codeberg hosted runners (codeberg.org/actions/meta README).
CODEBERG_LABELS = {"codeberg-tiny": 2, "codeberg-small": 5, "codeberg-medium": 10}
CODEBERG_LABELS.update({k + "-lazy": v for k, v in list(CODEBERG_LABELS.items())})
CODEBERG_DEFAULT_LABEL = "codeberg-small"
CODEBERG_MAX_MINUTES = 10

# Actions needing a Docker daemon, which Codeberg's hosted runners do not support.
DOCKER_DAEMON_ACTIONS = frozenset(
    ["docker/build-push-action", "docker/setup-buildx-action", "docker/bake-action"]
)

# Actions that (very likely) depend on GitHub-only services. Kept short on purpose.
GITHUB_ONLY_ACTIONS = {
    "actions/deploy-pages": "GitHub Pages deployment",
    "actions/configure-pages": "GitHub Pages configuration",
    "actions/upload-pages-artifact": "GitHub Pages artifact upload",
    "github/codeql-action": "GitHub code scanning (CodeQL)",
    "actions/attest-build-provenance": "GitHub artifact attestations",
    "actions/attest": "GitHub artifact attestations",
    "actions/attest-sbom": "GitHub artifact attestations",
    "actions/dependency-review-action": "GitHub dependency graph",
}

# Keys of the `github` context that GitHub documents but that are absent from the
# Forgejo runner's GithubContext struct (code.forgejo.org/forgejo/runner
# act/model/github_context.go) and from the Forgejo context reference.
MISSING_GITHUB_CONTEXT_KEYS = frozenset("""
action_status actor_id env ref_protected repository_id repository_owner_id repositoryUrl
secret_source triggering_actor workflow_sha
""".split())
