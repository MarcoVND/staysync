import ast
from pathlib import Path

import pytest

SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "backend"
FORBIDDEN_IN_INNER_LAYERS = {
    "fastapi",
    "starlette",
    "sqlalchemy",
    "pydantic_settings",
    "pydantic",
    "httpx",
    "jinja2",
}


def imported_top_level_modules(source_file: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            modules.add(node.module.split(".")[0])
    return modules


@pytest.mark.parametrize("layer", ["domain", "application"])
def test_inner_layers_do_not_depend_on_frameworks(layer: str) -> None:
    source_files = list((SOURCE_ROOT / layer).rglob("*.py"))
    assert source_files

    violations = {
        str(source_file.relative_to(SOURCE_ROOT)): sorted(
            imported_top_level_modules(source_file) & FORBIDDEN_IN_INNER_LAYERS
        )
        for source_file in source_files
        if imported_top_level_modules(source_file) & FORBIDDEN_IN_INNER_LAYERS
    }
    assert violations == {}


def test_domain_does_not_depend_on_outer_layers() -> None:
    outer_layers = {"application", "infrastructure", "api"}
    for source_file in (SOURCE_ROOT / "domain").rglob("*.py"):
        text = source_file.read_text(encoding="utf-8")
        for layer in outer_layers:
            assert f"backend.{layer}" not in text, f"{source_file} imports backend.{layer}"
