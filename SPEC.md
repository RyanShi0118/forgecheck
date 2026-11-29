# forgecheck — MVP Spec

**One-liner:** Find out *before you push* which of your GitHub Actions workflows will break on Forgejo or Codeberg, and why, and fix the mechanical problems automatically.

**Positioning:** forgecheck is a static *migration-semantics* pre-flight check. It runs alongside `forgejo-runner validate`, which checks the schema, and `act`/`fj-act`, which run the workflows. It answers a different question: "this YAML is valid, but will it actually work on Forgejo?"

**Supported target:** Forgejo **v15 (LTS) and later**, including Codeberg. Rules were checked against the docs branches `v15.0`, `v16.0`, `v17.0` and `next`.

## Core user journey
1. A maintainer who is leaving GitHub runs `pipx install forgecheck` (or `pip install .`) and then `forgecheck` in the repo root.
2. forgecheck discovers workflows the same way Forgejo does: `.forgejo/workflows/` if it exists, otherwise `.github/workflows/`. It prints findings, each with a file and line, a severity, a rule ID, a plain-English explanation, a concrete fix and a doc link.
3. The user adds `--target codeberg` to get Codeberg specifics: hosted runner labels `codeberg-tiny|small|medium`, the 2/5/10-minute limits, and no Docker daemon.
4. The user runs `forgecheck --fix`. forgecheck writes **every** workflow, clean ones included, into a new `.forgejo/workflows/`. It rewrites:
   - third-party `uses:` lines to `https://github.com/...`
   - artifact v4 actions to Forgejo's patched forks
   - `runs-on` labels to the chosen label
   - OIDC permissions to `enable-openid-connect`
   - local `./.github/workflows/x.yml` references to the new directory

   Comments and formatting are preserved, and the originals are never touched. If `.forgejo/workflows/` already exists and forgecheck did not create it, `--fix` refuses to write.
5. **Aha:** the push to Forgejo gets past "job never picked up" and "action not found". The remaining items are exactly the ones the report marked as manual, plus an info list of third-party actions to smoke-test. A rewritten action is *fetchable*, which does not guarantee it *works*.

## Scope

### In scope (MVP)
- CLI: `forgecheck [PATHS...] [--target forgejo|codeberg] [--format text|json|markdown] [--fix] [--out-dir DIR] [--runs-on LABEL] [--min-severity LEVEL] [--no-color]`
  - `PATHS` may be repo roots, workflow directories or individual files.
- Line-accurate YAML analysis using the PyYAML node graph. Fixes are byte-precise text edits, so comments survive.
- Handles every `uses:` form: `owner/repo@ref`, `owner/repo/sub/path@ref`, full URLs, `./local`, `docker://`, SHA pins and expressions (expressions are skipped).
- Rules (sources are in `RESEARCH.md`):

