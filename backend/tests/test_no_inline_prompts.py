"""Prompt text belongs in /prompts, not in a string literal under app/."""

from __future__ import annotations

import ast
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"

# A short instruction block, or any very long literal. Docstrings are skipped.
_CUES = re.compile(
    r"(?i)(you answer|you check|rewrite the|numbered sources|standalone search|"
    r"unsupported_claims|insufficient_evidence|return one json|return the query|\brules:)"
)
_MIN_NEWLINES = 4
_LONG_NEWLINES = 8


def find_inline_prompts(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = _docstring_ids(tree)
    findings: list[str] = []
    for node, text in _literals(tree, docstrings):
        newlines = text.count("\n")
        if newlines >= _LONG_NEWLINES or (newlines >= _MIN_NEWLINES and _CUES.search(text)):
            findings.append(f"{_display(path)}:{node.lineno}")
    return findings


def _display(path: Path) -> Path:
    try:
        return path.relative_to(APP_DIR.parent)
    except ValueError:
        return path


def _docstring_ids(tree: ast.AST) -> set[int]:
    found: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            found.add(id(first.value))
    return found


def _literals(tree: ast.AST, docstrings: set[int]) -> list[tuple[ast.AST, str]]:
    found: list[tuple[ast.AST, str]] = []

    class _Visitor(ast.NodeVisitor):
        def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
            parts = [
                value.value
                for value in node.values
                if isinstance(value, ast.Constant) and isinstance(value.value, str)
            ]
            text = "".join(parts)
            if text:
                found.append((node, text))

        def visit_Constant(self, node: ast.Constant) -> None:
            if isinstance(node.value, str) and id(node) not in docstrings:
                found.append((node, node.value))

    _Visitor().visit(tree)
    return found


def test_heuristic_flags_a_prompt_literal(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        'SYSTEM = """\n'
        "You answer questions using only the numbered sources.\n"
        "\n"
        "Rules:\n"
        "- Cite every fact.\n"
        '- Be concise.\n"""\n',
        encoding="utf-8",
    )
    assert find_inline_prompts(sample)


def test_heuristic_ignores_docstrings(tmp_path: Path) -> None:
    sample = tmp_path / "sample.py"
    sample.write_text(
        '"""\n'
        "You answer questions using only the numbered sources.\n"
        "\n"
        "Rules:\n"
        "- Cite every fact.\n"
        '- Be concise.\n"""\n'
        "\n"
        "def ok() -> None:\n"
        "    return None\n",
        encoding="utf-8",
    )
    assert find_inline_prompts(sample) == []


def test_app_has_no_inline_prompts() -> None:
    findings: list[str] = []
    for path in sorted(APP_DIR.rglob("*.py")):
        # Allow-list is this package only: the versioned templates live here.
        # The walk is app/ Python, so tests, SQL migrations, and docs are out of scope.
        # Docstrings are dropped in find_inline_prompts.
        if path.relative_to(APP_DIR).parts[0] == "prompts":
            continue
        findings.extend(find_inline_prompts(path))
    assert findings == []
