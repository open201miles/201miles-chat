"""Automated metadata, discoverability, documentation, and parity contract tests for 201miles-chat."""

from pathlib import Path
import json
import re
import tomllib

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


_QUOTED_DOUBLE_USES_RE = re.compile(r'^"([^"\\]+)"(?:\s+#.*)?$')
_QUOTED_SINGLE_USES_RE = re.compile(r"^'([^']+)'(?:\s+#.*)?$")
_UNQUOTED_USES_COMMENT_RE = re.compile(r"\s+#.*$")
_ACTION_VERSION_TAG_RE = re.compile(r"v(0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){0,2}")


def _assert_action_min_major(workflow_text: str, action: str, min_major: int) -> None:
    refs: list[str] = []
    for raw_line in workflow_text.splitlines():
        stripped = raw_line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        key_match = re.match(r"^(?:-\s+)?uses:\s*(.*)$", stripped)
        if key_match is None:
            continue
        raw_val = key_match.group(1).strip()
        assert raw_val and not raw_val.startswith("#"), (
            f"Empty uses target in workflow line: {raw_line!r}"
        )
        if raw_val[0] == '"':
            q_match = _QUOTED_DOUBLE_USES_RE.fullmatch(raw_val)
            assert q_match is not None, f"Malformed double-quoted uses target: {raw_val!r}"
            scalar = q_match.group(1)
        elif raw_val[0] == "'":
            q_match = _QUOTED_SINGLE_USES_RE.fullmatch(raw_val)
            assert q_match is not None, f"Malformed single-quoted uses target: {raw_val!r}"
            scalar = q_match.group(1)
        else:
            scalar = _UNQUOTED_USES_COMMENT_RE.sub("", raw_val).strip()

        assert scalar and not any(ch.isspace() for ch in scalar), (
            f"Invalid whitespace or empty uses target: {raw_val!r}"
        )
        target_action, sep, ref = scalar.partition("@")
        if target_action == action or target_action.startswith(f"{action}/"):
            assert sep == "@" and ref, (
                f"Expected {action}@v>={min_major}, found unpinned uses target {scalar!r}"
            )
            refs.append(ref)

    assert refs, f"Expected {action}@v>={min_major} in workflow, found no active uses entry"
    for ref in refs:
        ver_match = _ACTION_VERSION_TAG_RE.fullmatch(ref)
        assert ver_match is not None and int(ver_match.group(1)) >= min_major, (
            f"Expected {action}@v>={min_major}, found {action}@{ref}"
        )


def test_module_manifest_matches_public_library():
    from miles201_chat import ChatRuntime, ModelBackend, ToolRegistry, select_next_ticket

    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    manifest = json.loads((REPO_ROOT / "ellmos-module.v2.json").read_text(encoding="utf-8"))

    assert manifest["schema"] == "ellmos.module.v2"
    assert manifest["id"] == project["name"]
    assert manifest["visibility"] == "public-candidate"
    assert manifest["status"] == "staging"
    assert (manifest["package"], manifest["version"]) == (project["name"], project["version"])
    assert manifest["source_of_truth"] == {
        "type": "git-repository",
        "path": ".",
        "repository": project["urls"]["Repository"].removesuffix(".git"),
    }
    assert manifest["kind"] == "library"
    assert manifest["surfaces"] == ["library"]
    assert manifest["entrypoints"] == {}
    assert not any(project.get(group) for group in ("scripts", "gui-scripts", "entry-points"))
    capabilities = {
        "chat.runtime": ChatRuntime,
        "runtime.model-backend": ModelBackend,
        "runtime.tool-registry": ToolRegistry,
        "runtime.inference-queue-policy": select_next_ticket,
    }
    assert set(manifest["provides"]) == capabilities.keys()
    assert all(callable(capability) for capability in capabilities.values())


def test_readme_and_readme_de_exist_and_bilingual_parity():
    readme_en = REPO_ROOT / "README.md"
    readme_de = REPO_ROOT / "README_de.md"
    assert readme_en.exists(), "README.md must exist"
    assert readme_de.exists(), "README_de.md must exist"

    text_en = readme_en.read_text(encoding="utf-8")
    text_de = readme_de.read_text(encoding="utf-8")

    assert len(text_en) > 1000, "README.md must be substantial"
    assert len(text_de) > 1000, "README_de.md must be substantial"

    # Verify reciprocal language switchers
    assert "[Deutsch](README_de.md)" in text_en
    assert "[English](README.md)" in text_de