| ID | Severity | Detects | Auto-fix |
|----|----------|---------|----------|
| FC001 | **warning** (forgejo) / **error** (codeberg) | `runs-on` uses a GitHub-hosted label (`ubuntu-*`, `macos-*`, `windows-*`). On self-hosted Forgejo it only works if a runner registered that label. Codeberg's hosted labels are known, so there it is an error. macOS/Windows get an extra note that Forgejo runners are Linux-first. | yes: `--runs-on LABEL`, or `codeberg-small` for the codeberg target |
| FC002 | error | `uses: owner/repo@ref` not mirrored on `data.forgejo.org` (Forgejo's default `DEFAULT_ACTIONS_URL`, from a dated snapshot). Admins can change the default; the fix is correct either way, and it is the form Forgejo's docs "strongly recommend". | yes: rewrite to `https://github.com/owner/repo@ref` |
| FC003 | error | `actions/upload-artifact` / `actions/download-artifact` at `@v4` or later. Docs: "must use v3 or patched v4". SHA pins are reported as unverifiable at info level. | yes: rewrite to `https://data.forgejo.org/forgejo/{upload,download}-artifact@v4` |
| FC004 | error | Trigger events with no Forgejo mapping, which never fire (`workflow_run`, `merge_group`, `repository_dispatch`, `check_run`, `check_suite`, `deployment`, `deployment_status`, `discussion`, `discussion_comment`, `label`, `milestone`, `page_build`, `public`, `status`, `watch`, `branch_protection_rule`, `member`, `project`, `project_card`, `project_column`) | no |
| FC005 | error | `permissions: id-token: write`, because OIDC is enabled with `enable-openid-connect: true` | yes: inserts the key at the same level (requires Forgejo ≥ v15) |
| FC006 | warning | Other job-level `permissions:` blocks are ignored | no |
| FC007 | warning | Job-level `continue-on-error` is ignored (the step-level key works) | no |
| FC008 | error | Actions that likely depend on GitHub-only services: Pages deploy, CodeQL, artifact attestations, dependency review | no |
| FC009 | warning | Reusable workflow from another repo (`org/repo/.github/workflows/x.yml@ref`) resolves on the Forgejo instance, not GitHub. After the fix, a non-fixable follow-up remains: the GitHub-hosted workflow's own jobs are unchecked. | yes: prefix `https://github.com/` (this disables workflow expansion) |
| FC010 | warning | `github.<key>` used in an expression where the key is a GitHub context key missing from the Forgejo runner's `GithubContext` struct | no |
| FC011 | warning | `run:` steps calling the GitHub CLI `gh`, which talks to github.com by default ("likely") | no |
| FC012 | warning (codeberg) | Docker-daemon actions (`docker/build-push-action`, `docker/setup-buildx-action`, `docker/bake-action`) on Codeberg hosted runners | no |
| FC013 | info (codeberg) | An explicit `timeout-minutes` above 10 on Codeberg hosted runners (2/5/10-minute caps) | no |
| FC014 | warning | `download-artifact` with `run-id:` (cross-run artifacts are unsupported, forgejo#8004) | no |
| FC015 | info | A third-party action that is now fetched from GitHub: it is fetchable, but smoke-test it because it may call GitHub APIs | no |
| FC016 | warning | A job still on a GitHub-hosted label with no `container:` whose `run:` uses `systemctl`/`service … start` (GitHub's VM ships services such as MySQL), or `sudo` (absent from the Debian + Node.js default image; skipped for Codeberg's act image). Found in BookStack's real migration. | no |
| FC017 | warning | `id-token: write`: Forgejo issues OIDC tokens with `iss` = `<instance>/api/actions`, so trust relationships must be recreated. This stays after the FC005 fix. | no |
| FC018 | error | GitHub's `$/path` same-repository `uses:` syntax (not among Forgejo's documented forms) | yes for job-level uses; for steps only if an earlier `actions/checkout` (no `path`/`repository`) exists |
| FC019 | info | `uses:` values forgecheck cannot interpret | no |

Dropped after source review: a job `environment:` rule (no source describes Forgejo's behaviour) and a `services:` rule on Codeberg (the README rules out only the Docker daemon).

- Output: colored text (TTY), JSON (stable schema), Markdown (for a migration issue or PR).
- Exit codes: `0` no errors, `1` at least one error-level finding, `2` usage error, unreadable path or unparseable YAML.

### Out of scope (explicitly excluded)
- Converting to Woodpecker, GitLab CI or other CI systems.
- Migrating issues, PRs, releases, secrets or the repo (Forgejo's built-in migrator does this).
- Live network checks of action availability (the mirror list is a dated, documented snapshot).
- Gitea-specific rules (Gitea's default actions URL is GitHub, so it needs a different rule set).
- Schema validation (`forgejo-runner validate` does this), expression evaluation and running workflows.
- A web UI, accounts or telemetry.

## Architecture

```
forgecheck/
├── pyproject.toml           # metadata, console_script `forgecheck`, dep: PyYAML
├── src/forgecheck/
│   ├── __init__.py          # __version__
│   ├── __main__.py          # python -m forgecheck
│   ├── cli.py               # argparse, discovery (Forgejo precedence), exit codes
│   ├── yamlmap.py           # PyYAML compose → position-aware helpers (YAML 1.1 `on:` safe)
│   ├── knowledge.py         # sourced facts: mirror snapshot, events, labels, context keys
│   ├── rules.py             # rule functions → Finding
│   ├── fixer.py             # applies Edit objects bottom-up; output-dir safety
│   └── report.py            # text / json / markdown
├── tests/
│   ├── fixtures/github/.github/workflows/*.yml   # realistic GitHub workflows
│   ├── fixtures/clean/.github/workflows/ok.yml
│   ├── corpus/                                   # real Forgejo-native workflows (external oracle)
│   ├── test_rules.py · test_fixer.py · test_cli_e2e.py · test_corpus.py
├── README.md · GTM.md · RESEARCH.md
```

**Data model**
```python
Edit(start: int, end: int, replacement: str)   # absolute character offsets in the file text
Finding(rule, severity, file, line, col, message, hint, doc, edit: Optional[Edit])
```
JSON report: `{"tool": "forgecheck", "version": 1, "target": "forgejo", "files_scanned": N, "summary": {"error": n, "warning": n, "info": n}, "findings": [{rule, severity, file, line, col, message, hint, doc, fixable}]}`

## Acceptance criteria
1. **Detection:** `forgecheck tests/fixtures/github` exits `1` and reports every rule FC001–FC011 and FC014–FC017 (FC018/FC019 in unit tests) (plus FC012–FC013 under `--target codeberg`) at the exact asserted file:line.
2. **No false positives:** a clean GitHub workflow (`runs-on: docker`, `actions/checkout@v4`, push trigger) gives zero findings and exits `0`. The real-world Forgejo-native corpus in `tests/corpus/` (Forgejo's own CI, forgejo/runner, the forgejo/end-to-end examples and BookStack's migrated workflows, 88 files) gives **zero errors on either target, and zero warnings on `forgejo`**. BookStack's pre-migration GitHub workflows are flagged for exactly what BookStack changed by hand.
3. **Safe, faithful fix:**
   - `--fix` writes every workflow to `.forgejo/workflows/`.
   - A re-scan of the output shows no remaining *fixable* FC002/FC003/FC005/FC009 findings, and no FC001 for `ubuntu-*` labels when `--runs-on` is given. macOS/Windows labels and matrix labels that are also compared elsewhere in the job are left for manual review. The FC009 and FC017 follow-ups remain visible.
   - Every comment line survives.
   - Source files stay byte-identical.
   - A second `--fix` gives identical output.
   - A pre-existing `.forgejo/workflows/` that forgecheck didn't create makes it exit `2` without writing anything.
4. **Machine output:** `--format json` parses, matches the schema, and its counts equal the text summary.
5. **Robustness:** malformed YAML or a missing path gives a one-line error and exit `2`, never a traceback. `python -m unittest` passes on Python 3.9.
