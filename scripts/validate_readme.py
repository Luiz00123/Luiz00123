#!/usr/bin/env python3
"""Validate the GitHub profile README and its local asset references."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
CONFLICT_MARKERS = re.compile(r"^(?:<<<<<<< |=======$|>>>>>>> )", re.MULTILINE)
HTML_ATTR = re.compile(r"(?:src|href)=[\"']([^\"']+)[\"']", re.IGNORECASE)
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")


def is_external(reference: str) -> bool:
    value = reference.strip().strip("<>")
    return (not value or value.startswith(("#", "//", "data:"))
            or urlsplit(value).scheme in {"http", "https", "mailto", "tel"})


def main() -> int:
    if not README.is_file():
        print("FAIL: README.md is missing", file=sys.stderr)
        return 1
    content = README.read_text(encoding="utf-8")
    errors: list[str] = []
    if CONFLICT_MARKERS.search(content):
        errors.append("unresolved Git merge-conflict markers found")

    refs = HTML_ATTR.findall(content) + MARKDOWN_LINK.findall(content)
    local_refs = [ref for ref in refs if not is_external(ref)]
    for reference in local_refs:
        value = reference.strip().strip("<>").split("#", 1)[0].split("?", 1)[0]
        target = (ROOT / value).resolve()
        if not target.is_relative_to(ROOT.resolve()) or not target.exists():
            errors.append(f"missing or unsafe local reference: {reference}")

    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print("PASS: README.md exists")
    print("PASS: no unresolved merge-conflict markers")
    print(f"PASS: {len(local_refs)} local reference(s) verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
