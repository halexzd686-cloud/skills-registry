"""Tests for scripts/validate_registry.py.

The tests exercise the validator as a black box by running it in temporary
repository copies, so negative cases fail cleanly with a non-zero exit code
and a clear error message rather than a Python traceback.
"""

import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "validate_registry.py"

DEMO_SKILL = """---
name: demo
version: 1.0.0
description: A demo skill
author: test
license: MIT
tags: [demo]
targets: [codex, pi]
---

# Demo

Do something useful.
"""


def make_minimal_repo(root: Path) -> Path:
    """Create a minimal but valid registry repo with one local skill."""
    skill_dir = root / "skills" / "demo"
    skill_dir.mkdir(parents=True)
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(DEMO_SKILL, encoding="utf-8")
    checksum = hashlib.sha256(skill_md.read_bytes()).hexdigest()
    registry = {
        "version": 2,
        "updated": "2026-12-13",
        "skills": [
            {
                "name": "demo",
                "version": "1.0.0",
                "description": "A demo skill",
                "author": "test",
                "license": "MIT",
                "tags": ["demo"],
                "kind": "local",
                "status": "verified",
                "targets": ["codex", "pi"],
                "runtime": "prompt-only",
                "inputs": [{"name": "task", "required": True, "description": "task"}],
                "outputs": [{"name": "result", "description": "result"}],
                "path": "skills/demo",
                "entrypoint": "SKILL.md",
                "checksum": checksum,
            }
        ],
    }
    (root / "registry.yaml").write_text(
        yaml.safe_dump(registry, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return root


def load_registry(root: Path) -> dict:
    return yaml.safe_load((root / "registry.yaml").read_text(encoding="utf-8"))


def write_registry(root: Path, data: dict) -> None:
    (root / "registry.yaml").write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )


def run_validator(root: Path):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        cwd=str(root),
        capture_output=True,
        text=True,
    )


class RegistryValidationTests(unittest.TestCase):
    def assert_passes(self, root: Path) -> None:
        result = run_validator(root)
        self.assertEqual(result.returncode, 0, msg=result.stderr)

    def assert_fails(self, root: Path, expected: str) -> None:
        result = run_validator(root)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(expected, result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_current_registry_passes(self) -> None:
        result = run_validator(REPO_ROOT)
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("valid", result.stdout)

    def test_missing_local_directory_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_minimal_repo(Path(tmp))
            shutil.rmtree(root / "skills" / "demo")
            self.assert_fails(root, "does not exist on disk")

    def test_mismatched_checksum_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_minimal_repo(Path(tmp))
            data = load_registry(root)
            data["skills"][0]["checksum"] = "0" * 64
            write_registry(root, data)
            self.assert_fails(root, "checksum mismatch")

    def test_invalid_kebab_case_name_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_minimal_repo(Path(tmp))
            data = load_registry(root)
            data["skills"][0]["name"] = "DemoSkill"
            write_registry(root, data)
            self.assert_fails(root, "kebab-case")

    def test_hardcoded_provider_anthropic_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_minimal_repo(Path(tmp))
            skill_md = root / "skills" / "demo" / "SKILL.md"
            skill_md.write_text(
                DEMO_SKILL.replace(
                    "targets: [codex, pi]",
                    "targets: [codex, pi]\nprovider: anthropic",
                ),
                encoding="utf-8",
            )
            self.assert_fails(root, "vendor lock-in")

    def test_unregistered_directory_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_minimal_repo(Path(tmp))
            extra = root / "skills" / "extra"
            extra.mkdir()
            (extra / "SKILL.md").write_text(DEMO_SKILL, encoding="utf-8")
            self.assert_fails(root, "not registered")


if __name__ == "__main__":
    unittest.main()
