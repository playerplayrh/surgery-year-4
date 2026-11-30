#!/usr/bin/env python3
"""Put every exam set into one of four folders and drop the old "bank-" prefix.

    exams/gen-mcq/<set>/exam.md      General Sx MCQ
    exams/subspe-mcq/<set>/exam.md   subspecialty MCQ
    exams/meq/<set>/exam.md          MEQ
    exams/osce/<set>/exam.md         OSCE

Safe to run again: a set already in the right place is left alone. Run it on any branch that
still adds sets in the old layout (exams/<set>/exam.md) before it is merged:

    python3 scripts/reorganize_exams.py            # do it
    python3 scripts/reorganize_exams.py --dry-run  # only list what would move

Moves use `git mv` so history is kept. Inside each moved exam.md the id, exam_set, the image
file names and the words "(bank copy)" are updated. Job files and docs that point at
exams/<set>/ are updated too. Standard library only.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mdutil import EXAM_KINDS, exam_kind  # noqa: E402


def new_code(name):
    return name[len("bank-"):] if name.startswith("bank-") else name


def git(root, *args):
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


def fix_exam_text(text, old, new):
    text = text.replace(f"exam-{old}", f"exam-{new}").replace(old, new)
    text = re.sub(r" \(bank copy\)", "", text)
    text = re.sub(r"\(bank copy; ", "(", text)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    exams = root / "exams"

    plan = []  # (old_name, new_name, kind)
    for d in sorted(exams.iterdir()):
        if not d.is_dir() or d.name in EXAM_KINDS or not (d / "exam.md").is_file():
            continue
        kind = exam_kind(d.name)
        if not kind:
            print(f"skip (cannot tell the type from the name): exams/{d.name}")
            continue
        plan.append((d.name, new_code(d.name), kind))

    for old, new, kind in plan:
        print(f"exams/{old}  ->  exams/{kind}/{new}")
    if args.dry_run or not plan:
        print(f"{len(plan)} set(s) to move")
        return 0

    for kind in EXAM_KINDS:
        (exams / kind).mkdir(exist_ok=True)
    rename = {}
    for old, new, kind in plan:
        src, dst = exams / old, exams / kind / new
        if dst.exists():
            sys.exit(f"exams/{kind}/{new} already exists; resolve by hand")
        git(root, "mv", str(src.relative_to(root)), str(dst.relative_to(root)))
        if old != new:
            for img in sorted((dst / "images").glob(f"{old}-*")) if (dst / "images").is_dir() else []:
                git(root, "mv", str(img.relative_to(root)),
                    str((img.parent / (new + img.name[len(old):])).relative_to(root)))
        f = dst / "exam.md"
        text = f.read_text(encoding="utf-8")
        f.write_text(fix_exam_text(text, old, new) if old != new else text, encoding="utf-8")
        rename[old] = (kind, new)

    # job files and docs that point at exams/<set>/...
    pat = re.compile(r"exams/(" + "|".join(re.escape(o) for o in sorted(rename, key=len, reverse=True)) + r")(?=/|\b)")
    for sub in ("jobs", "docs", "templates", ".claude/commands"):
        for f in (root / sub).rglob("*"):
            if not f.is_file() or f.suffix not in (".md", ".txt"):
                continue
            t = f.read_text(encoding="utf-8")
            t2 = pat.sub(lambda m: f"exams/{rename[m.group(1)][0]}/{rename[m.group(1)][1]}", t)
            if t2 != t:
                f.write_text(t2, encoding="utf-8")
    print(f"moved {len(plan)} set(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
