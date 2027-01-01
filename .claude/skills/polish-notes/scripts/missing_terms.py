"""List distinctive terms in the committed version of a notes file that are
missing from the version on disk.

Usage: python3 missing_terms.py <file> [commit]   (run from the repo root)
"""
import re
import subprocess
import sys

# Identifiers with _ . / or (), ALLCAPS words, CamelCase words, numbers, --flags
TERM = re.compile(
    r"--[a-z][\w-]+"
    r"|[A-Za-z_][\w]*(?:[./_][\w]+)+(?:\(\))?"
    r"|[A-Za-z_]\w*\(\)"
    r"|\b[A-Z][A-Z0-9_-]{2,}\b"
    r"|\b[A-Z][a-z]+(?:[A-Z][a-z]+)+\b"
    r"|\b\d[\d.]*\d\b|\b\d\b"
)


def main():
    path = sys.argv[1]
    ref = sys.argv[2] if len(sys.argv) > 2 else "HEAD"
    old = subprocess.run(
        ["git", "show", f"{ref}:{path}"], capture_output=True, text=True, check=True
    ).stdout
    new = open(path, encoding="utf-8").read().lower()
    old = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "", old)  # entry dates are dropped on purpose

    shown = set()
    for number, line in enumerate(old.splitlines(), 1):
        missing = []
        for term in TERM.findall(line):
            key = term.lower().removesuffix("()")
            if key not in new and key not in shown:
                shown.add(key)
                missing.append(term)
        if missing:
            print(f"{number}: {', '.join(missing)}")
    print(f"{len(shown)} terms to look at")


if __name__ == "__main__":
    main()
