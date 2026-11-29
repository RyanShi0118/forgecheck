"""Command-line interface."""

import argparse
import os
import sys
from dataclasses import dataclass
from typing import List, Optional, Tuple

from . import __version__
from . import fixer, report
from .rules import SEVERITY_ORDER, TARGETS, Finding, check_workflow
from . import yamlmap as Y
from .yamlmap import WorkflowParseError

EXIT_OK, EXIT_FINDINGS, EXIT_USAGE = 0, 1, 2
WORKFLOW_EXT = (".yml", ".yaml")


@dataclass
class Source:
    path: str
    root: Optional[str]  # repo root when discovered from <root>/.github/workflows
    origin: str  # "github" | "forgejo" | "file"


class UsageError(Exception):
    pass


def _yaml_files(directory: str) -> List[str]:
    return sorted(
        os.path.join(directory, n)
        for n in os.listdir(directory)
        if n.endswith(WORKFLOW_EXT) and os.path.isfile(os.path.join(directory, n))
    )


def _only_forgecheck_output(directory: str) -> bool:
    files = _yaml_files(directory)
    return bool(files) and all(fixer.generated_state(f) is not None for f in files)


def discover(paths: List[str], fix: bool = False) -> Tuple[List[Source], List[str]]:
    """Find workflows with Forgejo's precedence: .forgejo/workflows if present, else .github/workflows.

    With --fix, a .forgejo/workflows that holds only forgecheck output is regenerated from
    .github/workflows, so re-running --fix is idempotent."""
    sources, notes = [], []
    for p in paths:
        if os.path.isfile(p):
            sources.append(Source(p, None, "file"))
            continue
        if not os.path.isdir(p):
            raise UsageError("path not found: %s" % p)
        fj = os.path.join(p, ".forgejo", "workflows")
        gh = os.path.join(p, ".github", "workflows")
        if fix and os.path.isdir(fj) and os.path.isdir(gh) and _only_forgecheck_output(fj):
            sources.extend(Source(f, p, "github") for f in _yaml_files(gh))
        elif os.path.isdir(fj):
            if os.path.isdir(gh):
                notes.append(
                    "%s exists, so Forgejo ignores %s; checking %s only." % (_rel(fj), _rel(gh), _rel(fj))
                )
            sources.extend(Source(f, p, "forgejo") for f in _yaml_files(fj))
        elif os.path.isdir(gh):
            sources.extend(Source(f, p, "github") for f in _yaml_files(gh))
        else:
            files = _yaml_files(p)
            if not files:
                raise UsageError("no workflows found in %s (looked for .forgejo/workflows, .github/workflows, *.yml)" % p)
            sources.extend(Source(f, None, "file") for f in files)
    return sources, notes


def _rel(path: str) -> str:
    try:
        rel = os.path.relpath(path)
    except ValueError:
        return path
    return path if rel.startswith(".." + os.sep + "..") else rel


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="forgecheck",
        description="Check GitHub Actions workflows for problems on Forgejo / Codeberg, and fix the mechanical ones.",
    )
    p.add_argument("paths", nargs="*", default=["."], help="repo roots, workflow directories or files (default: .)")
    p.add_argument("--target", choices=TARGETS, default="forgejo", help="where the workflows will run (default: forgejo)")
    p.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="output format")
    p.add_argument("--fix", action="store_true", help="write converted copies to .forgejo/workflows (originals untouched)")
    p.add_argument("--out-dir", help="directory for --fix output (default: <repo>/.forgejo/workflows)")
    p.add_argument("--runs-on", metavar="LABEL", help="runner label to substitute for ubuntu-* labels when fixing")
    p.add_argument("--min-severity", choices=("info", "warning", "error"), default="info", help="hide findings below this level")
    p.add_argument("--no-color", action="store_true", help="disable colored output")
    p.add_argument("--version", action="version", version="forgecheck " + __version__)
    return p


def is_workflow(text: str) -> bool:
    root = Y.compose(text)
    return Y.is_map(root) and Y.is_map(Y.get(root, "jobs"))


