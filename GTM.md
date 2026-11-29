# forgecheck: Go-to-market

## One-line value proposition
**"Leaving GitHub? Run one command to see every CI step that will break on Forgejo/Codeberg, then `--fix` the mechanical ones."**

Proof point for launch posts, measured on uv's real workflows:
- 47 workflows: 486 errors before → **16 errors needing a human** after `forgecheck --fix`. The 16 are 13 GitHub-only `$/` action references used before checkout, plus 3 GitHub attestation steps. About 250 warnings remain to review (mostly ignored `permissions:` blocks and macOS/Windows jobs).
- 88 Forgejo-native workflows: 0 false errors, 0 warnings

## Who feels this pain right now
- **OSS maintainers moving to Codeberg or Forgejo.** In the 2026 wave, gallery-dl, BookStack and Zig moved to Codeberg; Ghostty announced it is leaving GitHub, with the destination not yet announced.
- **Homelab and self-hosters running Forgejo**, who mirror GitHub projects and want their CI to work too.
- **Small companies leaving GitHub Enterprise** for self-hosted Forgejo or Gitea, often for data sovereignty or EU requirements. This is the paying segment later.

## Seed communities (specific)
| Where | Why | How to show up |
|-------|-----|----------------|
| **Hacker News**: Show HN, plus comments in the next "Leaving GitHub" or "Alternatives to GitHub" thread | 3 front-page threads in 2026 had 350–1,050 comments, and CI was the #1 complaint | Show HN: *"forgecheck – find what breaks before moving GitHub Actions to Forgejo"*. Lead with the BookStack before/after demo. |
| **Codeberg**: `Codeberg/Community` issues, Matrix space `#codeberg-space:matrix.org` ([docs](https://docs.codeberg.org/contact/)) | Codeberg's own README says Actions has "no compatibility guarantees" | Offer it as a migration aid; open a docs PR linking it from `docs.codeberg.org/ci/actions`. |
| **Forgejo**: `forgejo/docs` (the "Known list of differences" page says *"may be incomplete"*), Matrix `#forgejo-chat:matrix.org` ([monthly report](https://forgejo.org/2025-05-monthly-update/)), Forgejo's Fediverse account (linked from forgejo.org) | We hold the most complete machine-checked list of differences | Contribute the differences we found back to the docs page, credit forgecheck, and propose a "Migrating from GitHub" section. |
| **r/selfhosted**, **r/homelab**, **r/opensource**, **r/devops** | Forgejo is a top self-hosted Git choice | A "how I moved my CI to Forgejo in 10 minutes" post with real output. |
| **Lobsters** (`devops`, `vcs` tags) | Audience overlaps with Codeberg early adopters | Post the write-up, not the tool page. |
| **Fediverse** (`#Forgejo`, `#Codeberg`, `#LeavingGitHub`) | Where much of the Codeberg crowd lives | A short thread with a GIF of `--fix`. |

## Cold-start launch plan (first 4 weeks)
**Week 0: credibility assets**
1. Publish the repo on **Codeberg** (and mirror it to GitHub for discovery). Dogfood it: forgecheck's own CI runs on Forgejo Actions.
2. Ship `pipx install forgecheck` on PyPI (the name is free).
3. Add a ready-made Forgejo Action, `uses: https://codeberg.org/<owner>/forgecheck@v0`. This makes the tool part of the CI it checks (built-in distribution).
4. Write the case study: "What BookStack changed by hand when moving to Codeberg, and what a tool can do for you." Use the real commit `a37f903dc7`.

**Week 1: launch**
5. Show HN, Tuesday or Wednesday 8–10am ET, with the BookStack demo and the uv numbers.
6. Post the same day on Codeberg Community, Forgejo Matrix and the Fediverse. Cross-post to r/selfhosted on day 2.

**Week 2: borrow distribution**
7. Open PRs or issues in 10 popular repos that announced a Codeberg move but still have `.github/workflows`. Each gets a `--format markdown` migration report: genuinely helpful, and it links back to the tool.
8. Submit the differences list to `forgejo/docs`. Ask to be linked from the "GitHub Actions" page.

**Weeks 3–4: listen and widen**
9. Add the top requested rules from issues, and refresh the `data.forgejo.org` snapshot with a scheduled job.
10. Add a `--target gitea` rule set. Gitea users are the next adjacent audience, and a Gitea project lead asked on HN for compatibility gaps.

**Success metrics:** 300 PyPI installs or Action uses in the first month; 3 upstream docs or reference mentions; 10 migration-report PRs merged.

## Monetization path (after traction)
- **Free forever:** the CLI and the Action.
- **forgecheck for orgs** (~$49–199 per org per month, or a one-time audit): scan every repo in a GitHub organisation through the API, produce a migration-effort report (per repo, per rule, estimated hours), and open batch fix PRs. This is for companies leaving GitHub Enterprise, where migrations are budgeted ("for large corporations it will probably be millions of euros", HN).
- **Consulting funnel:** a fixed-price "CI migration" package for teams moving to self-hosted Forgejo.
