"""GitHub diff fetching and unified diff parsing.

Fetches the comparison between two commits via the GitHub Compare API and
parses the unified diff format into structured ``DiffFile`` / ``DiffHunk``
objects that downstream nodes use to understand *what* changed.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import httpx

logger = logging.getLogger(__name__)

# Regex for unified diff hunk header: @@ -old_start,old_count +new_start,new_count @@
HUNK_HEADER_RE = re.compile(
    r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@"
)


# ── Data models ─────────────────────────────────────────
@dataclass
class DiffHunk:
    """A single hunk within a diff file."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    lines: list[str] = field(default_factory=list)

    @property
    def added_lines(self) -> list[str]:
        return [l[1:] for l in self.lines if l.startswith("+")]

    @property
    def removed_lines(self) -> list[str]:
        return [l[1:] for l in self.lines if l.startswith("-")]


@dataclass
class DiffFile:
    """Parsed diff for a single file."""

    path: str
    status: str  # "added", "modified", "removed", "renamed"
    hunks: list[DiffHunk] = field(default_factory=list)
    old_path: str | None = None  # For renames

    @property
    def is_documentation(self) -> bool:
        """Check if this file looks like a documentation file."""
        doc_extensions = {".md", ".rst", ".txt", ".adoc", ".mdx"}
        doc_paths = {"docs/", "doc/", "wiki/"}
        lower = self.path.lower()
        return (
            any(lower.endswith(ext) for ext in doc_extensions)
            or any(lower.startswith(p) for p in doc_paths)
            or lower in {"readme.md", "changelog.md", "contributing.md"}
        )

    @property
    def is_source_code(self) -> bool:
        """Check if this file is source code."""
        code_extensions = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs"}
        return any(self.path.lower().endswith(ext) for ext in code_extensions)


# ── GitHub Compare API ──────────────────────────────────
async def fetch_diff(
    repo: str,
    base: str,
    head: str,
    token: str,
) -> list[DiffFile]:
    """Fetch and parse the diff between two commits via GitHub Compare API.

    Parameters
    ----------
    repo : str
        Repository in ``owner/repo`` format.
    base : str
        Base commit SHA.
    head : str
        Head commit SHA.
    token : str
        GitHub Personal Access Token.

    Returns
    -------
    list[DiffFile]
        Parsed diff files with hunks.
    """
    url = f"https://api.github.com/repos/{repo}/compare/{base}...{head}"
    headers = {
        "Accept": "application/vnd.github.v3.diff",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        raw_diff = response.text

    logger.info("Fetched diff for %s (%s...%s) — %d bytes", repo, base[:7], head[:7], len(raw_diff))
    return parse_unified_diff(raw_diff)


# ── Unified diff parser ────────────────────────────────
def parse_unified_diff(diff_text: str) -> list[DiffFile]:
    """Parse a unified diff string into structured DiffFile objects.

    Handles the standard unified diff format:
    ``diff --git a/path b/path``
    ``--- a/path``
    ``+++ b/path``
    ``@@ -start,count +start,count @@``
    """
    files: list[DiffFile] = []
    current_file: DiffFile | None = None
    current_hunk: DiffHunk | None = None

    for line in diff_text.split("\n"):
        # ── New file header ─────────────────────────────
        if line.startswith("diff --git"):
            # Save previous file
            if current_file is not None:
                if current_hunk is not None:
                    current_file.hunks.append(current_hunk)
                files.append(current_file)

            # Extract path: diff --git a/path b/path
            parts = line.split(" b/", 1)
            path = parts[1] if len(parts) > 1 else ""
            current_file = DiffFile(path=path, status="modified")
            current_hunk = None
            continue

        if current_file is None:
            continue

        # ── Detect file status ──────────────────────────
        if line.startswith("new file"):
            current_file.status = "added"
        elif line.startswith("deleted file"):
            current_file.status = "removed"
        elif line.startswith("rename from"):
            current_file.status = "renamed"
            current_file.old_path = line.split("rename from ", 1)[1].strip()

        # ── Hunk header ─────────────────────────────────
        elif (m := HUNK_HEADER_RE.match(line)):
            if current_hunk is not None:
                current_file.hunks.append(current_hunk)
            current_hunk = DiffHunk(
                old_start=int(m.group(1)),
                old_count=int(m.group(2) or 1),
                new_start=int(m.group(3)),
                new_count=int(m.group(4) or 1),
            )

        # ── Diff content lines ──────────────────────────
        elif current_hunk is not None and line and line[0] in ("+", "-", " "):
            current_hunk.lines.append(line)

    # Save last file
    if current_file is not None:
        if current_hunk is not None:
            current_file.hunks.append(current_hunk)
        files.append(current_file)

    logger.info("Parsed %d files from diff", len(files))
    return files
