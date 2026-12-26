"""Dependency manifest parsing for requirements.txt and pyproject.toml."""

from __future__ import annotations

import re
from typing import Any

from fastapi import HTTPException

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib


def normalize_distribution_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_name(line: str) -> str | None:
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    egg = re.search(r"(?:#|&)egg=([A-Za-z0-9][A-Za-z0-9._-]*)", raw)
    if egg:
        return normalize_distribution_name(egg.group(1))
    if raw.startswith("-"):
        return None
    # PEP 508 entries start with the distribution name, including direct refs.
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", raw)
    return normalize_distribution_name(match.group(1)) if match else None


def package_names_from_manifest(filename: str, content: str) -> tuple[list[str], int]:
    names: list[str] = []
    ignored = 0

    def add_requirement(value: Any) -> None:
        nonlocal ignored
        if not isinstance(value, str):
            ignored += 1
            return
        name = requirement_name(value)
        if name:
            names.append(name)
        elif value.strip() and not value.strip().startswith("#"):
            ignored += 1

    if filename.lower().endswith(".toml"):
        try:
            document = tomllib.loads(content)
        except Exception as exc:
            raise HTTPException(
                status_code=400, detail=f"Could not read the TOML file: {exc}"
            ) from exc

        project = document.get("project", {})
        for requirement in project.get("dependencies", []):
            add_requirement(requirement)
        for group in project.get("optional-dependencies", {}).values():
            for requirement in group:
                add_requirement(requirement)

        poetry = document.get("tool", {}).get("poetry", {})
        poetry_dependencies = [poetry.get("dependencies", {})]
        poetry_dependencies.extend(
            group.get("dependencies", {}) for group in poetry.get("group", {}).values()
        )
        for dependencies in poetry_dependencies:
            for name in dependencies:
                if name.lower() != "python":
                    add_requirement(name)

        dependency_groups = document.get("dependency-groups", {})

        def add_group(group_name: str, visited: set[str]) -> None:
            nonlocal ignored
            if group_name in visited:
                return
            visited.add(group_name)
            for entry in dependency_groups.get(group_name, []):
                if isinstance(entry, str):
                    add_requirement(entry)
                elif isinstance(entry, dict) and isinstance(entry.get("include-group"), str):
                    add_group(entry["include-group"], visited)
                else:
                    ignored += 1

        for group_name in dependency_groups:
            add_group(group_name, set())
    else:
        for line in content.splitlines():
            add_requirement(line.split(" #", 1)[0])

    unique_names = list(dict.fromkeys(names))
    if len(unique_names) > 500:
        raise HTTPException(
            status_code=400,
            detail="This manifest contains more than 500 distinct packages.",
        )
    return unique_names, ignored
