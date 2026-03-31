"""AST-based symbol extraction from Python source files.

Walks the Abstract Syntax Tree to identify function definitions, class
definitions, and their docstrings.  This lets the agent map diff hunk
line ranges to *semantic* code symbols ("function ``process_payment``
was modified") rather than raw line numbers.
"""

from __future__ import annotations

import ast
import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class Symbol:
    """A code symbol extracted from source."""

    name: str
    type: str  # "function", "async_function", "class", "method"
    line_start: int
    line_end: int
    file_path: str = ""
    docstring: str = ""
    decorators: list[str] = field(default_factory=list)
    parent_class: str | None = None

    @property
    def qualified_name(self) -> str:
        if self.parent_class:
            return f"{self.parent_class}.{self.name}"
        return self.name


def extract_python_symbols(source: str, file_path: str = "") -> list[Symbol]:
    """Extract function and class symbols from Python source code.

    Parameters
    ----------
    source : str
        Raw Python source code string.
    file_path : str
        Path of the file being parsed (for metadata).

    Returns
    -------
    list[Symbol]
        All functions, classes, and methods found in the AST.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        logger.warning("Failed to parse Python source for %s: %s", file_path, exc)
        return []

    symbols: list[Symbol] = []
    _walk_node(tree, symbols, file_path, parent_class=None)

    logger.debug("Extracted %d symbols from %s", len(symbols), file_path)
    return symbols


def _walk_node(
    node: ast.AST,
    symbols: list[Symbol],
    file_path: str,
    parent_class: str | None,
) -> None:
    """Recursively walk AST nodes and collect symbols."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            sym = Symbol(
                name=child.name,
                type="class",
                line_start=child.lineno,
                line_end=child.end_lineno or child.lineno,
                file_path=file_path,
                docstring=ast.get_docstring(child) or "",
                decorators=[_decorator_name(d) for d in child.decorator_list],
            )
            symbols.append(sym)
            # Recurse into class body for methods
            _walk_node(child, symbols, file_path, parent_class=child.name)

        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sym_type = "method" if parent_class else (
                "async_function" if isinstance(child, ast.AsyncFunctionDef) else "function"
            )
            sym = Symbol(
                name=child.name,
                type=sym_type,
                line_start=child.lineno,
                line_end=child.end_lineno or child.lineno,
                file_path=file_path,
                docstring=ast.get_docstring(child) or "",
                decorators=[_decorator_name(d) for d in child.decorator_list],
                parent_class=parent_class,
            )
            symbols.append(sym)
            # Recurse for nested functions
            _walk_node(child, symbols, file_path, parent_class=parent_class)


def _decorator_name(node: ast.expr) -> str:
    """Extract decorator name as a string."""
    if isinstance(node, ast.Name):
        return node.id
    elif isinstance(node, ast.Attribute):
        return f"{_decorator_name(node.value)}.{node.attr}"
    elif isinstance(node, ast.Call):
        return _decorator_name(node.func)
    return "unknown"


def find_affected_symbols(
    symbols: list[Symbol],
    changed_lines: set[int],
) -> list[Symbol]:
    """Find symbols whose line range overlaps with changed lines.

    Parameters
    ----------
    symbols :
        All symbols extracted from a file.
    changed_lines :
        Set of line numbers that were modified in the diff.

    Returns
    -------
    list[Symbol]
        Symbols whose definition spans overlap with the changed lines.
    """
    affected = []
    for sym in symbols:
        sym_lines = set(range(sym.line_start, sym.line_end + 1))
        if sym_lines & changed_lines:
            affected.append(sym)
    return affected
