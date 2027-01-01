#!/usr/bin/env python3
"""Block credentials from being committed. Prints locations only, never the matched value.

Usage: check_secrets.py            scan staged content (pre-commit hook)
       check_secrets.py --all      scan every tracked file (CI)
       check_secrets.py --history  scan every line ever added on any branch
"""

import re
import subprocess
import sys

PATTERNS = {
    "Google API key": r"AIza[0-9A-Za-z_\-]{35}",
    "Google auth key": r"\bAQ\.[0-9A-Za-z_\-]{30,}",
    "OpenAI-style key": r"\bsk-[A-Za-z0-9_\-]{20,}",
    "GitHub token": r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{40,})",
    "Hugging Face token": r"\bhf_[A-Za-z0-9]{30,}",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "Private key": r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    "Bearer token": r"(?i)authorization['\"]?\s*[:=]\s*['\"]?bearer\s+[A-Za-z0-9._\-]{20,}",
    "Assigned secret": r"(?i)\b\w*(?:api_?key|secret|token|passwd)\w*['\"]?\s*[:=]\s*['\"][A-Za-z0-9_\-.]{24,}['\"]",
}
COMPILED = {name: re.compile(p) for name, p in PATTERNS.items()}
ENV_VALUE = re.compile(r"^[ \t]*\w*(?:KEY|SECRET|TOKEN)\w*[ \t]*=[ \t]*\S+", re.M)


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def find(text: str) -> list[tuple[int, str]]:
    return [
        (text.count("\n", 0, m.start()) + 1, name)
        for name, rx in COMPILED.items()
        for m in rx.finditer(text)
    ]


def check_file(path: str, text: str) -> list[str]:
    name = path.rsplit("/", 1)[-1]
    problems = [f"{path}:{line}: {kind}" for line, kind in find(text)]
    if name.startswith(".env") and name != ".env.example":
        problems.append(f"{path}: environment files must not be committed")
    if name == ".env.example" and ENV_VALUE.search(text):
        problems.append(f"{path}: secret placeholders must be empty")
    return problems


def main() -> int:
    if "--history" in sys.argv:
        text = git("log", "--all", "-p", "--no-color", "--unified=0").decode(errors="ignore")
        problems = [f"history line {line}: {kind}" for line, kind in find(text)]
    else:
        listing = ["ls-files", "-z"] if "--all" in sys.argv else [
            "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z",
        ]
        problems = []
        for path in git(*listing).decode().split("\0"):
            if path:
                problems += check_file(path, git("show", f":{path}").decode(errors="ignore"))
    if problems:
        print("Possible credentials found (values hidden):", *problems, sep="\n  ")
        return 1
    print("No credentials found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
