"""Exercise the actual workflow gate against real committed Git fixtures."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_committed_whitespace.py"


@pytest.mark.parametrize("event_name", ["pull_request", "push", "workflow_dispatch"])
def test_committed_whitespace_is_rejected_even_when_checkout_is_clean(tmp_path, event_name):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()

    git("init", "-q")
    git("config", "user.name", "Synthetic test")
    git("config", "user.email", "fixture@example.invalid")
    source = tmp_path / "fixture.txt"
    source.write_text("clean\n")
    git("add", ".")
    git("commit", "-qm", "base")
    base = git("rev-parse", "HEAD")

    def run(head):
        event = {"before": base, "pull_request": {"base": {"sha": base}, "head": {"sha": head}}}
        event_path = tmp_path.parent / (tmp_path.name + "-event.json")
        event_path.write_text(json.dumps(event))
        env = {**os.environ, "GITHUB_EVENT_PATH": str(event_path),
               "GITHUB_EVENT_NAME": event_name, "GITHUB_SHA": head}
        return subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp_path, env=env,
                              capture_output=True, text=True)

    source.write_text("bad trailing space \n")
    git("add", ".")
    git("commit", "-qm", "bad")
    bad = git("rev-parse", "HEAD")
    assert git("status", "--porcelain") == ""
    assert subprocess.run(["git", "diff", "--check"], cwd=tmp_path).returncode == 0
    result = run(bad)
    assert result.returncode != 0
    assert "trailing whitespace" in result.stdout
    source.write_text("clean fixed\n")
    git("add", ".")
    git("commit", "-qm", "fixed")
    assert run(git("rev-parse", "HEAD")).returncode == 0


def test_workflow_wires_complete_history_and_explicit_event_head():
    text = (SCRIPT.parents[1] / ".github/workflows/ci.yml").read_text()
    assert "fetch-depth: 0" in text
    assert "ref: ${{ github.event.pull_request.head.sha || github.sha }}" in text
    assert "persist-credentials: false" in text
    assert "python scripts/check_committed_whitespace.py" in text
