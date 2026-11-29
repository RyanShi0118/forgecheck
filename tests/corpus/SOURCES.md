# Test corpus provenance

These are real workflow files, copied verbatim and used only as test oracles. Fetched 2026-11-29. Licences were read from each repository's LICENSE file on the same day.

| Directory | Source | License |
|-----------|--------|---------|
| `forgejo__forgejo/` | <https://codeberg.org/forgejo/forgejo>, branch `forgejo`, `.forgejo/workflows/` | GPL-3.0 (LICENSE file) |
| `forgejo__runner/` | <https://code.forgejo.org/forgejo/runner>, branch `main`, `.forgejo/workflows/` | GPL-3.0 (LICENSE file) |
| `forgejo__end-to-end/` | <https://code.forgejo.org/forgejo/end-to-end>, branch `main`, the `**/.forgejo/workflows/` examples | MIT-style (LICENSE file, "Copyright The Forgejo Authors") |
| `bookstack_after/` | <https://codeberg.org/bookstack/bookstack>, branch `development`, `.forgejo/workflows/` | MIT |
| `bookstack_before/` | Same repository at commit `74aa897626e6` (the parent of `a37f903dc7` "CI: Migrated workflows to forgejo"), `.github/workflows/` | MIT |

They are expected to run on Forgejo as-is, so forgecheck must report no errors for them. The BookStack before/after pair records what a real project changed by hand.
