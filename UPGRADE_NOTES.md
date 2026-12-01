# Portfolio upgrade notes

## Changes

- Rebuilt `README.md` into a consistent GitHub profile layout while retaining the existing animated profile GIF.
- Removed the literal Git merge-conflict markers that were visible on the GitHub page.
- Replaced unsupported `Hacker Rank 999`, `Level 999`, and permanent `Online` claims with project, technology, and contact information.
- Corrected the binary signature so it spells `LUIZ` (`01001100 01010101 01001001 01011010`).
- Added `scripts/validate_readme.py`, a dependency-free check for merge-conflict markers and missing local README references.
- Preserved the original GIF and all 19 PNG files included in the uploaded archive.

## Scope note

The uploaded archive contains a GitHub profile README and media assets only. It does not contain HTML, CSS, JavaScript, or application source for a separate portfolio website, so this upgrade improves the GitHub profile project rather than an absent web application.

## Validation

Run from the repository root:

```bash
python scripts/validate_readme.py
```

The validator checks local references and merge-conflict markers. It does not verify external website uptime or badge-provider availability.
