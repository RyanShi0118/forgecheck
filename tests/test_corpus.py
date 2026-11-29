"""External oracle: real workflows that run on Forgejo today must not produce errors,
and BookStack's pre-migration GitHub workflows must be flagged for exactly what
BookStack changed by hand when moving to Codeberg (commit a37f903dc7)."""

import glob
import os
import unittest

from helpers import CORPUS, read  # noqa: E402

from forgecheck.rules import check_workflow

FORGEJO_NATIVE = sorted(
    p
    for p in glob.glob(os.path.join(CORPUS, "**", ".forgejo", "workflows", "*.y*ml"), recursive=True)
)


class ForgejoNativeCorpus(unittest.TestCase):
    def test_corpus_is_present(self):
        self.assertGreaterEqual(len(FORGEJO_NATIVE), 80)

    def test_zero_errors_or_warnings(self):
        problems = []
        for path in FORGEJO_NATIVE:
            for target in ("forgejo", "codeberg"):
                for f in check_workflow(path, read(path), target=target):
                    if f.severity == "error" or (target == "forgejo" and f.severity == "warning"):
                        problems.append("%s [%s] %s:%d %s" % (target, f.rule, os.path.relpath(path, CORPUS), f.line, f.message))
        self.assertEqual(problems, [], "\n".join(problems))


class BookStackMigration(unittest.TestCase):
    def test_before_flags_what_bookstack_changed(self):
        before = sorted(glob.glob(os.path.join(CORPUS, "bookstack_before", ".github", "workflows", "*.yml")))
        self.assertEqual(len(before), 6)
        rules = {}
        fc002_fixes = set()
        for path in before:
            for f in check_workflow(path, read(path)):
                rules.setdefault(f.rule, 0)
                rules[f.rule] += 1
                if f.rule == "FC002":
                    fc002_fixes.add(f.edit.replacement)
        # every job ran on ubuntu-24.04 -> BookStack switched all of them to `docker`
        self.assertEqual(rules.get("FC001"), 6)
        # BookStack rewrote setup-php to the exact URL forgecheck proposes
        self.assertEqual(fc002_fixes, {"https://github.com/shivammathur/setup-php@v2"})
        after = read(os.path.join(CORPUS, "bookstack_after", ".forgejo", "workflows", "test-php.yml"))
        self.assertIn("uses: https://github.com/shivammathur/setup-php@v2", after)
        # `sudo systemctl start mysql` relied on GitHub's preinstalled MySQL; BookStack replaced it
        self.assertGreaterEqual(rules.get("FC016", 0), 2)


if __name__ == "__main__":
    unittest.main()
