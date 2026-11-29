import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

FIXTURES = os.path.join(HERE, "fixtures")
CORPUS = os.path.join(HERE, "corpus")
GITHUB_REPO = os.path.join(FIXTURES, "github")
WF = os.path.join(GITHUB_REPO, ".github", "workflows")


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def line_of(path, needle, nth=1):
    """1-based line number of the nth line containing `needle`."""
    count = 0
    for i, line in enumerate(read(path).splitlines(), 1):
        if needle in line:
            count += 1
            if count == nth:
                return i
    raise AssertionError("%r not found in %s" % (needle, path))
