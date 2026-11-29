"""Text, JSON and Markdown renderers."""

import json
from collections import OrderedDict
from typing import Dict, List, Sequence

from .rules import Finding

_COLORS = {"error": "\033[31m", "warning": "\033[33m", "info": "\033[36m"}
_DIM, _BOLD, _RESET = "\033[2m", "\033[1m", "\033[0m"


def summarize(findings: Sequence[Finding]) -> Dict[str, int]:
    out = {"error": 0, "warning": 0, "info": 0}
    for f in findings:
        out[f.severity] += 1
    return out


def _by_file(findings):
    groups = OrderedDict()
    for f in findings:
        groups.setdefault(f.file, []).append(f)
    return groups


def _plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def summary_line(findings: Sequence[Finding], files_scanned: int) -> str:
    s = summarize(findings)
    fixable = sum(1 for f in findings if f.fixable)
    text = "%s, %s, %s in %s" % (
        _plural(s["error"], "error"),
        _plural(s["warning"], "warning"),
        _plural(s["info"], "info"),
        _plural(files_scanned, "file"),
    )
    if fixable:
        text += " (%d auto-fixable: run with --fix)" % fixable
    return text


def render_text(findings: Sequence[Finding], files_scanned: int, color: bool = False, notes: List[str] = ()) -> str:
    def c(code, s):
        return code + s + _RESET if color else s

    lines = []
    for note in notes:
        lines.append(c(_DIM, "note: " + note))
    for file, items in _by_file(findings).items():
        lines.append(c(_BOLD, file))
        for f in items:
            sev = c(_COLORS[f.severity], "%-7s" % f.severity)
            lines.append("  %4d:%-3d %s %s  %s" % (f.line, f.col, sev, f.rule, f.message))
            if f.hint:
                lines.append("             %s %s%s" % (c(_DIM, "fix:"), f.hint, " [auto-fixable]" if f.fixable else ""))
            if f.doc:
                lines.append("             %s %s" % (c(_DIM, "docs:"), f.doc))
        lines.append("")
    if not findings:
        lines.append("No migration problems found.")
    lines.append(summary_line(findings, files_scanned))
    return "\n".join(lines) + "\n"


def render_json(findings: Sequence[Finding], files_scanned: int, target: str) -> str:
    doc = {
        "tool": "forgecheck",
        "version": 1,
        "target": target,
        "files_scanned": files_scanned,
        "summary": summarize(findings),
        "findings": [f.to_dict() for f in findings],
    }
    return json.dumps(doc, indent=2) + "\n"


def render_markdown(findings: Sequence[Finding], files_scanned: int, target: str) -> str:
    lines = [
        "## Forgejo migration report (target: %s)" % target,
        "",
        summary_line(findings, files_scanned),
        "",
    ]
    if not findings:
        lines.append("No migration problems found.")
    for file, items in _by_file(findings).items():
        lines.append("### `%s`" % file)
        lines.append("")
        for f in items:
            fix = " Fix: %s" % f.hint if f.hint else ""
            auto = " _(auto-fixable)_" if f.fixable else ""
            doc = " ([docs](%s))" % f.doc if f.doc else ""
            lines.append("- [ ] **%s** `%s` line %d: %s%s%s%s" % (f.severity, f.rule, f.line, f.message, fix, auto, doc))
        lines.append("")
    return "\n".join(lines) + "\n"
