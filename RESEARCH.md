# Opportunity Research (Phases 1–2)

Research date: 2026-11-29. Defaults assumed because the brief's configuration was left blank:
**Format:** CLI / open-source dev tool · **Domain:** open · **Stack:** lightest possible (Python 3.9 + 1 dep) · **Mode:** Full-Auto.

---

## Phase 1 — Candidate opportunities

### 1. GitHub Actions → Forgejo/Codeberg migration checker ✅ selected
- **Audience:** Maintainers and small teams moving repos from GitHub to Codeberg or self-hosted Forgejo. This was a large trend in 2026, driven by GitHub outages, AI-training ToS changes and supply-chain/sovereignty concerns.
- **Pain:** CI is the hardest part of the move. Forgejo Actions *looks* like GitHub Actions, but many workflows fail in non-obvious ways:
  - `uses: foo/bar@v4` resolves against `data.forgejo.org`, not GitHub.
  - `runs-on: ubuntu-latest` waits forever for a runner.
  - `permissions:` is silently ignored.
  - artifact v4 actions break.
  - `workflow_run` never fires.

  Today people find these one failed push at a time.
- **Existing solutions & flaws:** Forgejo's own doc says it is *"not designed to be compatible"*, and its list of differences *"may be incomplete"*. The facts are scattered across a 84 KB reference page, a mirror list nobody publishes, and Codeberg's runner README. A GitHub repo search for a Forgejo/Gitea compatibility checker or linter returned **0 results** (`forgejo actions compatibility`, `gitea actions lint`, `forgejo actions checker`), and so did code.forgejo.org search. A web search found nothing either. **Not checked:** Codeberg's repo search API returned HTTP 429 (rate-limited) on two attempts, so a Codeberg-hosted competitor cannot be ruled out. Adjacent tools:
  - `actionlint` validates against GitHub semantics only.
  - [`forgejo-runner validate`](https://forgejo.org/docs/next/user/actions/troubleshooting/) (runner ≥ v9) checks the **schema**: is the YAML well-formed for Forgejo? It does not check *migration semantics*: whether actions resolve, whether runner labels exist, ignored `permissions`, events that never fire, or artifact v4.
  - [fj-act](https://codeberg.org/gnoblet/fj-act) runs workflows locally in Docker, which is slow and needs a working setup.

  forgecheck runs alongside these as a fast static pre-flight check.
- **Evidence:**
  - [Ghostty is leaving GitHub](https://news.ycombinator.com/item?id=47939579): 3,521 points, 1,051 comments (2026-04-28).
  - [Moving from GitHub to Codeberg, for lazy people](https://news.ycombinator.com/item?id=47530330): 638 points, 352 comments. It quotes the article: *"The by far nastiest part is CI."* One commenter: *"Forgejo Actions says that it's mostly the same as Github Actions syntax, meaning you still have to double-check that everything still works the same… if you don't know what the corner cases are then you have to double-check everything."* ([comment](https://news.ycombinator.com/item?id=47538631))
  - [Leaving GitHub for Forgejo](https://news.ycombinator.com/item?id=48121266): 634 points, 362 comments. Commenters say *"Some, but not all, actions are even interchangeable"* and *"it is not as easy to mirror… CI configuration, to Forgejo"*.
  - [Ask HN: Alternatives to GitHub](https://news.ycombinator.com/item?id=49331033): 649 points, 437 comments (2026-08-17). A Gitea project lead asks for *"any compatibility gaps that you've run into"*. Another commenter: *"it's not 100% compatible… many of your workflows might 'just work'"*.
  - Primary docs: [Forgejo: Familiarity instead of compatibility](https://forgejo.org/docs/next/user/actions/github-actions/) and [Codeberg hosted Actions: "no compatibility guarantees"](https://codeberg.org/actions/meta).

### 2. Self-hosted replacement for Gmail's POP fetcher ("Check mail from other accounts")
- **Audience:** People who read old ISP, Yahoo or hosted-domain mailboxes inside Gmail.
- **Pain:** Google is removing POP fetch and Gmailify. Existing users lose it in **January 2027**, so mail silently stops arriving.
- **Existing solutions & flaws:** Paid SaaS (Pop3Fetch ≤$5/mo, MailBridge, ForwardMyInbox) all require handing over mailbox credentials. Forwarding breaks SPF/DMARC.
- **Evidence:** [Google help page](https://support.google.com/mail/answer/16604719), [The Register](https://www.theregister.com/2026/01/05/gmail_dropping_pop3/), [Ask HN: How are you handling Gmail ending POP3?](https://news.ycombinator.com/item?id=46763892), and support articles from [Porkbun](https://kb.porkbun.com/article/280-why-is-my-hosted-email-address-no-longer-working-in-gmail) and [Plusnet](https://community.plus.net/t5/Email/Gmail-Fetching-emails-from-third-party-accounts-with-POP-no/m-p/2039988).
- **Why it lost:** It is **already saturated**. A GitHub search found 15+ self-hosted clones updated in the last 60 days, among them `YoRyan/turbogmailify`, `tdferreira/inboxbridge`, `luskan/mailsluice`, `aiguru-info/gmail-replacement-email-collector` and `christianlouis/InboxConverge`. Several SaaS products exist too.

### 3. AI-crawler bandwidth / cost analyzer for server logs
- **Audience:** Self-hosters, wiki and forge operators, small sites on metered hosting.
- **Pain:** AI scrapers drive bandwidth bills and outages.
- **Evidence:**
  - [We can't have nice things because of AI scrapers](https://news.ycombinator.com/item?id=46608840): 465 points, 266 comments.
  - [Gentoo bugzilla closed due to AI scraper overload](https://news.ycombinator.com/item?id=49221864): 174 points.
  - [The Register](https://www.theregister.com/2025/08/29/ai_web_crawlers_are_destroying/).
  - [Meta's AI keeps scraping my community website (£25/mo)](https://pub.towardsai.net/500e55f24755).
- **Why it lost:** The pain is about *mitigation*, and that space is crowded with Anubis, Miasma, iocaine and Caddy Defender. Pure *analysis* is already covered by Cloudflare AI Crawl Control, the Screaming Frog log analyser, an Apify actor and many awk recipes. Willingness to pay is low.

### 4. Bulk converter for Microsoft Publisher `.pub` files after end of support
- **Audience:** Churches, schools and small businesses with archives of Publisher files.
- **Pain:** [Publisher is unsupported after October 2026](https://support.microsoft.com/en-us/publisher). Microsoft's bulk-to-PDF PowerShell script needs a licensed Publisher install, and there is [no official bulk .pub→.docx path](https://learn.microsoft.com/en-us/answers/questions/5809729/help-converting-pub-files).
- **Evidence:** Microsoft Q&A threads: [help converting pub files](https://learn.microsoft.com/en-us/answers/questions/5809729/help-converting-pub-files), [MS should provide an option to save publisher file](https://learn.microsoft.com/en-us/answers/questions/5852751/ms-should-provide-an-option-to-save-publisher-file), [can I migrate my publisher files](https://learn.microsoft.com/en-us/answers/questions/5780232/can-i-migrate-my-publisher-files-what-replaces-it).
- **Why it lost:** Feasibility. Output quality depends entirely on libmspub/LibreOffice rendering, which is not installed here and which we can't improve in one cycle. Online converters already handle single files.

*Dropped during research for lacking first-party user threads (Rule 1): Stripe "true fee" auditor (vendor blogs only) and German 2027 e-invoicing generator (vendor blogs only, plus a flood of free generators from Lexware, PDF24, Finom and Qonto).*

---

## Phase 2 — Scoring (1–5)

| # | Candidate | Pain | Monetization / Distribution | Competitive gap | MVP feasibility | **Total** |
|---|-----------|:---:|:---:|:---:|:---:|:---:|
| 1 | **Forgejo Actions migration checker** | 4 | 3 | 4 | 5 | **16** |
| 2 | Gmail POP fetch replacement | 5 | 3 | 1 | 4 | 13 |
| 3 | AI-crawler log analyzer | 3 | 2 | 2 | 5 | 12 |
| 4 | Publisher `.pub` bulk converter | 4 | 3 | 3 | 1 | 11 |

**Decision: build #1, `forgecheck`.**

- **Pain 4:** It blocks a migration that thousands of projects are actively doing, and each wrong guess costs a push→wait→fail cycle. It is not 5 because it is mostly a one-time cost per repo.
- **Monetization/Distribution 3:** Direct willingness to pay is modest. Distribution is excellent, though: the topic hit the HN front page several times in 2026, there are Codeberg and Fediverse communities, and the tool can also run *as a CI step*. Later revenue paths: org-wide scans and migration audits for companies leaving GitHub Enterprise (*"for large corporations it will probably be millions of euros"*, [HN](https://news.ycombinator.com/item?id=49341467)).
- **Gap 4:** No migration-semantics checker exists, and the vendor admits its difference list is incomplete. It is not 5 because `forgejo-runner validate` already covers schema errors.
- **Feasibility 5:** Static analysis of YAML with sourced rules, deterministic and fully testable offline.

**Why the others lost:**
- **#2:** Real pain, but the market filled in a few months (15+ open-source projects plus SaaS).
- **#3:** Crowded mitigation space and weak willingness to pay.
- **#4:** Output quality would depend on a third-party renderer outside our control.

## Rule sources (all rules in the tool cite one of these)
- Forgejo reference: <https://forgejo.org/docs/next/user/actions/reference/> (source: `codeberg.org/forgejo/docs`, `docs/user/actions/reference.md`)
- Forgejo vs GitHub differences: <https://forgejo.org/docs/next/user/actions/github-actions/>
- Artifacts v4 caveat: <https://forgejo.org/docs/next/user/actions/advanced-features/#artifacts>
- Runner GitHub-context struct: `code.forgejo.org/forgejo/runner`, `act/model/github_context.go` (main, 2026-11-29)
- Version check: facts diffed across the docs branches `v15.0` (LTS), `v16.0`, `v17.0` and `next`. `enable-openid-connect` and `concurrency` are absent in `v11.0`.
- Workflow directory precedence: <https://forgejo.org/docs/next/user/actions/overview/>
- Event mapping in the server source: `codeberg.org/forgejo/forgejo`, `modules/actions/github.go`
- Codeberg hosted runners (labels, limits, no Docker daemon): <https://codeberg.org/actions/meta>
- Actions mirrored on `data.forgejo.org`: live API listing taken 2026-11-29 (`/api/v1/repos/search?mode=mirror`)