def test_readme_badges_present():
    for filename in ["README.md", "README_de.md"]:
        text = (REPO_ROOT / filename).read_text(encoding="utf-8")
        assert "img.shields.io/badge/version-0.3.3-blue.svg" in text
        assert "img.shields.io/badge/CI-GitHub%20Actions-brightgreen.svg" in text
        assert (
            "img.shields.io/badge/tests-248%20passed%20%7C%20100%25-brightgreen.svg" in text
            or "img.shields.io/badge/tests-198%20passed%20%7C%20100%25-brightgreen.svg" in text
        )
        assert "img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg" in text
        assert "img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey.svg" in text
        assert "img.shields.io/badge/architecture-100%25%20Local--First%20%7C%20Zero--Egress-success.svg" in text
        assert "img.shields.io/badge/security-Dual--Mode%20Policy%20%7C%20Safe%20vs%20Full-informational.svg" in text
        assert "img.shields.io/badge/license-MIT-green.svg" in text
        assert "img.shields.io/badge/attribution-NOTICE-blue.svg" in text
        assert "img.shields.io/badge/ecosystem-open201miles-blueviolet.svg" in text
        assert "img.shields.io/badge/llms.txt-ready-blue.svg" in text
        assert "licenses-third--party%20audited" in text
        assert "Level%201%20SBOM-Text%20Companion-brightgreen.svg" in text
        assert (
            "last%20checked-2026--11--01" in text
            or "last%20checked-2026--10--08" in text
            or "last%20checked-2026--10--01" in text
            or "last%20checked-2026--09--28" in text
        )
        assert ("contributing-welcome" in text or "contributing-willkommen" in text)


def test_quick_navigation_18_points_and_dual_anchors():
    readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_de = (REPO_ROOT / "README_de.md").read_text(encoding="utf-8")

    # Match numbered markdown list items 1. through 18.
    en_nav_items = re.findall(r"^\d+\.\s+\[.+?\]\(#.+?\)", readme_en, flags=re.MULTILINE)
    de_nav_items = re.findall(r"^\d+\.\s+\[.+?\]\(#.+?\)", readme_de, flags=re.MULTILINE)

    assert len(en_nav_items) == 18, f"README.md must have 18 quick nav items, found {len(en_nav_items)}"
    assert len(de_nav_items) == 18, f"README_de.md must have 18 quick nav items, found {len(de_nav_items)}"

    # Check that major target sections and dual anchors exist in both
    for section_num in range(1, 19):
        sec_str = f"{section_num:02d}"
        assert f"## {section_num}. " in readme_en, f"Missing section ## {section_num}. in README.md"
        assert f"## {section_num}. " in readme_de, f"Missing section ## {section_num}. in README_de.md"
        assert f'<a id="sec-{sec_str}">' in readme_en, f'Missing anchor <a id="sec-{sec_str}"> in README.md'
        assert f'<a id="sec-{sec_str}">' in readme_de, f'Missing anchor <a id="sec-{sec_str}"> in README_de.md'


def test_mermaid_diagrams_syntax_and_subgraphs():
    for filename in ["README.md", "README_de.md"]:
        text = (REPO_ROOT / filename).read_text(encoding="utf-8")
        assert "```mermaid\nflowchart TD" in text, f"{filename} must contain a flowchart TD diagram"
        assert "```mermaid\nsequenceDiagram" in text, f"{filename} must contain a sequenceDiagram"

        # Check key flowchart subgraphs
        for subgraph in ["CLIENTS", "RUNTIME", "SECURITY", "BACKENDS", "TOOLS", "STORAGE"]:
            assert f"subgraph {subgraph}" in text, f"{filename} missing flowchart subgraph {subgraph}"

        # Check sequence diagram participants
        for participant in ["Host", "Runtime", "Policy", "Backend", "Registry", "Store"]:
            assert participant in text, f"{filename} missing sequence participant {participant}"


