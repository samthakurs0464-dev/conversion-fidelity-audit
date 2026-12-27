"""Terminal entry point. Use the JSON format for machine processing."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

from . import __version__, AuditError, audit


def _percent(value):
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a percentage") from None
    if not math.isfinite(number) or not 0 <= number <= 100:
        raise argparse.ArgumentTypeError("expected a number from 0 through 100")
    return number


def _paths(args):
    if args.batch:
        if args.source or args.output:
            raise AuditError("Use either two document paths or --batch.")
        manifest = Path(args.batch)
        if not manifest.is_file() or manifest.stat().st_size > 1024 * 1024:
            raise AuditError("Expected a local JSON manifest of at most 1 MiB.")
        try:
            pairs = json.loads(manifest.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, RecursionError):
            raise AuditError("Could not read JSON manifest.") from None
        if not isinstance(pairs, list) or not 1 <= len(pairs) <= 500:
            raise AuditError("Expected a list of 1–500 file pairs.")
        paths = []
        for pair in pairs:
            if not isinstance(pair, list) or len(pair) != 2 or not all(
                    isinstance(p, str) and p and "\0" not in p for p in pair):
                raise AuditError('Each pair must be ["source path", "output path"].')
            paths.append(tuple(manifest.parent / p for p in pair))
        return paths
    if not args.source or not args.output:
        raise AuditError("Supply a source and an output path, or --batch pairs.json.")
    return [(args.source, args.output)]


def _summary(report, show_text):
    if "error" in report:
        return ["Could not compare. " + report["error"]]
    lines = [
        "REVIEW NEEDED" if report["review_needed"] else "NO DIFFERENCES IN SUPPORTED CHECKS",
        f"Retention {report['source_token_retention_percent']:.4f}%  |  "
        f"{report['missing_token_occurrences']} missing  |  "
        f"{report['added_token_occurrences']} extra token occurrences",
        f"Text changes {report['text_change_count']}",
    ]
    for change in report["changes"][:12]:
        label = " (broad region)" if change["coarse"] else ""
        lines.append(f"  {change['kind']}{label}")
        for side in ["source", "output"]:
            span = change[side]
            if span["start"] == span["end"]:
                continue
            where = span["first"]
            if span["first"] != span["last"]:
                where += " through " + span["last"]
            lines.append(f"    {side} {where} [{span['start']},{span['end']})")
            if show_text:
                lines.append("      " + json.dumps(" ".join(span["excerpt"]), ensure_ascii=True))
    if report["text_change_count"] > 12:
        lines.append("  Showing 12 changes. Use --json for up to 200.")
    for change in report["structural_count_differences"]:
        lines.append(f"  {change['feature']} count {change['source']} -> {change['output']}")
    for change in report["inventory_differences"]:
        lines.append(f"  {change['feature']} first differs at item {change['first_different_item']}")
        if show_text:
            lines.append("    " + json.dumps([change["source"], change["output"]], ensure_ascii=True))
    lines.extend("  Note: " + note for note in report["limitations"])
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Check document exports locally. Exit 0 passes, 1 needs review, 2 could not compare.")
    parser.add_argument("source", nargs="?")
    parser.add_argument("output", nargs="?")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--json", action="store_true", help="Print a JSON report")
    parser.add_argument("--show-text", action="store_true", help="Include potentially private excerpts and URLs")
    parser.add_argument("--ignore-case", action="store_true")
    parser.add_argument("--ignore-punctuation", action="store_true")
    parser.add_argument("--ignore-title-page", action="store_true", help="Skip marked EPUB title pages")
    parser.add_argument("--batch", metavar="PAIRS.json", help="Trusted list of [source, output] pairs")
    parser.add_argument("--min-retention", type=_percent, metavar="PERCENT",
                        help="Gate text on retention alone. Structural changes still fail the gate.")
    args = parser.parse_args(argv)
    try:
        pairs = _paths(args)
    except (AuditError, OSError) as exc:
        print(f"Cannot start audit: {exc}", file=sys.stderr)
        return 2
    status = 0
    if args.json and args.batch:
        print("[")
    for i, (source, output) in enumerate(pairs):
        try:
            report = audit(source, output, show_text=args.show_text,
                           ignore_case=args.ignore_case, ignore_punctuation=args.ignore_punctuation,
                           ignore_title_page=args.ignore_title_page)
            failed = report["review_needed"]
            if args.min_retention is not None:
                retained = report["source_tokens"] - report["missing_token_occurrences"]
                failed = bool(100 * retained < args.min_retention * report["source_tokens"]
                              or report["structural_count_differences"] or report["inventory_differences"])
                report["min_retention"] = args.min_retention
                report["gate_failed"] = failed
            status = max(status, int(failed))
        except AuditError as exc:
            report = {"error": str(exc)}
            status = 2
        if args.batch:
            report["pair"] = i + 1
        if args.json:
            if i:
                print(",")
            print(json.dumps(report, indent=2))
        else:
            stream = sys.stderr if "error" in report else sys.stdout
            if args.batch:
                print(f"Pair {i + 1}", file=stream)
            print("\n".join(_summary(report, args.show_text)), file=stream)
            if "gate_failed" in report:
                print("Gate failed" if report["gate_failed"] else "Gate passed")
    if args.json and args.batch:
        print("]")
    return status
