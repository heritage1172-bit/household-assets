"""Regression tests for renamed database tables."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
STALE_TABLE_PATTERNS = [
    re.compile(r"\b(?:FROM|UPDATE|INTO|JOIN|DELETE\s+FROM)\s+`?investment_records`?\b", re.IGNORECASE),
    re.compile(r"\.to_sql\(\s*['\"]investment_records['\"]"),
]
EXCLUDED_PARTS = {".git", "__pycache__", ".pytest_cache", "tests", "docs"}


def test_executable_code_does_not_reference_removed_investment_records_table():
    offenders = []
    for path in ROOT.rglob("*.py"):
        if EXCLUDED_PARTS.intersection(path.relative_to(ROOT).parts):
            continue
        text = path.read_text(encoding="utf-8")
        for line_number, line in enumerate(text.splitlines(), start=1):
            if any(pattern.search(line) for pattern in STALE_TABLE_PATTERNS):
                offenders.append(f"{path.relative_to(ROOT)}:{line_number}: {line.strip()}")

    assert offenders == []
