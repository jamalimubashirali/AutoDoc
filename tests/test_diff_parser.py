"""Tests for unified diff parsing."""

from autodoc.parser.diff_parser import parse_unified_diff, DiffFile, DiffHunk


SAMPLE_DIFF = """\
diff --git a/src/auth.py b/src/auth.py
index abc1234..def5678 100644
--- a/src/auth.py
+++ b/src/auth.py
@@ -10,7 +10,8 @@ class AuthService:
     def login(self, username, password):
-        token = self._generate_token(username)
+        if not self._validate_credentials(username, password):
+            raise AuthError("Invalid credentials")
+        token = self._generate_jwt(username)
         return token

diff --git a/README.md b/README.md
new file mode 100644
--- /dev/null
+++ b/README.md
@@ -0,0 +1,5 @@
+# My Project
+
+This is the README.
+
+## Getting Started

diff --git a/old_module.py b/old_module.py
deleted file mode 100644
--- a/old_module.py
+++ /dev/null
@@ -1,3 +0,0 @@
-def deprecated_function():
-    pass
-
"""


class TestParseUnifiedDiff:
    """Tests for parse_unified_diff."""

    def test_parses_multiple_files(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        assert len(files) == 3

    def test_file_paths_extracted(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        paths = [f.path for f in files]
        assert "src/auth.py" in paths
        assert "README.md" in paths
        assert "old_module.py" in paths

    def test_file_status_detected(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        status_map = {f.path: f.status for f in files}
        assert status_map["src/auth.py"] == "modified"
        assert status_map["README.md"] == "added"
        assert status_map["old_module.py"] == "removed"

    def test_hunks_parsed(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        auth_file = next(f for f in files if f.path == "src/auth.py")
        assert len(auth_file.hunks) == 1
        assert auth_file.hunks[0].old_start == 10

    def test_added_removed_lines(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        auth_file = next(f for f in files if f.path == "src/auth.py")
        hunk = auth_file.hunks[0]
        assert len(hunk.added_lines) >= 2
        assert len(hunk.removed_lines) >= 1

    def test_is_documentation_property(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        readme = next(f for f in files if f.path == "README.md")
        auth = next(f for f in files if f.path == "src/auth.py")
        assert readme.is_documentation is True
        assert auth.is_documentation is False

    def test_is_source_code_property(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        auth = next(f for f in files if f.path == "src/auth.py")
        assert auth.is_source_code is True

    def test_empty_diff_returns_empty_list(self):
        assert parse_unified_diff("") == []
