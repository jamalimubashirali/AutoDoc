"""Tests for AST-based Python symbol extraction."""

from autodoc.parser.symbol_extractor import (
    extract_python_symbols,
    find_affected_symbols,
)


SAMPLE_PYTHON = '''\
"""Module docstring."""

import os


class AuthService:
    """Handles authentication."""

    def login(self, username: str, password: str) -> str:
        """Authenticate a user and return a token."""
        return self._generate_token(username)

    def _generate_token(self, username: str) -> str:
        return f"token-{username}"

    async def refresh_token(self, token: str) -> str:
        """Refresh an expired token."""
        return f"refreshed-{token}"


def standalone_function(x: int) -> int:
    """A top-level function."""
    return x * 2


@property
def decorated_prop():
    return 42
'''


class TestExtractPythonSymbols:
    """Tests for extract_python_symbols."""

    def test_finds_class(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        classes = [s for s in symbols if s.type == "class"]
        assert len(classes) == 1
        assert classes[0].name == "AuthService"

    def test_finds_methods(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        methods = [s for s in symbols if s.type == "method"]
        assert len(methods) >= 2
        names = {m.name for m in methods}
        assert "login" in names
        assert "_generate_token" in names

    def test_finds_standalone_function(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        functions = [s for s in symbols if s.type == "function"]
        assert any(f.name == "standalone_function" for f in functions)

    def test_extracts_docstrings(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        login = next(s for s in symbols if s.name == "login")
        assert "Authenticate" in login.docstring

    def test_qualified_name_for_methods(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        login = next(s for s in symbols if s.name == "login")
        assert login.qualified_name == "AuthService.login"

    def test_file_path_stored(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "src/auth.py")
        assert all(s.file_path == "src/auth.py" for s in symbols)

    def test_invalid_syntax_returns_empty(self):
        symbols = extract_python_symbols("def broken(:", "bad.py")
        assert symbols == []

    def test_empty_source_returns_empty(self):
        symbols = extract_python_symbols("", "empty.py")
        assert symbols == []


class TestFindAffectedSymbols:
    """Tests for find_affected_symbols."""

    def test_finds_affected_by_line_range(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        # Find the login method's actual line range
        login_sym = next((s for s in symbols if s.name == "login"), None)
        assert login_sym is not None, "login symbol not found"
        # Use lines from the login method
        changed = set(range(login_sym.line_start, login_sym.line_end + 1))
        affected = find_affected_symbols(symbols, changed)
        names = {s.name for s in affected}
        assert "login" in names

    def test_no_overlap_returns_empty(self):
        symbols = extract_python_symbols(SAMPLE_PYTHON, "auth.py")
        affected = find_affected_symbols(symbols, {1, 2, 3})
        # Lines 1-3 are module docstring and imports — no symbols
        assert len(affected) == 0