def test_governance_invariants_table_ten_points():
    for filename in ["README.md", "README_de.md"]:
        text = (REPO_ROOT / filename).read_text(encoding="utf-8")
        # Ensure rows 01 through 10 are in the table
        for inv_num in [f"{i:02d}" for i in range(1, 11)]:
            assert f"**{inv_num}**" in text, f"Missing invariant {inv_num} in {filename}"


def test_sibling_ecosystem_matrix_seventeen_repos():
    for filename in ["README.md", "README_de.md"]:
        text = (REPO_ROOT / filename).read_text(encoding="utf-8")
        expected_repos = [
            "system-gap-master",
            "bach",
            "usmc",
            "clutch",
            "connectors",
            "open-compute",
            "convergence-reconciler",
            "file-collect-sort-action",
            "CareCenter-for-Codex",
            "CloudLockFixer",
            "ProSync",
            "clip-storyboard-director",
            "FolderHome",
            "open-ocean",
            "decision-clicker",
            "githubbot",
            ".github",
        ]
        for repo in expected_repos:
            assert repo in text, f"Missing sibling repository {repo} in {filename}"


def test_security_policy_exists_and_bilingual_parity():
    sec_file = REPO_ROOT / "SECURITY.md"
    assert sec_file.exists(), "SECURITY.md must exist"
    text = sec_file.read_text(encoding="utf-8")

    assert "## English" in text
    assert "## Deutsch" in text
    assert "0.3.x" in text
    assert "lukisch@users.noreply.github.com" in text
    assert "48 hours" in text or "48 Stunden" in text
    assert "https://github.com/open201miles/201miles-chat/security/advisories/new" in text


def test_pyproject_pep621_metadata_and_urls():
    pyproject_file = REPO_ROOT / "pyproject.toml"
    assert pyproject_file.exists(), "pyproject.toml must exist"
    data = tomllib.loads(pyproject_file.read_text(encoding="utf-8"))

    project = data.get("project", {})
    assert project.get("name") == "201miles-chat"
    assert project.get("version") == "0.3.3"
    assert project.get("license-files") == [
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY_LICENSES.md",
        "THIRD_PARTY_LICENSES.txt",
    ]
    assert "classifiers" in project
    assert any("Python :: 3.11" in c for c in project["classifiers"])
    assert any("Python :: 3.12" in c for c in project["classifiers"])
    assert any("Python :: 3.13" in c for c in project["classifiers"])

    urls = project.get("urls", {})
    assert "Homepage" in urls
    assert "Documentation" in urls
    assert "Repository" in urls
    assert "Issues" in urls
    assert "Changelog" in urls
    assert "Security" in urls
    assert "Third-Party Licenses" in urls
    assert "Third-Party Licenses (Text)" in urls
    assert "Notice" in urls
    assert "LLM-Ready" in urls
    assert "Organization" in urls
    assert urls["Organization"] == "https://github.com/open201miles"

    assert "tool" in data and "ruff" in data["tool"]
    pytest_addopts = data.get("tool", {}).get("pytest", {}).get("ini_options", {}).get("addopts", "")
    assert "-ra -v" in pytest_addopts
    assert "--basetemp=.pytest_temp" in pytest_addopts


def test_version_parity_across_artifacts():
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = pyproject["project"]["version"]

    # Check init
    init_text = (REPO_ROOT / "src" / "miles201_chat" / "__init__.py").read_text(encoding="utf-8")
    assert f'__version__ = "{version}"' in init_text, "__init__.py version mismatch"

    # Check llms.txt
    llms_text = (REPO_ROOT / "llms.txt").read_text(encoding="utf-8")
    assert f"- Version: {version}" in llms_text, "llms.txt version mismatch"

    # Check CHANGELOG.md
    changelog_text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{version}]" in changelog_text, "CHANGELOG.md version mismatch"

    skill_text = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
    skill_match = re.search(r"^\*\*Version:\*\* (\S+)$", skill_text, re.MULTILINE)
    assert skill_match is not None and skill_match.group(1) == version

    # SECURITY intentionally supports a minor line, rather than one patch release.
    security_text = (REPO_ROOT / "SECURITY.md").read_text(encoding="utf-8")
    supported_line = ".".join(version.split(".")[:2]) + ".x"
    supported_rows = re.findall(r"^\| `([^`]+)` \| :white_check_mark:", security_text, re.MULTILINE)
    assert supported_rows == [supported_line, supported_line], "EN/DE support lines must agree"


