---
name: Release Process Guideline 1.0
description: Guidelines for writing and reviewing the release notes in the version pull request
metadata:
  owner: Gaetan Semet <gaetan.semet@ampere.cars>
  guideline-id: 4a602b04-15c2-40df-9f77-eabe7bdf02bd
  keywords: [release, release-notes, version, pull-request, publication]
---

# Release Process Guideline

Release notes are written and reviewed in the version pull request. Merging that pull
request publishes the release. For the commands, follow "How to Release" in
[`CONTRIBUTING.md`](../../CONTRIBUTING.md); this guideline does not repeat them.

## Rules

1. Put the notes of version `X.Y.Z` in
   `docs/releases-notes/YYYY-MM-DD-vX.Y.Z/release-notes.md`, with one dated folder per
   version. The date is the day the version pull request is prepared.
2. Use only the `##` headings `New Features`, `Enhancements`, `Bug Fixes`,
   `Breaking Changes`, `Examples`, `Documentation` and `Maintenance`, with flat `- `
   bullets. Leave out empty sections, never repeat a section or a bullet, keep
   `Maintenance` alone, and write links as inline HTTPS Markdown links.
   `scripts/release_notes.py --check` enforces this, and `just preflight` runs it.
3. Write for users, from the commits since the previous release: what they gain, what
   breaks and what to do about it. Leave out CI, release automation, tests and
   contributor or agent guidance.
4. Put the same notes in the version pull request's description as in the file. Update
   the description whenever the file changes in review. No automatic check compares them.
5. Merge only after the user agrees: the merge starts the tag, the build, the PyPI
   publication and the GitHub release, whose text is the committed file. No session
   merges or publishes for the user.
