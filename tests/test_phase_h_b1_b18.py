"""Tests for Phase H: B-1 (CI workflow hardening) + B-18 (Browser extension stubs check)."""
from pathlib import Path


# ── B-1 Tests: CI Pipeline Hardening ─────────────────────────────────────────

def test_reusable_security_workflow_exists():
    """B-1: reusable-security.yml workflow file must exist."""
    workflow = Path(".github/workflows/reusable-security.yml")
    assert workflow.exists()


def test_bandit_step_gates_ci():
    """B-1: Bandit step must not swallow exit code with '|| true'."""
    content = Path(".github/workflows/reusable-security.yml").read_text(encoding="utf-8")
    # Bandit line must not end with || true
    lines = content.splitlines()
    bandit_lines = [line for line in lines if "bandit" in line and "pip" not in line and not line.strip().startswith("#")]
    for line in bandit_lines:
        assert "|| true" not in line, f"Bandit step still contains '|| true': {line}"


def test_bandit_report_artifact_uploaded():
    """B-1: Bandit report must be uploaded as artifact."""
    content = Path(".github/workflows/reusable-security.yml").read_text(encoding="utf-8")
    assert "upload-artifact" in content
    assert "bandit-security-report" in content


# ── B-18 Tests: Browser Extension Check ─────────────────────────────────────

def test_no_browser_extension_stubs_in_backend():
    """B-18: Verify services/ contains no browser extension mock stubs or references."""
    services_dir = Path("services")
    matches = []
    for p in services_dir.rglob("*.py"):
        text = p.read_text(encoding="utf-8", errors="ignore")
        if "browser_extension" in text or "chrome_extension_stub" in text:
            matches.append(str(p))
    assert len(matches) == 0, f"Found browser extension stubs in services: {matches}"
