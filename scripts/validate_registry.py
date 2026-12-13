#!/usr/bin/env python3
"""Validate the skills-registry v2 registry.yaml contract.

This is a zero-dependency validator: it uses only the Python 3 standard
library, plus PyYAML when available. If PyYAML is not installed it fails with
a clear, actionable error instead of silently mis-parsing YAML.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - depends on environment
    yaml = None

KIND_VALUES = {"local", "external"}
STATUS_VALUES = {"verified", "draft", "external", "deprecated", "planned"}
TARGET_VALUES = {"codex", "antigravity", "pi", "soloflow"}

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
CHECKSUM_RE = re.compile(r"^[a-f0-9]{64}$")

# Hardcoded vendor lock-in markers that local SKILL.md files must not contain.
LOCKIN_MARKERS = ("provider: anthropic", "claude-sonnet", "depends_on")


def require_yaml() -> None:
    if yaml is None:
        raise RuntimeError(
            "PyYAML is not installed. Install it with: python3 -m pip install PyYAML"
        )


def load_yaml(path: str):
    require_yaml()
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def parse_frontmatter(text: str):
    """Return the YAML frontmatter dict of a SKILL.md file, or None if invalid."""
    require_yaml()
    if not text.startswith("---"):
        return None
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None
    try:
        data = yaml.safe_load("\n".join(lines[1:end]))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def sha256_file(path: str) -> str:
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def validate_input(item, prefix: str, errors: list[str]) -> None:
    if not isinstance(item, dict):
        errors.append(f"{prefix}: must be a mapping")
        return
    if not isinstance(item.get("name"), str) or not item.get("name").strip():
        errors.append(f"{prefix}.name must be a non-empty string")
    if not isinstance(item.get("required"), bool):
        errors.append(f"{prefix}.required must be a boolean")
    if not isinstance(item.get("description"), str) or not item.get("description").strip():
        errors.append(f"{prefix}.description must be a non-empty string")


def validate_output(item, prefix: str, errors: list[str]) -> None:
    if not isinstance(item, dict):
        errors.append(f"{prefix}: must be a mapping")
        return
    if not isinstance(item.get("name"), str) or not item.get("name").strip():
        errors.append(f"{prefix}.name must be a non-empty string")
    if not isinstance(item.get("description"), str) or not item.get("description").strip():
        errors.append(f"{prefix}.description must be a non-empty string")


def validate_local(skill: dict, prefix: str, root: str, errors: list[str]) -> None:
    path = skill.get("path")
    entrypoint = skill.get("entrypoint")
    checksum = skill.get("checksum")

    if not isinstance(path, str) or not path.strip():
        errors.append(f"{prefix}.path is required for kind: local")
        return
    if not isinstance(entrypoint, str) or not entrypoint.strip():
        errors.append(f"{prefix}.entrypoint is required for kind: local")
    if not isinstance(checksum, str) or not CHECKSUM_RE.match(checksum):
        errors.append(f"{prefix}.checksum must be a 64-char sha256 hex digest")

    skill_dir = os.path.join(root, path)
    if not os.path.isdir(skill_dir):
        errors.append(f"{prefix}.path {path!r} does not exist on disk")
        return
    if not isinstance(entrypoint, str) or not entrypoint.strip():
        return
    entry_path = os.path.join(skill_dir, entrypoint)
    if not os.path.isfile(entry_path):
        errors.append(f"{prefix}.entrypoint {entrypoint!r} not found under {path!r}")
        return

    try:
        raw = open(entry_path, "rb").read()
    except OSError as exc:
        errors.append(f"{prefix}: cannot read {entry_path}: {exc}")
        return

    actual = hashlib.sha256(raw).hexdigest()
    if isinstance(checksum, str) and checksum != actual:
        errors.append(f"{prefix}.checksum mismatch: expected {checksum}, actual {actual}")

    text = raw.decode("utf-8", errors="replace")
    lower = text.lower()
    for marker in LOCKIN_MARKERS:
        if marker in lower:
            errors.append(
                f"{prefix}: {entrypoint} contains hardcoded vendor lock-in marker {marker!r}"
            )

    fm = parse_frontmatter(text)
    if fm is None:
        errors.append(f"{prefix}: {entrypoint} has no valid YAML frontmatter")
    else:
        if fm.get("name") != skill.get("name"):
            errors.append(
                f"{prefix}: frontmatter name must match registry name {skill.get('name')!r}"
            )
        if fm.get("description") != skill.get("description"):
            errors.append(
                f"{prefix}: frontmatter description must match registry description"
            )


def validate_external(skill: dict, prefix: str, errors: list[str]) -> None:
    if skill.get("status") == "planned":
        return
    source = skill.get("source")
    if not isinstance(source, str) or not source.strip():
        errors.append(
            f"{prefix}: kind external with status external requires a non-empty "
            "source URL (or set status: planned)"
        )
    elif not (source.startswith("http://") or source.startswith("https://")):
        errors.append(f"{prefix}.source must be an http(s) URL, got {source!r}")


def validate_skill(skill: dict, prefix: str, root: str, errors: list[str]) -> None:
    name = skill.get("name")
    if not isinstance(name, str) or not KEBAB_RE.match(name):
        errors.append(f"{prefix}.name must be a kebab-case string, got {name!r}")

    version = skill.get("version")
    if not isinstance(version, str) or not SEMVER_RE.match(version):
        errors.append(f"{prefix}.version must be semver x.y.z, got {version!r}")

    description = skill.get("description")
    if not isinstance(description, str) or len(description) == 0:
        errors.append(f"{prefix}.description must be a non-empty string")
    elif len(description) > 1024:
        errors.append(f"{prefix}.description must be <= 1024 characters")

    author = skill.get("author")
    if not isinstance(author, str) or not author.strip():
        errors.append(f"{prefix}.author must be a non-empty string")

    license_ = skill.get("license")
    if not isinstance(license_, str) or not license_.strip():
        errors.append(f"{prefix}.license must be a non-empty string")

    tags = skill.get("tags")
    if not isinstance(tags, list) or len(tags) == 0:
        errors.append(f"{prefix}.tags must be a non-empty list")
    else:
        for i, tag in enumerate(tags):
            if not isinstance(tag, str) or not tag.strip():
                errors.append(f"{prefix}.tags[{i}] must be a non-empty string")

    kind = skill.get("kind")
    if kind not in KIND_VALUES:
        errors.append(f"{prefix}.kind must be one of {sorted(KIND_VALUES)}, got {kind!r}")

    status = skill.get("status")
    if status not in STATUS_VALUES:
        errors.append(f"{prefix}.status must be one of {sorted(STATUS_VALUES)}, got {status!r}")

    targets = skill.get("targets")
    if not isinstance(targets, list) or len(targets) == 0:
        errors.append(f"{prefix}.targets must be a non-empty list")
    else:
        for i, target in enumerate(targets):
            if target not in TARGET_VALUES:
                errors.append(
                    f"{prefix}.targets[{i}] must be one of {sorted(TARGET_VALUES)}, got {target!r}"
                )

    runtime = skill.get("runtime")
    if not isinstance(runtime, str) or not runtime.strip():
        errors.append(f"{prefix}.runtime must be a non-empty string")

    inputs = skill.get("inputs")
    if not isinstance(inputs, list):
        errors.append(f"{prefix}.inputs must be a list")
    else:
        for i, item in enumerate(inputs):
            validate_input(item, f"{prefix}.inputs[{i}]", errors)

    outputs = skill.get("outputs")
    if not isinstance(outputs, list):
        errors.append(f"{prefix}.outputs must be a list")
    else:
        for i, item in enumerate(outputs):
            validate_output(item, f"{prefix}.outputs[{i}]", errors)

    if kind == "local":
        validate_local(skill, prefix, root, errors)
    elif kind == "external":
        validate_external(skill, prefix, errors)


def validate_local_sync(root: str, local_paths: list[str], errors: list[str]) -> None:
    skills_dir = os.path.join(root, "skills")
    if not os.path.isdir(skills_dir):
        errors.append("skills/ directory not found")
        return
    dirs = sorted(
        entry.name for entry in os.scandir(skills_dir) if entry.is_dir()
    )
    registered = set(local_paths)
    for d in dirs:
        expected_path = os.path.join("skills", d)
        if expected_path not in registered:
            errors.append(
                f"directory {expected_path!r} under skills/ is not registered in registry.yaml"
            )
    for path in registered:
        if not path.startswith("skills/"):
            errors.append(f"local path {path!r} must be under skills/")


def validate_registry(root: str) -> list[str]:
    errors: list[str] = []
    registry_path = os.path.join(root, "registry.yaml")
    if not os.path.isfile(registry_path):
        return ["registry.yaml not found"]

    try:
        data = load_yaml(registry_path)
    except Exception as exc:
        return [f"failed to parse registry.yaml: {exc}"]

    if not isinstance(data, dict):
        return ["registry.yaml top-level must be a mapping"]

    if data.get("version") != 2:
        errors.append(f"top-level version must be 2, got {data.get('version')!r}")
    updated = data.get("updated")
    if not isinstance(updated, str) or not updated.strip():
        errors.append("top-level updated must be a non-empty string")

    skills = data.get("skills")
    if not isinstance(skills, list):
        errors.append("top-level skills must be a list")
        return errors

    names: list[str] = []
    local_paths: list[str] = []
    for idx, skill in enumerate(skills):
        prefix = f"skills[{idx}]"
        if not isinstance(skill, dict):
            errors.append(f"{prefix}: must be a mapping")
            continue
        validate_skill(skill, prefix, root, errors)
        if isinstance(skill.get("name"), str):
            names.append(skill["name"])
        if skill.get("kind") == "local" and isinstance(skill.get("path"), str):
            local_paths.append(skill["path"])

    seen: dict[str, int] = {}
    for n in names:
        seen[n] = seen.get(n, 0) + 1
    for n, count in seen.items():
        if count > 1:
            errors.append(f"duplicate skill name {n!r} ({count} occurrences)")

    seen_paths: dict[str, int] = {}
    for p in local_paths:
        seen_paths[p] = seen_paths.get(p, 0) + 1
    for p, count in seen_paths.items():
        if count > 1:
            errors.append(f"duplicate local path {p!r}")

    validate_local_sync(root, local_paths, errors)
    return errors


def update_checksums(root: str) -> int:
    require_yaml()
    registry_path = os.path.join(root, "registry.yaml")
    if not os.path.isfile(registry_path):
        print("ERROR: registry.yaml not found", file=sys.stderr)
        return 1
    try:
        data = load_yaml(registry_path)
    except Exception as exc:
        print(f"ERROR: failed to parse registry.yaml: {exc}", file=sys.stderr)
        return 1

    skills = data.get("skills")
    if not isinstance(skills, list):
        print("ERROR: top-level skills must be a list", file=sys.stderr)
        return 1

    updated = 0
    for idx, skill in enumerate(skills):
        if not isinstance(skill, dict) or skill.get("kind") != "local":
            continue
        path = skill.get("path")
        entrypoint = skill.get("entrypoint") or "SKILL.md"
        if not isinstance(path, str) or not path.strip():
            print(f"ERROR: skills[{idx}] (kind: local) is missing path", file=sys.stderr)
            return 1
        entry_path = os.path.join(root, path, entrypoint)
        try:
            checksum = sha256_file(entry_path)
        except OSError as exc:
            print(f"ERROR: cannot read {entry_path}: {exc}", file=sys.stderr)
            return 1
        skill["checksum"] = checksum
        updated += 1

    with open(registry_path, "w", encoding="utf-8") as fh:
        yaml.safe_dump(
            data, fh, allow_unicode=True, sort_keys=False, default_flow_style=False
        )
    print(f"updated checksums for {updated} local skill(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the skills-registry v2 registry.yaml contract."
    )
    parser.add_argument(
        "--root",
        default=".",
        help="repository root containing registry.yaml (default: current directory)",
    )
    parser.add_argument(
        "--update-checksums",
        action="store_true",
        help="recompute and write sha256 checksums for all kind: local skills",
    )
    args = parser.parse_args(argv)

    if args.update_checksums:
        return update_checksums(args.root)

    errors = validate_registry(args.root)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        print(f"validation failed with {len(errors)} error(s)", file=sys.stderr)
        return 1

    print("registry.yaml is valid (schema v2)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