def test_llms_txt_structure_and_metrics():
    llms_file = REPO_ROOT / "llms.txt"
    assert llms_file.exists(), "llms.txt must exist"
    text = llms_file.read_text(encoding="utf-8")

    assert "# 201miles-chat" in text
    assert "100% Local-First / Zero-Egress" in text
    assert "Ten Governance & Runtime Invariants" in text
    assert "Verified Tests:" in text


def test_ci_workflow_multi_os_matrix():
    ci_file = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_file.exists(), ".github/workflows/ci.yml must exist"
    text = ci_file.read_text(encoding="utf-8")

    assert "ubuntu-latest" in text
    assert "windows-latest" in text
    assert "macos-latest" in text
    assert "'3.11'" in text or "3.11" in text
    assert "'3.12'" in text or "3.12" in text
    assert "'3.13'" in text or "3.13" in text
    _assert_action_min_major(text, "actions/checkout", 4)
    _assert_action_min_major(text, "actions/setup-python", 5)
    assert "contents: read" in text
    assert "timeout-minutes: 15" in text
    assert "ruff check ." in text
    assert "pytest" in text
    assert "workflow_dispatch:" in text
    assert "Deterministic Whitespace Gate" in text
    assert "python scripts/check_committed_whitespace.py" in text
    assert "python -m compileall" in text


def test_gitignore_hygiene():
    gitignore = REPO_ROOT / ".gitignore"
    assert gitignore.exists(), ".gitignore must exist"
    content = gitignore.read_text(encoding="utf-8")

    # Verify standard hygiene entries
    required_entries = [
        "__pycache__/",
        "*.py[cod]",
        "dist/",
        "build/",
        ".pytest_cache/",
        ".ruff_cache/",
        "LOCK*",
        "*-conflict-*",
        "*.tmp",
        "*.bak",
    ]
    for entry in required_entries:
        assert entry in content, f".gitignore missing entry: {entry}"


def test_gitignore_extended_hygiene():
    gitignore = REPO_ROOT / ".gitignore"
    assert gitignore.exists(), ".gitignore must exist"
    content = gitignore.read_text(encoding="utf-8")
    extended_entries = [
        "*-LAPTOP*",
        "*-Mac Studio*",
        "*-MacBook*",
        "*conflicted copy*",
        "uv.lock",
        "LOCK.permissions.json",
        "LOCK.user.*",
        "LOCK.until.*",
        "LOCK.condition.*",
        "LOCK.dev.*",
        "LOCK.antigravity.*",
        "LOCK.bugsearch.*",
        ".automation-lock",
        "!package-lock.json",
        ".coverage.*",
        "coverage/",
        "Desktop.ini",
        "ehthumbs.db",
        "TASKPLAN_*.md",
        "LOCK.team.*",
        "LOCK.community.*",
        "LOCK.task.*",
        "LOCK-CACHE*",
        ".gemini/",
        ".antigravity/",
        ".cursor/",
    ]
    for entry in extended_entries:
        assert entry in content, f".gitignore missing extended entry: {entry}"


def test_changelog_recent_pfad_a_entry():
    changelog = REPO_ROOT / "CHANGELOG.md"
    assert changelog.exists(), "CHANGELOG.md must exist"
    content = changelog.read_text(encoding="utf-8")
    assert "## [0.3.3] - 2026-09-20" in content
    assert "Technical Hygiene & CI Guardrails (Pfad A)" in content
    assert "## [0.3.1] - 2026-09-11" in content


def test_pytest_configuration_and_flags():
    pyproject_file = REPO_ROOT / "pyproject.toml"
    assert pyproject_file.exists(), "pyproject.toml must exist"
    data = tomllib.loads(pyproject_file.read_text(encoding="utf-8"))
    pytest_cfg = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
    assert pytest_cfg.get("minversion") == "7.0"
    assert "-ra -v" in pytest_cfg.get("addopts", "")
    assert "--basetemp=.pytest_temp" in pytest_cfg.get("addopts", "")
    assert pytest_cfg.get("testpaths") == ["tests"]
    assert pytest_cfg.get("pythonpath") == ["src"]
    assert ".git" in pytest_cfg.get("norecursedirs", [])
    assert ".pytest_temp" in pytest_cfg.get("norecursedirs", [])

    ci_file = REPO_ROOT / ".github" / "workflows" / "ci.yml"
    assert ci_file.exists(), ".github/workflows/ci.yml must exist"
    ci_text = ci_file.read_text(encoding="utf-8")
    assert "pytest -ra -v" in ci_text


