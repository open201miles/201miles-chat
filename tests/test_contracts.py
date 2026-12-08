"""Contract, governance, and CI matrix integrity tests for 201miles-chat.

Validates repository root documents, CI/CD workflow hardening, Dependabot security
configurations, canonical lock shielding, PEP 639 licensing compliance, and
zero-egress runtime invariants.
"""

from __future__ import annotations

import re
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parent.parent


def test_root_canonical_documents_exist() -> None:
    """Ensure all canonical repository root documents and configuration files exist."""
    required_files = [
        "README.md",
        "README_de.md",
        "LICENSE",
        "SECURITY.md",
        "CHANGELOG.md",
        "NOTICE",
        "THIRD_PARTY_LICENSES.md",
        "THIRD_PARTY_LICENSES.txt",
        "llms.txt",
        "pyproject.toml",
        ".gitignore",
        ".github/workflows/ci.yml",
        ".github/workflows/auto-assign.yml",
        ".github/workflows/label-sync.yml",
        ".github/workflows/stale.yml",
        ".github/workflows/welcome.yml",
        ".github/dependabot.yml",
    ]
    for rel_path in required_files:
        target = ROOT / rel_path
        assert target.is_file(), f"Missing required canonical file: {rel_path}"


def test_ci_workflow_hardening_contract() -> None:
    """Validate CI workflow multi-OS matrix, timeouts, permissions, and gates."""
    ci_path = ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_path.is_file(), "ci.yml must exist"
    text = ci_path.read_text(encoding="utf-8")

    assert "workflow_dispatch:" in text, "ci.yml must support manual workflow_dispatch"
    assert "timeout-minutes: 15" in text, "ci.yml must enforce a 15-minute timeout"
    assert "cancel-in-progress: true" in text, "ci.yml must cancel redundant runs"
    assert "permissions:\n  contents: read" in text, "ci.yml must restrict permissions to contents: read"

    for os_target in ["ubuntu-latest", "windows-latest", "macos-latest"]:
        assert os_target in text, f"Missing OS target '{os_target}' in ci.yml"

    for py_ver in ["3.11", "3.12", "3.13"]:
        assert py_ver in text, f"Missing Python version '{py_ver}' in ci.yml"

    assert "Deterministic Whitespace Gate" in text, "ci.yml must include deterministic whitespace gate"
    assert "python scripts/check_committed_whitespace.py" in text
    assert "fetch-depth: 0" in text
    assert "github.event.pull_request.head.sha || github.sha" in text
    assert "python -m compileall" in text, "ci.yml must check bytecode compilation"
    assert "ruff check ." in text, "ci.yml must run ruff linter"
    assert "pytest -ra -v" in text, "ci.yml must run pytest"


def test_dependabot_configuration_contract() -> None:
    """Validate .github/dependabot.yml configuration for github-actions and pip."""
    dep_path = ROOT / ".github" / "dependabot.yml"
    assert dep_path.is_file(), "dependabot.yml must exist"
    text = dep_path.read_text(encoding="utf-8")

    assert "version: 2" in text, "dependabot.yml must specify version 2"
    assert 'package-ecosystem: "github-actions"' in text, "Missing github-actions ecosystem"
    assert 'package-ecosystem: "pip"' in text, "Missing pip ecosystem"
    assert 'interval: "weekly"' in text, "Dependabot schedule must be weekly"
    blocks = re.split(r"(?m)^  - package-ecosystem:", text)[1:]
    pip = next(block for block in blocks if block.lstrip().startswith('"pip"'))
    actions = next(block for block in blocks if block.lstrip().startswith('"github-actions"'))
    assert "open-pull-requests-limit: 0" in pip
    assert "open-pull-requests-limit: 0" not in actions


