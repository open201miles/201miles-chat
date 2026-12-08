"""Check committed whitespace for an explicit GitHub event range, never the index."""
import json
import os
from pathlib import Path
import re
import subprocess


def git(*args, **kwargs):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True, **kwargs).stdout.strip()


def commit(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("explicit commit SHA required")
    git("cat-file", "-e", value + "^{commit}")
    return value


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    name = os.environ["GITHUB_EVENT_NAME"]
    head = commit(os.environ["GITHUB_SHA"] if name != "pull_request" else event["pull_request"]["head"]["sha"])
    if git("rev-parse", "HEAD") != head:
        raise ValueError("checkout does not match event head")
    if name == "pull_request":
        base = commit(event["pull_request"]["base"]["sha"])
        base = git("merge-base", base, head)
    elif name == "push":
        before = event["before"]
        base = git("hash-object", "-t", "tree", "--stdin", input="") if before == "0" * 40 else commit(before)
    elif name == "workflow_dispatch":
        parents = git("rev-list", "--parents", "-n", "1", head).split()
        base = parents[1] if len(parents) > 1 else git("hash-object", "-t", "tree", "--stdin", input="")
    else:
        raise ValueError("unsupported event")
    return subprocess.run(["git", "diff", "--check", base, head, "--"]).returncode


if __name__ == "__main__":
    raise SystemExit(main())