def test_target_personas_and_discoverability_section():
    readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_de = (REPO_ROOT / "README_de.md").read_text(encoding="utf-8")

    assert "## 15. Target Personas & Discoverability" in readme_en
    assert '<a id="target-personas--discoverability"></a>' in readme_en
    assert "Sovereign Agent Developers" in readme_en
    assert "Desktop & System Tray Application Authors" in readme_en
    assert "Privacy-First Enterprise Architects" in readme_en
    assert "Local LLM & Ollama Power Users" in readme_en

    assert "## 15. Zielgruppen & Auffindbarkeit" in readme_de
    assert '<a id="zielgruppen--auffindbarkeit"></a>' in readme_de
    assert "Entwickler autonomer Agenten" in readme_de
    assert "Desktop- & Tray-App-Entwickler" in readme_de
    assert "Datenschutzorientierte Enterprise-Architekten" in readme_de
    assert "Lokale LLM- & Ollama-Power-User" in readme_de


def test_third_party_licenses_section_and_invariants():
    readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_de = (REPO_ROOT / "README_de.md").read_text(encoding="utf-8")

    assert "## 16. Third-Party Licenses & Transparency" in readme_en
    assert '<a id="third-party-licenses--transparency"></a>' in readme_en
    assert "[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)" in readme_en
    assert "INV-LOCAL-01" in readme_en
    assert "INV-UNPRIV-02" in readme_en
    assert "INV-LOOPBACK-03" in readme_en

    assert "## 16. Drittanbieter-Lizenzen & Transparenz" in readme_de
    assert '<a id="drittanbieter-lizenzen--transparenz"></a>' in readme_de
    assert "[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)" in readme_de
    assert "INV-LOCAL-01" in readme_de
    assert "INV-UNPRIV-02" in readme_de
    assert "INV-LOOPBACK-03" in readme_de


def test_third_party_licenses_file_contract():
    lic_file = REPO_ROOT / "THIRD_PARTY_LICENSES.md"
    assert lic_file.exists(), "THIRD_PARTY_LICENSES.md must exist"
    content = lic_file.read_text(encoding="utf-8")

    assert "# Third-Party Licenses & Software Inventory" in content
    assert any(d in content for d in ["2026-11-01", "2026-10-08", "2026-10-01", "2026-09-20", "2026-09-12"])
    assert "httpx" in content
    assert "duckduckgo-search" in content
    assert "lxml" in content
    assert "pytest" in content
    assert "ruff" in content
    assert "MIT License" in content
    assert "BSD-3-Clause License" in content
    assert "Apache License 2.0" in content


def test_third_party_licenses_ten_invariants_table():
    lic_file = REPO_ROOT / "THIRD_PARTY_LICENSES.md"
    assert lic_file.exists(), "THIRD_PARTY_LICENSES.md must exist"
    content = lic_file.read_text(encoding="utf-8")
    expected_invariants = [
        "INV-LOCAL-01",
        "INV-UNPRIV-02",
        "INV-LOOPBACK-03",
        "INV-SSRF-04",
        "INV-POLICY-05",
        "INV-ISOLATION-06",
        "INV-BOUNDED-07",
        "INV-OFFLOAD-08",
        "INV-FAILCLOSED-09",
        "INV-SLA-10",
    ]
    for inv in expected_invariants:
        assert inv in content, f"Missing invariant {inv} in THIRD_PARTY_LICENSES.md"


def test_changelog_recent_pfad_b_entry():
    changelog = REPO_ROOT / "CHANGELOG.md"
    assert changelog.exists(), "CHANGELOG.md must exist"
    content = changelog.read_text(encoding="utf-8")
    assert "## [0.3.2] - 2026-09-12" in content
    assert "Third-Party Licenses & Software Inventory" in content
    assert "Target Personas & Audience Profiles" in content
    assert "Documentation & Navigation Modernization (Pfad B)" in content


