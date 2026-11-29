# forgecheck

**Find out what will break before you move your GitHub Actions to Forgejo or Codeberg, and fix the mechanical problems automatically.**

Forgejo Actions *looks* like GitHub Actions, but Forgejo itself says it is ["not designed to be compatible"](https://forgejo.org/docs/latest/user/actions/github-actions/). Workflows fail in ways you discover one push at a time:

- `uses: dtolnay/rust-toolchain@stable` is fetched from `data.forgejo.org`, not GitHub, so the action is not found.
- `runs-on: ubuntu-latest` waits forever, because no runner has that label.
- `actions/upload-artifact@v4` breaks; Forgejo needs v3 or a patched v4.
- `permissions: id-token: write` is silently ignored, so there is no OIDC token.
- `on: workflow_run` never fires.

forgecheck is a fast, offline, static pre-flight check for these *migration semantics*. It complements `forgejo-runner validate`, which checks the schema, and `act`/`fj-act`, which run the workflows.

```
$ forgecheck
.github/workflows/ci.yml
    23:15  error   FC002  `dtolnay/rust-toolchain@stable` is resolved against https://data.forgejo.org (Forgejo's default actions URL), where `dtolnay/rust-toolchain` does not exist (snapshot 2026-11-29).
             fix: Use the full URL `https://github.com/dtolnay/rust-toolchain@stable` (auto-fixable). Forgejo's docs strongly recommend fully qualified URLs. [auto-fixable]
             docs: https://forgejo.org/docs/latest/user/actions/reference/#jobsjob_idstepsuses
    27:15  error   FC003  `actions/upload-artifact` v4 does not work on Forgejo: artifact actions must be v3 or Forgejo's patched v4.
...
8 errors, 16 warnings, 1 info in 3 files (6 auto-fixable: run with --fix)
```

## Install & run

Requires Python ≥ 3.9. The only dependency is PyYAML.

```bash
pipx install .            # or: python3 -m venv .venv && .venv/bin/pip install .
forgecheck                # check the repo in the current directory
forgecheck path/to/repo --target codeberg
forgecheck --fix --runs-on docker        # write converted copies to .forgejo/workflows/
forgecheck --format json  # machine-readable; also: --format markdown (paste into a migration issue)
```

| Option | Meaning |
|--------|---------|
| `PATHS…` | Repo roots, workflow directories or files (default `.`). Repos are read the way Forgejo reads them: `.forgejo/workflows/` if it exists, else `.github/workflows/`. |
| `--target forgejo\|codeberg` | `codeberg` adds the hosted-runner rules (labels `codeberg-tiny/small/medium`, 2/5/10-minute limits, no Docker daemon) and treats GitHub labels as errors. |
| `--fix` | Writes **every** workflow, converted, to `<repo>/.forgejo/workflows/`. Originals are never modified. |
| `--out-dir DIR` | Where `--fix` writes. Required for single files or for repos that already use `.forgejo/workflows/`. |
| `--runs-on LABEL` | Label to substitute for `ubuntu-*` when fixing. Defaults to `codeberg-small` for `--target codeberg`. |
| `--min-severity info\|warning\|error` | Hide lower-severity findings. |
| `--no-color` | Plain output (color is also off when not a TTY or `NO_COLOR` is set). |

**Exit codes:** `0` no errors · `1` error-level findings remain (after `--fix`: errors that need manual work) · `2` usage error, unreadable path or invalid YAML.

No environment variables are required. `NO_COLOR` is honoured.

### What `--fix` does
- Rewrites un-mirrored `uses:` lines to `https://github.com/owner/repo@ref`, keeping your quoting and comments.
- Rewrites artifact v4+ actions to `https://data.forgejo.org/forgejo/{upload,download}-artifact@v4`.
- Rewrites `ubuntu-*` labels (top-level, lists and matrix entries) to `--runs-on`. A matrix label is left alone when it is also compared elsewhere in the job (`if: matrix.os == 'ubuntu-latest'`) or when entries would collapse into one label.
- Inserts `enable-openid-connect: true` next to `permissions: id-token: write`. The FC017 follow-up remains, because the token issuer changes.
- Prefixes remote reusable workflows with `https://github.com/`. Their own jobs stay unchecked, and a follow-up says so.
- Rewrites `$/path` to `./path` where that is safe.
- Relocates local `./.github/workflows/x.yml` references.
- Adds a header listing the **manual follow-ups**, for example `sudo` in a job or a GitHub-only action.

Safety rules:
- Forgejo ignores `.github/workflows` once `.forgejo/workflows` exists, so `--fix` copies *all* workflows.
- It refuses to write into a `.forgejo/workflows/` holding files it did not generate.
- It refuses to overwrite its own output if you edited it (each file carries a SHA-256 of its body).
- Re-running `--fix` is idempotent.

A rewritten action is **fetchable, not guaranteed to work**. Actions that call the GitHub API or assume GitHub's runner image may still fail, which is why each one gets an `FC015` info finding.

## Rules

| ID | Severity | What it catches |
|----|----------|-----------------|
| FC001 | warning (forgejo) / error (codeberg) | GitHub-hosted `runs-on` labels (`ubuntu-*`, `macos-*`, `windows-*`), including matrix values |
| FC002 | error | `uses: owner/repo@ref` not present on `data.forgejo.org` (Forgejo's default `DEFAULT_ACTIONS_URL`) |
| FC003 | error | `actions/upload-artifact` / `download-artifact` ≥ v4 (SHA pins are resolved via a `# vX` comment) |
| FC004 | error | Trigger events Forgejo never fires (`workflow_run`, `merge_group`, `repository_dispatch`, …) |
| FC005 | error | `permissions: id-token: write` without `enable-openid-connect: true` |
| FC006 | warning | `permissions:` blocks (ignored by Forgejo) |
| FC007 | warning | Job-level `continue-on-error` (ignored; step-level works) |
| FC008 | error | Actions that most likely need GitHub-only services (Pages deploy, CodeQL, attestations, dependency review) |
| FC009 | warning | Remote reusable workflows (`org/repo/.github/workflows/x.yml@ref`) resolved on your Forgejo instance |
| FC010 | warning | `github.*` context keys the Forgejo runner does not provide (`repository_id`, `triggering_actor`, …) |
| FC011 | warning | `run:` steps calling the GitHub CLI `gh` |
| FC012 | warning (codeberg) | Docker-daemon actions on Codeberg hosted runners |
| FC013 | info (codeberg) | `timeout-minutes` above Codeberg's 10-minute cap |
| FC014 | warning | `download-artifact` from another run (`run-id`) |
| FC015 | info | Action fetched from GitHub: smoke-test it |
| FC016 | warning | Jobs still on a GitHub VM label that use `sudo` or start system services (`systemctl start mysql`) |
| FC017 | warning | `id-token: write`: Forgejo's OIDC issuer is `<instance>/api/actions`, so cloud trust relationships must be recreated |
| FC018 | error | GitHub's `$/path` same-repository `uses:` syntax |
| FC019 | info | `uses:` values forgecheck cannot interpret |

Every rule is traced to a primary source: Forgejo docs v15.0 (LTS) through `next`, the forgejo/runner and forgejo/forgejo source, Codeberg's runner README, and a dated snapshot of `data.forgejo.org`. See [RESEARCH.md](RESEARCH.md). **Supported target: Forgejo ≥ v15.** OIDC (`enable-openid-connect`) does not exist in v11.

## How it is verified
`python -m unittest discover -s tests -t tests` (Python 3.9, 49 tests):
- **Rule tests** assert each finding at its exact file:line against realistic fixtures in `tests/fixtures/`.
- **Fix tests** check:
  - comments survive and originals stay byte-identical
  - a re-scan finds no fixable issues
  - `--fix` is idempotent
  - foreign or hand-edited output directories are refused
- **CLI end-to-end tests** run in a subprocess: exit codes, the JSON schema, JSON and text counts matching, Markdown output, invalid YAML. Set `FORGECHECK_USE_SCRIPT=1` to run them through the installed console script.
- **External oracle (`tests/corpus/`, 94 real files):**
  - 88 Forgejo-native workflows (Forgejo's own CI, forgejo/runner, the forgejo/end-to-end examples and BookStack's migrated CI) produce **zero errors and zero warnings**.
  - BookStack's pre-migration GitHub workflows are flagged for exactly what BookStack changed by hand when it moved to Codeberg, including the identical `https://github.com/shivammathur/setup-php@v2` rewrite.

Limits: this is static analysis. It does not run your workflows and cannot know which labels your runners have registered. The mirror list is a snapshot; when your instance's admin changed `DEFAULT_ACTIONS_URL`, FC002 is still a safe recommendation, because absolute URLs work everywhere.

## Architecture
```
src/forgecheck/
  cli.py        discovery (Forgejo precedence), options, exit codes, --fix orchestration
  yamlmap.py    PyYAML compose() → nodes with exact positions (immune to YAML 1.1 `on:` → True)
  knowledge.py  sourced facts: data.forgejo.org snapshot, events, labels, context keys, Codeberg limits
  rules.py      FC001–FC016 → Finding(rule, severity, file, line, col, message, hint, doc, edit)
  fixer.py      applies character-span edits bottom-up; header with follow-ups + SHA-256; dir safety
  report.py     text / JSON / Markdown
```
Fixes are byte-precise swaps of scalar spans or line inserts, never a YAML re-dump. That is why comments, anchors, quoting and formatting survive.

## License
MIT (see `LICENSE`).
