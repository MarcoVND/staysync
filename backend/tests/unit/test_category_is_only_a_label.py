"""HU-09: the apartment is a room type with category `apartment`; the category only changes the label.

No business rule (deposit, seasons, extra person, check-in/out, cleaning, availability) may branch
on it. This static test walks the source: the category may be copied, stored and serialized, but it
is never compared, filtered by or matched against `RoomCategory.ROOM` / `RoomCategory.APARTMENT`.
"""

import ast
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "backend"
ENUM_DEFINITION = SOURCE_ROOT / "domain" / "enums.py"
# The default of the field when a client sends no category: data, not a rule.
DEFAULT_CATEGORY_USES = {SOURCE_ROOT / "api" / "schemas" / "room_types.py"}
SQL_COMPARISON_METHODS = {"is_", "is_not", "in_", "not_in", "like", "ilike", "__eq__", "__ne__"}


def _mentions_category(node: ast.AST) -> bool:
    return any(
        (isinstance(child, ast.Attribute) and child.attr == "category")
        or (isinstance(child, ast.Name) and child.id == "category")
        for child in ast.walk(node)
    )


def _source_files() -> list[Path]:
    return [
        source_file
        for source_file in SOURCE_ROOT.rglob("*.py")
        if "migrations" not in source_file.parts
    ]


def test_no_comparison_or_match_reads_the_category():
    violations: list[str] = []
    for source_file in _source_files():
        for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8"))):
            reads_it = (
                (isinstance(node, ast.Compare) and _mentions_category(node))
                or (
                    isinstance(node, (ast.If, ast.While, ast.IfExp))
                    and _mentions_category(node.test)
                )
                or (isinstance(node, ast.Match) and _mentions_category(node.subject))
                or (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr in SQL_COMPARISON_METHODS
                    and _mentions_category(node.func.value)
                )
            )
            if reads_it:
                violations.append(f"{source_file.relative_to(SOURCE_ROOT)}:{node.lineno}")  # type: ignore[attr-defined]
    assert violations == []


def test_the_category_members_are_only_named_where_the_enum_is_defined():
    violations = [
        str(source_file.relative_to(SOURCE_ROOT))
        for source_file in _source_files()
        if source_file != ENUM_DEFINITION
        and source_file not in DEFAULT_CATEGORY_USES
        and any(
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "RoomCategory"
            for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8")))
        )
    ]
    assert violations == []


def test_the_category_never_appears_in_raw_sql_text():
    violations = [
        str(source_file.relative_to(SOURCE_ROOT))
        for source_file in _source_files()
        if any(
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and "category" in node.value
            and any(keyword in node.value.upper() for keyword in ("SELECT ", "WHERE ", "JOIN "))
            for node in ast.walk(ast.parse(source_file.read_text(encoding="utf-8")))
        )
    ]
    assert violations == []


def test_the_checker_itself_catches_a_rule_that_reads_the_category():
    sample = ast.parse("if room_type.category == RoomCategory.APARTMENT:\n    charge_less()\n")

    assert any(isinstance(n, ast.If) and _mentions_category(n.test) for n in ast.walk(sample))