def test_pep621_extended_project_urls():
    pyproject_file = REPO_ROOT / "pyproject.toml"
    assert pyproject_file.exists(), "pyproject.toml must exist"
    data = tomllib.loads(pyproject_file.read_text(encoding="utf-8"))
    urls = data.get("project", {}).get("urls", {})

    expected_keys = [
        "Homepage",
        "Documentation",
        "Repository",
        "Issues",
        "Changelog",
        "Contributing",
        "Security",
        "Notice",
        "Plain-Text License",
        "Third-Party Licenses",
        "Third-Party Licenses (Text)",
        "Level 1 SBOM",
        "LLM-Ready",
        "Organization",
    ]
    for key in expected_keys:
        assert key in urls, f"Missing key '{key}' in project.urls"


def test_ci_lifecycle_workflows_and_guardrails():
    stale_file = REPO_ROOT / ".github" / "workflows" / "stale.yml"
    welcome_file = REPO_ROOT / ".github" / "workflows" / "welcome.yml"
    assert stale_file.exists(), ".github/workflows/stale.yml must exist"
    assert welcome_file.exists(), ".github/workflows/welcome.yml must exist"

    stale_text = stale_file.read_text(encoding="utf-8")
    _assert_action_min_major(stale_text, "actions/stale", 9)
    assert "timeout-minutes: 10" in stale_text
    assert "issues: write" in stale_text
    assert "pull-requests: write" in stale_text

    welcome_text = welcome_file.read_text(encoding="utf-8")
    _assert_action_min_major(welcome_text, "actions/first-interaction", 3)
    assert "timeout-minutes: 5" in welcome_text
    assert "cancel-in-progress: true" in welcome_text
    assert "issues: write" in welcome_text
    assert "pull-requests: write" in welcome_text


def test_ascii_architecture_topology_projection():
    readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_de = (REPO_ROOT / "README_de.md").read_text(encoding="utf-8")

    assert "ASCII Architectural Topology Projection" in readme_en
    assert "ASCII-Architektur-Topologieprojektion" in readme_de

    for text in [readme_en, readme_de]:
        assert "[VIEW 1:" in text
        assert "[VIEW 2:" in text
        assert "[VIEW 3:" in text
        assert "[VIEW 4:" in text


def test_comparative_differentiation_matrix_and_statutory_disclaimer():
    readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_de = (REPO_ROOT / "README_de.md").read_text(encoding="utf-8")

    # Section 17 statutory disclaimer (§ 521 BGB) & 48h SLA
    assert "§ 521 BGB" in readme_en
    assert "§ 521 BGB" in readme_de
    assert "lukisch@users.noreply.github.com" in readme_en
    assert "lukisch@users.noreply.github.com" in readme_de
    assert "48 hours" in readme_en
    assert "48 Stunden" in readme_de

    # Section 18 comparative matrix
    assert "## 18. Competitive Differentiation Matrix & Alternatives" in readme_en
    assert "## 18. Wettbewerbs-Differenzierungsmatrix & Alternativen-Vergleich" in readme_de
    for target in ["LangChain", "AutoGen", "LlamaIndex"]:
        assert target in readme_en
        assert target in readme_de
    assert "Direct Vendor SDKs" in readme_en
    assert "Direkte Vendor-SDKs" in readme_de


def test_notice_attribution_file_contract():
    notice = REPO_ROOT / "NOTICE"
    assert notice.exists(), "NOTICE file must exist"
    content = notice.read_text(encoding="utf-8")
    assert "201miles-chat" in content
    assert "Copyright (c) 2026 Lukas Geiger" in content
    assert "open201miles" in content
    assert "open201miles" in content


def test_plain_text_sbom_companion_contract():
    sbom = REPO_ROOT / "THIRD_PARTY_LICENSES.txt"
    assert sbom.exists(), "THIRD_PARTY_LICENSES.txt must exist"
    content = sbom.read_text(encoding="utf-8")
    assert "THIRD-PARTY LICENSES & LEVEL 1 SBOM NOTICE" in content
    assert "INV-LOCAL-01" in content
    assert "INV-SLA-10" in content
    assert "§ 521 BGB" in content
    assert "RunAsInvoker" in content