def scan(sources, target, runs_on):
    findings, texts, errors, skipped = [], {}, [], []
    for src in sources:
        label = _rel(src.path)
        try:
            with open(src.path, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            errors.append("%s: cannot read file: %s" % (label, exc))
            continue
        try:
            if not is_workflow(text):
                skipped.append(label)
                continue
            file_findings = check_workflow(label, text, target=target, runs_on=runs_on)
        except WorkflowParseError as exc:
            errors.append("%s: %s" % (label, exc))
            continue
        texts[src.path] = (label, text, file_findings)
        findings.extend(file_findings)
    return findings, texts, errors, skipped


def plan_fix(sources, texts, out_dir) -> dict:
    outputs = {}
    for src in sources:
        if src.path not in texts:
            continue
        if out_dir:
            dest_dir = out_dir
        elif src.origin == "github" and src.root is not None:
            dest_dir = os.path.join(src.root, ".forgejo", "workflows")
        elif src.origin == "forgejo":
            raise UsageError(
                "%s already contains workflows not generated by forgecheck, and Forgejo uses them instead of "
                ".github/workflows; refusing to overwrite. Pass --out-dir to write converted copies elsewhere."
                % _rel(os.path.dirname(src.path))
            )
        else:
            raise UsageError("--fix on individual files needs --out-dir")
        label, text, file_findings = texts[src.path]
        dest = os.path.join(dest_dir, os.path.basename(src.path))
        if os.path.abspath(dest) == os.path.abspath(src.path):
            raise UsageError("--out-dir must differ from the source directory (%s)" % _rel(dest_dir))
        source_label = (
            os.path.relpath(src.path, src.root).replace(os.sep, "/") if src.root else os.path.basename(src.path)
        )
        outputs[dest] = fixer.render_output(source_label, text, file_findings)
    return outputs


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    out = sys.stdout
    try:
        sources, notes = discover(args.paths, fix=args.fix)
        findings, texts, errors, skipped = scan(sources, args.target, args.runs_on)
        for e in errors:
            print("error: " + e, file=sys.stderr)
        notes.extend("skipped %s: not a workflow (no `jobs:` mapping)" % s for s in skipped)
        if not texts and not errors:
            raise UsageError("no workflows found in %s" % ", ".join(args.paths))

        written = []
        if args.fix:
            outputs = plan_fix(sources, texts, args.out_dir)
            written = fixer.write_outputs(outputs)
    except (UsageError, fixer.FixError) as exc:
        print("forgecheck: error: %s" % exc, file=sys.stderr)
        return EXIT_USAGE

    threshold = SEVERITY_ORDER[args.min_severity]
    shown = [f for f in findings if SEVERITY_ORDER[f.severity] >= threshold]
    files_scanned = len(texts)

    if errors and not texts:
        return EXIT_USAGE  # nothing could be analysed; the errors above say why

    if args.format == "json":
        out.write(report.render_json(shown, files_scanned, args.target))
    elif args.format == "markdown":
        out.write(report.render_markdown(shown, files_scanned, args.target))
    else:
        color = not args.no_color and out.isatty() and "NO_COLOR" not in os.environ
        out.write(report.render_text(shown, files_scanned, color=color, notes=notes))

    if errors:
        return EXIT_USAGE

    if args.fix:
        # Re-check what we wrote (it must still parse, and fixes must have landed). What is left
        # to do by hand is every original finding without an auto-fix: a rewritten runs-on label,
        # for example, does not change what the job's script assumes.
        rescan, _, rerr, _ = scan([Source(p, None, "file") for p in written], args.target, args.runs_on)
        if rerr:  # should never happen: edits are scalar swaps and line inserts
            for e in rerr:
                print("error: " + e, file=sys.stderr)
            return EXIT_USAGE
        leftover = [f for f in findings if not f.fixable]
        unfixed = [f for f in rescan if f.fixable]
        s = report.summarize(leftover + unfixed)
        msg = "\nWrote %d file(s) to %s. Still to do by hand: %d errors, %d warnings (listed above and in each file's header).\n" % (
            len(written),
            ", ".join(sorted({_rel(os.path.dirname(p)) for p in written})) or "-",
            s["error"],
            s["warning"],
        )
        (sys.stderr if args.format != "text" else out).write(msg)
        return EXIT_FINDINGS if s["error"] else EXIT_OK

    return EXIT_FINDINGS if any(f.severity == "error" for f in findings) else EXIT_OK
