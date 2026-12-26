import pytest
from fastapi import HTTPException

from app.main import package_names_from_manifest


def test_requirements_file_normalizes_names_and_ignores_options():
    content = """\
# a comment
Requests>=2.30
httpx[http2]>=0.27
my-package @ https://example.invalid/my-package.whl
git+https://example.invalid/team/repo.git#egg=Some_Pkg
-r common.txt
--index-url https://example.invalid/simple
requests==2.31
"""

    names, ignored = package_names_from_manifest("requirements.txt", content)

    assert names == ["requests", "httpx", "my-package", "some-pkg"]
    assert ignored == 2


def test_pyproject_reads_pep_621_optional_and_dependency_groups():
    content = """\
[project]
dependencies = ["requests>=2", "httpx[http2]"]

[project.optional-dependencies]
dev = ["pytest>=8"]

[dependency-groups]
lint = ["ruff"]
test = [{ include-group = "lint" }, "coverage"]
"""

    names, ignored = package_names_from_manifest("pyproject.toml", content)

    assert names == ["requests", "httpx", "pytest", "ruff", "coverage"]
    assert ignored == 0


def test_pyproject_reads_poetry_dependencies_and_skips_python():
    content = """\
[tool.poetry.dependencies]
python = ">=3.10"
requests = "^2.30"
numpy = "^2.0"

[tool.poetry.group.dev.dependencies]
pytest = "^8.0"
"""

    names, ignored = package_names_from_manifest("pyproject.toml", content)

    assert names == ["requests", "numpy", "pytest"]
    assert ignored == 0


def test_invalid_toml_returns_a_client_error():
    with pytest.raises(HTTPException) as error:
        package_names_from_manifest("pyproject.toml", "[project\ndependencies = [")

    assert error.value.status_code == 400


def test_manifest_rejects_more_than_500_distinct_packages():
    content = "\n".join(f"demo-package-{index}>=1" for index in range(501))

    with pytest.raises(HTTPException) as error:
        package_names_from_manifest("requirements.txt", content)

    assert error.value.status_code == 400