def test_pep621_twenty_keywords_saturated():
    pyproject_file = REPO_ROOT / "pyproject.toml"
    assert pyproject_file.exists(), "pyproject.toml must exist"
    data = tomllib.loads(pyproject_file.read_text(encoding="utf-8"))
    keywords = data.get("project", {}).get("keywords", [])
    assert len(keywords) == 20, f"Expected exactly 20 saturated keywords, found {len(keywords)}"
    assert "agent-orchestration" in keywords
    assert "zero-egress" in keywords
    assert "anti-ssrf" in keywords


def test_auto_assign_workflow_contract():
    workflow_file = REPO_ROOT / ".github" / "workflows" / "auto-assign.yml"
    assert workflow_file.exists(), ".github/workflows/auto-assign.yml must exist"
    text = workflow_file.read_text(encoding="utf-8")
    _assert_action_min_major(text, "actions/github-script", 7)
    assert "timeout-minutes: 5" in text
    assert "cancel-in-progress: true" in text
    assert "pull-requests: write" in text


def test_label_sync_workflow_contract():
    workflow_file = REPO_ROOT / ".github" / "workflows" / "label-sync.yml"
    assert workflow_file.exists(), ".github/workflows/label-sync.yml must exist"
    text = workflow_file.read_text(encoding="utf-8")
    _assert_action_min_major(text, "actions/checkout", 4)
    _assert_action_min_major(text, "EndBug/label-sync", 2)
    assert "timeout-minutes: 5" in text
    assert "cancel-in-progress: true" in text
    assert "issues: write" in text


def test_labels_yml_contract():
    labels_file = REPO_ROOT / ".github" / "labels.yml"
    assert labels_file.exists(), ".github/labels.yml must exist"
    text = labels_file.read_text(encoding="utf-8")
    expected_labels = [
        "bug",
        "enhancement",
        "good first issue",
        "help wanted",
        "documentation",
        "duplicate",
        "wontfix",
        "priority: high",
        "priority: low",
        "needs-triage",
        "stale",
    ]
    for label in expected_labels:
        assert f"name: {label}" in text or f"name: '{label}'" in text, f"Missing label {label} in labels.yml"


def test_contributing_md_contract():
    contrib_file = REPO_ROOT / "CONTRIBUTING.md"
    assert contrib_file.exists(), "CONTRIBUTING.md must exist"
    text = contrib_file.read_text(encoding="utf-8")
    assert "[English](#english)" in text
    assert "[Deutsch](#deutsch)" in text
    assert "INV-LOCAL-01" in text
    assert "INV-SLA-10" in text
    assert "RunAsInvoker" in text
    assert "Local Development" in text


def test_changelog_unreleased_pfad_a_contract():
    changelog_file = REPO_ROOT / "CHANGELOG.md"
    assert changelog_file.exists(), "CHANGELOG.md must exist"
    text = changelog_file.read_text(encoding="utf-8")
    assert "## [Unreleased]" in text
    assert "CI/CD Lifecycle Workflows Provisioning & Hardening (Pfad A)" in text
    assert "Multi-Host Sync & Canonical Lock Defense (.gitignore)" in text
    assert "Level 1 SBOM Re-Audit & Recency Stand 2026-10-01" in text


def test_pep561_py_typed_present():
    py_typed = REPO_ROOT / "src" / "miles201_chat" / "py.typed"
    assert py_typed.exists(), "src/miles201_chat/py.typed must exist for PEP 561 compliance"
    pyproject = REPO_ROOT / "pyproject.toml"
    assert pyproject.exists()
    content = pyproject.read_text(encoding="utf-8")
    assert 'miles201_chat = ["py.typed"]' in content


