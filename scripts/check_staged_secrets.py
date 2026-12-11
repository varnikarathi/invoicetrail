"""Pre-commit style check: fail if secrets, tokens, DBs, or build dirs are staged."""

from __future__ import annotations

import re
import subprocess
import sys

FORBIDDEN_PATTERNS = [
    re.compile(r"(^|/)\.env$"),
    re.compile(r"(^|/)credentials.*\.json$", re.I),
    re.compile(r"(^|/)token.*\.json$", re.I),
    re.compile(r"gmail_token", re.I),
    re.compile(r"\.(db|sqlite|sqlite3)$", re.I),
    re.compile(r"(^|/)\.venv/"),
    re.compile(r"(^|/)node_modules/"),
    re.compile(r"(^|/)\.next/"),
    re.compile(r"(^|/)data/private/"),
]


def main() -> int:
    out = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only"],
        text=True,
    )
    staged = [line.strip() for line in out.splitlines() if line.strip()]
    violations = [
        path for path in staged if any(pat.search(path) for pat in FORBIDDEN_PATTERNS)
    ]
    if violations:
        print("ERROR: Forbidden files staged for commit:")
        for v in violations:
            print(f"  - {v}")
        return 1
    print(f"Staged-file safety check passed ({len(staged)} staged files).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
