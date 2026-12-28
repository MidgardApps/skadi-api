"""Every function is in one part of the weekly mutation run (PY-TEST-005)."""

import ast
import re
from fnmatch import fnmatchcase
from pathlib import Path

HERE = Path(__file__).resolve()
WORKFLOW = Path(".github", "workflows", "mutation-python.yml")
_FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)


def _in_module(path: Path) -> list[str]:
    """Names in one module as mutmut writes them: `x_name`, or `xǁClassǁname` for a method."""
    names: list[str] = []
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, _FUNCTION):
            names.append(f"x_{node.name}")
        elif isinstance(node, ast.ClassDef):
            names += [
                f"xǁ{node.name}ǁ{one.name}" for one in node.body if isinstance(one, _FUNCTION)
            ]
    return names


def _functions() -> list[str]:
    """Names of all functions with their module."""
    source = HERE.parents[1] / "src"
    return [
        ".".join((*path.relative_to(source).with_suffix("").parts, name))
        for path in sorted(source.rglob("*.py"))
        for name in _in_module(path)
    ]


def _patterns() -> list[str]:
    """Name patterns of the parts. mutmut runs this file from a copy inside the project."""
    root = next(folder for folder in HERE.parents if (folder / WORKFLOW).is_file())
    text = (root / WORKFLOW).read_text(encoding="utf-8")
    return re.findall(r"skadi\.[a-z_.]+\*", text)


def test_every_function_is_in_one_part() -> None:
    """A function in no part is never measured, and one in two parts counts twice."""
    patterns = _patterns()
    parts = {
        name: sum(fnmatchcase(f"{name}__mutmut_1", pattern) for pattern in patterns)
        for name in _functions()
    }
    assert {name: count for name, count in parts.items() if count != 1} == {}


def test_every_pattern_has_a_function() -> None:
    """A pattern of a function that is gone measures nothing."""
    names = _functions()
    assert [one for one in _patterns() if not any(fnmatchcase(name, one) for name in names)] == []


def test_a_package_file_holds_no_code() -> None:
    """The parts leave these files out."""
    files = (HERE.parents[1] / "src").rglob("__init__.py")
    assert [str(path) for path in files if "def " in path.read_text(encoding="utf-8")] == []