def test_third_party_licenses_audit_currency_20261008():
    lic_md = (REPO_ROOT / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
    lic_txt = (REPO_ROOT / "THIRD_PARTY_LICENSES.txt").read_text(encoding="utf-8")

    assert (
        "**Audit Date:** 2026-11-01" in lic_md or "**Audit Date:** 2026-10-08" in lic_md
    ), "THIRD_PARTY_LICENSES.md must reflect 2026-11-01 or 2026-10-08 audit date"
    assert (
        "Audited: 2026-11-01" in lic_txt or "Audited: 2026-10-08" in lic_txt
    ), "THIRD_PARTY_LICENSES.txt must reflect 2026-11-01 or 2026-10-08 audit date"
    assert "RunAsInvoker" in lic_txt
    assert "INV-LOCAL-01" in lic_txt
    assert "INV-SLA-10" in lic_txt


def test_changelog_recent_pfad_b_20261008_unreleased():
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "Discoverability, Topic Saturation & Level 1 SBOM Currency" in changelog
    assert "2026-10-08" in changelog
    assert "0.3.3" in changelog
    assert "preserved unchanged" in changelog
    assert "agent-orchestration" in changelog


def test_version_freeze_discipline_033():
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["project"]["version"] == "0.3.3", "Version must remain strictly 0.3.3 per T-20260920-167562623"

    init_text = (REPO_ROOT / "src" / "miles201_chat" / "__init__.py").read_text(encoding="utf-8")
    assert '__version__ = "0.3.3"' in init_text

    llms_text = (REPO_ROOT / "llms.txt").read_text(encoding="utf-8")
    assert "- Version: 0.3.3" in llms_text


def test_changelog_recent_pfad_b_20261101_unreleased():
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "Discoverability, Test Badge Alignment & Read Evidence Documentation" in changelog
    assert "2026-11-01" in changelog
    assert "0.3.3" in changelog
    assert "preserved unchanged" in changelog
    assert "tests-198 passed" in changelog


def test_read_evidence_documentation_parity():
    readme_en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    readme_de = (REPO_ROOT / "README_de.md").read_text(encoding="utf-8")
    for text in [readme_en, readme_de]:
        assert "201miles.read-evidence.v1" in text
        assert "format_read_evidence" in text
def test_dependabot_configuration_present():
    dep_file = REPO_ROOT / ".github" / "dependabot.yml"
    assert dep_file.exists(), ".github/dependabot.yml must exist"
    text = dep_file.read_text(encoding="utf-8")
    assert "version: 2" in text
    assert 'package-ecosystem: "github-actions"' in text
    assert 'package-ecosystem: "pip"' in text
    assert "open-pull-requests-limit: 0" in text


def test_dedicated_contracts_suite_present():
    contracts_file = REPO_ROOT / "tests" / "test_contracts.py"
    assert contracts_file.exists(), "tests/test_contracts.py must exist"


def test_changelog_unreleased_pfad_a_20261102():
    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "CI Matrix Hardening, Dependabot Provisioning, Lock Defense & Contract Test Expansion (Pfad A — 2026-11-02)" in changelog


def test_assert_action_min_major_helper_contract():
    _assert_action_min_major("      - uses: actions/checkout@v4\n", "actions/checkout", 4)
    _assert_action_min_major("        uses: actions/checkout@v6 # inline comment\n", "actions/checkout", 4)
    _assert_action_min_major('      - uses: "actions/checkout@v6" # quoted\n', "actions/checkout", 4)
    _assert_action_min_major("      - uses: 'actions/checkout@v4.2.2'\n", "actions/checkout", 4)
    _assert_action_min_major(
        "      # - uses: actions/checkout@v3\n      - uses: actions/checkout@v6\n",
        "actions/checkout",
        4,
    )
    _assert_action_min_major("      - uses: actions/stale@v11\n", "actions/stale", 9)

    for invalid in (
        "      - uses: actions/checkout@v3\n",
        '      - uses: "actions/checkout@v3"\n',
        "      - uses: 'actions/checkout@v3'\n",
        "      - uses: actions/checkout@main\n",
        "      - uses: actions/checkout@de0fac2e4500dabe0009e67214ff5f5447ce83dd\n",
        "      - uses: actions/checkout@v04\n",
        "      - uses: actions/checkout@v4.01.0\n",
        "      - uses: actions/checkout\n",
        "      - uses: actions/checkout@\n",
        '      - uses: "actions/checkout@v6\n',
        '      - uses: "actions/checkout@v6 "\n',
        "      - uses: \n",
        "      # - uses: actions/checkout@v6\n      - run: echo commented out\n",
        '      - run: echo "uses: actions/checkout@v6"\n',
        "      - uses: actions/checkout-extra@v6\n",
        '      - uses: actions/checkout@v7\n      - uses: "actions/checkout@v3"\n',
        "      - uses: actions/checkout@v7\n      - uses: actions/checkout\n",
        "      - run: echo no action here\n",
    ):
        with pytest.raises(AssertionError):
            _assert_action_min_major(invalid, "actions/checkout", 4)
