"""Enforces the dependency direction: routes -> services -> repositories and clients."""

import ast
from pathlib import Path

import pytest

SOURCE_ROOT = Path(__file__).parents[1] / "src"

FORBIDDEN_IMPORTS: dict[str, tuple[str, ...]] = {
    "routes": ("src.repositories", "src.clients", "aiosqlite", "httpx", "anthropic"),
    "services": ("src.routes", "fastapi", "starlette"),
    "repositories": ("src.routes", "src.services", "src.clients", "fastapi", "httpx", "anthropic"),
    "clients": ("src.routes", "src.services", "src.repositories", "fastapi", "aiosqlite"),
}

# FastAPI resolves dependency annotations at runtime, so deps.py needs the real types.
ALLOWED_EXCEPTIONS: dict[str, tuple[str, ...]] = {
    "routes/deps.py": ("aiosqlite", "httpx", "anthropic")
}


def find_imported_modules(tree: ast.AST) -> set[str]:
    imported_modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported_modules.add(node.module)
            # "from src import routes" names the layer in the alias, not the module.
            imported_modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return imported_modules


def is_httpx_called(tree: ast.AST) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "httpx"
        for node in ast.walk(tree)
    )


def find_violations(relative_path: str, source_code: str) -> list[str]:
    tree = ast.parse(source_code)
    layer = relative_path.split("/")[0]
    allowed = ALLOWED_EXCEPTIONS.get(relative_path, ())
    violations = [
        f"{relative_path} must not import {forbidden}"
        for forbidden in FORBIDDEN_IMPORTS.get(layer, ())
        if forbidden not in allowed
        and any(
            module == forbidden or module.startswith(f"{forbidden}.")
            for module in find_imported_modules(tree)
        )
    ]
    if layer not in ("clients", "main.py") and is_httpx_called(tree):
        violations.append(f"{relative_path} must not call httpx")
    if layer == "clients" and "httpx.AsyncClient(" in source_code:
        violations.append(f"{relative_path} must not create an HTTP client")
    return violations


def test_source_follows_layer_rules() -> None:
    source_files = sorted(SOURCE_ROOT.rglob("*.py"))
    assert source_files
    violations = [
        violation
        for source_file in source_files
        for violation in find_violations(
            source_file.relative_to(SOURCE_ROOT).as_posix(), source_file.read_text()
        )
    ]
    assert violations == []


@pytest.mark.parametrize(
    ("relative_path", "source_code"),
    [
        ("routes/articles.py", "from src.repositories import article_repository"),
        ("routes/articles.py", "from src import clients"),
        ("routes/articles.py", "import httpx"),
        ("routes/articles.py", "from anthropic import AsyncAnthropic"),
        ("services/article_service.py", "from fastapi import HTTPException"),
        ("services/article_service.py", "import httpx\nhttpx.AsyncClient()"),
        ("repositories/article_repository.py", "from src.services import topic_service"),
        ("clients/news_api.py", "import src.routes.articles"),
        ("clients/news_api.py", "import httpx\nhttp = httpx.AsyncClient()"),
    ],
)
def test_forbidden_code_is_reported(relative_path: str, source_code: str) -> None:
    assert find_violations(relative_path, source_code)


@pytest.mark.parametrize(
    ("relative_path", "source_code"),
    [
        ("routes/deps.py", "import aiosqlite\nimport httpx"),
        ("services/ingestion_service.py", "import httpx\nfrom src.clients import news_api"),
        ("main.py", "import httpx\nhttpx.AsyncClient()"),
    ],
)
def test_allowed_code_is_not_reported(relative_path: str, source_code: str) -> None:
    assert find_violations(relative_path, source_code) == []
