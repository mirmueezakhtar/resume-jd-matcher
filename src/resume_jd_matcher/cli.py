"""Command line interface."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .extract import ExtractError, extract, find_resumes
from .ranker import Weights, rank
from .report import render_csv, render_html, render_json, render_text
from .skills import Taxonomy


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="resume-jd-matcher",
        description="Rank a folder of resumes (PDF, DOCX, TXT) against one job description.",
        epilog="examples:\n"
               "  resume-jd-matcher jd.txt resumes/\n"
               "  resume-jd-matcher jd.txt resumes/ --csv ranking.csv --html ranking.html\n"
               "  resume-jd-matcher --skills-in jd.txt",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("jd", nargs="?", help="job description file (.txt, .md, .docx or .pdf)")
    p.add_argument("resumes", nargs="?", help="folder of resumes, or one resume file")
    p.add_argument("-n", "--top", type=int, help="only show the top N")
    p.add_argument("--details", type=int, default=3, help="show matched/missing skills for the top N (default 3)")
    p.add_argument("-f", "--format", choices=["text", "json", "csv"], default="text")
    p.add_argument("--csv", metavar="FILE", help="also write a CSV report")
    p.add_argument("--html", metavar="FILE", help="also write an HTML report")
    p.add_argument("--method", choices=["tfidf", "bm25"], default="tfidf", help="text similarity method")
    p.add_argument("--weights", metavar="S,T,E", default="0.6,0.25,0.15",
                   help="weights for skills, text similarity and experience (default 0.6,0.25,0.15)")
    p.add_argument("--skills", metavar="FILE", help="extra skills file in the same format as the bundled one")
    p.add_argument("--only-my-skills", action="store_true", help="use only --skills, not the bundled list")
    p.add_argument("--skills-in", metavar="FILE", help="just list the skills found in one file and exit")
    p.add_argument("--list-skills", action="store_true", help="print the bundled taxonomy size per category")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        tax = Taxonomy.from_file(args.skills, extend=not args.only_my_skills) if args.skills else Taxonomy.default()
    except OSError as exc:
        print(f"error: cannot read skills file: {exc}", file=sys.stderr)
        return 2

    if args.list_skills:
        counts: dict[str, int] = {}
        for s in tax.skills.values():
            counts[s.category] = counts.get(s.category, 0) + 1
        for cat, n in sorted(counts.items(), key=lambda x: -x[1]):
            print(f"{n:>5}  {cat}")
        print(f"{len(tax):>5}  total")
        return 0

    if args.skills_in:
        try:
            found = tax.find(extract(args.skills_in))
        except ExtractError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        for name, n in sorted(found.items(), key=lambda x: (-x[1], x[0].lower())):
            print(f"{n:>3}  {name}  ({tax.category(name)})")
        return 0

    if not args.jd or not args.resumes:
        parser.error("give a job description and a resumes folder")

    try:
        w = [float(x) for x in args.weights.split(",")]
        if len(w) != 3 or any(x < 0 for x in w) or sum(w) == 0:
            raise ValueError
    except ValueError:
        print("error: --weights needs three non-negative numbers like 0.6,0.25,0.15", file=sys.stderr)
        return 2

    try:
        jd_text = extract(args.jd)
        files = find_resumes(args.resumes)
    except ExtractError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not files:
        print(f"error: no .pdf, .docx or .txt resumes in {args.resumes}", file=sys.stderr)
        return 2

    jd, results = rank(jd_text, files, tax, Weights(*w), method=args.method)
    if not jd.requirements:
        print("warning: no known skills found in the job description, ranking uses text similarity only",
              file=sys.stderr)

    if args.format == "json":
        print(render_json(jd, results))
    elif args.format == "csv":
        print(render_csv(results), end="")
    else:
        print(render_text(jd, results, args.top, args.details))

    if args.csv:
        with open(args.csv, "w", encoding="utf-8", newline="") as fh:
            fh.write(render_csv(results))
        print(f"wrote {args.csv}", file=sys.stderr)
    if args.html:
        with open(args.html, "w", encoding="utf-8") as fh:
            fh.write(render_html(jd, results, title=f"Ranking for {os.path.basename(args.jd)}"))
        print(f"wrote {args.html}", file=sys.stderr)
    return 0


def run() -> int:
    try:
        return main()
    except BrokenPipeError:
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    sys.exit(run())
