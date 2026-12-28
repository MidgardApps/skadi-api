"""Every module is in one part of the weekly mutation run (PY-TEST-005)."""

import re
from fnmatch import fnmatchcase
from pathlib import Path

HERE = Path(__file__).resolve()
WORKFLOW = Path(".github", "workflows", "mutation-python.yml")


def _modules() -> list[str]:
    """Names of all modules that hold code."""
    source = HERE.parents[1] / "src"
    return [
        ".".join(path.relative_to(source).with_suffix("").parts)
        for path in sorted(source.rglob("*.py"))
        if path.name != "__init__.py"
    ]


def _patterns() -> list[str]:
    """Name patterns of the parts. mutmut runs this file from a copy inside the project."""
    root = next(folder for folder in HERE.parents if (folder / WORKFLOW).is_file())
    text = (root / WORKFLOW).read_text(encoding="utf-8")
    return re.findall(r"skadi\.[a-z_.]*\*", text)


def test_every_module_is_in_one_part() -> None:
    """A module in no part is never measured, and one in two parts counts twice."""
    patterns = _patterns()
    parts = {
        name: sum(fnmatchcase(f"{name}.x", pattern) for pattern in patterns) for name in _modules()
    }
    assert {name: count for name, count in parts.items() if count != 1} == {}


def test_every_part_has_a_module() -> None:
    """A pattern of a module that is gone makes its part fail."""
    names = [f"{name}.x" for name in _modules()]
    assert [one for one in _patterns() if not any(fnmatchcase(name, one) for name in names)] == []


def test_a_package_file_holds_no_code() -> None:
    """The parts leave these files out."""
    files = (HERE.parents[1] / "src").rglob("__init__.py")
    assert [str(path) for path in files if "def " in path.read_text(encoding="utf-8")] == []