def test_lock_defense_invariants() -> None:
    """Validate that repository .gitignore thoroughly guards against all canonical lock variants."""
    gitignore = ROOT / ".gitignore"
    assert gitignore.is_file(), ".gitignore must exist"
    text = gitignore.read_text(encoding="utf-8")

    required_patterns = [
        "LOCK",
        "LOCK*",
        "LOCK.*",
        "LOCK.user.*",
        "LOCK.until.*",
        "LOCK.condition.*",
        "LOCK.dev.*",
        "LOCK.team.*",
        "LOCK.community.*",
        "LOCK.task.*",
        "LOCK-CACHE*",
        ".gemini/",
        ".antigravity/",
        ".cursor/",
    ]
    for pattern in required_patterns:
        assert pattern in text, f"Missing lock defense pattern '{pattern}' in .gitignore"


def test_pep639_license_and_pep621_metadata() -> None:
    """Validate PEP 639 SPDX license string and PEP 621 packaging metadata in pyproject.toml."""
    pyproject_file = ROOT / "pyproject.toml"
    assert pyproject_file.is_file(), "pyproject.toml must exist"
    data = tomllib.loads(pyproject_file.read_text(encoding="utf-8"))

    project = data.get("project", {})
    assert project.get("name") == "201miles-chat"
    assert project.get("version") == "0.3.3"
    assert project.get("license") == "MIT", "license must be canonical SPDX string 'MIT' per PEP 639"

    # PEP 639 classifier conflict avoidance
    classifiers = project.get("classifiers", [])
    for c in classifiers:
        assert not c.startswith("License :: OSI Approved"), (
            f"Classifier '{c}' violates PEP 639 when license SPDX-string is set"
        )

    license_files = project.get("license-files", [])
    for expected_file in ["LICENSE", "NOTICE", "THIRD_PARTY_LICENSES.md", "THIRD_PARTY_LICENSES.txt"]:
        assert expected_file in license_files, f"Missing '{expected_file}' in project.license-files"

    keywords = project.get("keywords", [])
    assert len(keywords) == 20, f"Expected 20 keywords, found {len(keywords)}"


def test_zero_copyleft_and_notice_contract() -> None:
    """Validate zero-copyleft MIT license and NOTICE attribution transparency."""
    license_file = ROOT / "LICENSE"
    assert license_file.is_file()
    assert "MIT License" in license_file.read_text(encoding="utf-8")

    notice_file = ROOT / "NOTICE"
    assert notice_file.is_file()
    notice_text = notice_file.read_text(encoding="utf-8")
    assert "201miles-chat" in notice_text
    assert "Copyright (c) 2026 Lukas Geiger" in notice_text
    assert "open201miles" in notice_text
    assert "THIRD_PARTY_LICENSES.md" in notice_text


def test_invariants_and_sla_guarantees() -> None:
    """Validate 10 governance invariants and statutory SLA disclaimers."""
    lic_md = (ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    lic_txt = (ROOT / "THIRD_PARTY_LICENSES.txt").read_text(encoding="utf-8")
    readme_en = (ROOT / "README.md").read_text(encoding="utf-8")

    for i in range(1, 11):
        assert f"{i:02d}" in lic_md, f"Invariant index {i:02d} missing in THIRD_PARTY_LICENSES.md"

    assert "RunAsInvoker" in lic_txt, "THIRD_PARTY_LICENSES.txt must specify unprivileged RunAsInvoker guarantee"
    assert "521 BGB" in lic_txt, "THIRD_PARTY_LICENSES.txt must specify statutory disclaimer under Â§ 521 BGB"
    assert "521 BGB" in readme_en, "README.md must specify statutory disclaimer under Â§ 521 BGB"


def test_version_freeze_discipline() -> None:
    """Ensure version remains strictly 0.3.3 across all manifests."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == "0.3.3"

    init_text = (ROOT / "src" / "miles201_chat" / "__init__.py").read_text(encoding="utf-8")
    assert '__version__ = "0.3.3"' in init_text

    llms_text = (ROOT / "llms.txt").read_text(encoding="utf-8")
    assert "- Version: 0.3.3" in llms_text
