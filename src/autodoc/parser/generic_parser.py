"""Regex-based symbol extraction for non-Python languages (Java, TypeScript, etc.).

This provides a lightweight alternative to full AST parsing for repositories
that use languages other than Python.
"""

from __future__ import annotations

import logging
import re
from autodoc.parser.symbol_extractor import Symbol

logger = logging.getLogger(__name__)

# ── Regex Patterns ─────────────────────────────────────

# Java: Matches classes and methods
JAVA_CLASS_RE = re.compile(r"(?:public|protected|private|static|\s) +class +([A-Za-z0-9_]+)")
JAVA_METHOD_RE = re.compile(
    r"(?:public|protected|private|static|\s) +[\w<>\[\], ]+ +([A-Za-z0-9_]+) *\([^)]*\) *\{"
)

# TypeScript / JavaScript: Matches exported classes and functions
TS_CLASS_RE = re.compile(r"export +class +([A-Za-z0-9_]+)")
TS_FUNC_RE = re.compile(r"export +(?:async +)?function +([A-Za-z0-9_]+)")
TS_ARROW_RE = re.compile(r"export +const +([A-Za-z0-9_]+) *= *(?:async +)?\([^)]*\) *=>")

def extract_generic_symbols(source: str, file_path: str) -> list[Symbol]:
    """Extract symbols using regex patterns based on file extension.

    Parameters
    ----------
    source : str
        Source code content.
    file_path : str
        Path to the file (used to determine language).

    Returns
    -------
    list[Symbol]
        Extracted symbols (classes, functions, methods).
    """
    ext = file_path.lower().split(".")[-1]
    lines = source.splitlines()
    symbols: list[Symbol] = []

    if ext == "java":
        symbols.extend(_find_matches(source, lines, JAVA_CLASS_RE, "class", file_path))
        symbols.extend(_find_matches(source, lines, JAVA_METHOD_RE, "method", file_path))
    elif ext in ["ts", "tsx", "js", "jsx"]:
        symbols.extend(_find_matches(source, lines, TS_CLASS_RE, "class", file_path))
        symbols.extend(_find_matches(source, lines, TS_FUNC_RE, "function", file_path))
        symbols.extend(_find_matches(source, lines, TS_ARROW_RE, "function", file_path))

    return symbols

def _find_matches(
    source: str, 
    lines: list[str], 
    pattern: re.Pattern, 
    sym_type: str, 
    file_path: str
) -> list[Symbol]:
    """Find all regex matches and map them to line numbers."""
    symbols = []
    for match in pattern.finditer(source):
        name = match.group(1)
        # Find the line number of this match
        start_char = match.start()
        line_no = source[:start_char].count("\n") + 1
        
        # Heuristic for line_end: look for the closing brace or next symbol?
        # For now, we'll just use a small range or the line itself for simple mapping.
        line_end = line_no # Regex matches are usually single lines
        
        symbols.append(Symbol(
            name=name,
            type=sym_type,
            line_start=line_no,
            line_end=line_end,
            file_path=file_path,
            docstring="", # Regex doesn't easily collect docstrings across languages
        ))
    return symbols
