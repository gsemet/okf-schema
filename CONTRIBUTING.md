# Contributing to okf-schema

Thank you for your interest in contributing to `okf-schema`!

## Development Setup

1. **Clone the repository**:
   ```bash
   git clone https://github.com/gsemet/okf-schema.git
   cd okf-schema
   ```

2. **Install dependencies**:
   ```bash
   just dev
   ```
   This installs all runtime and development dependencies using `uv`, with the `diagrams` extra,
   and downloads Chromium (`playwright install chromium`): `okfreq` draws the use case diagrams
   of its reports in it, and the tests marked `chromium` need it.

3. **Verify your setup**:
   ```bash
   just preflight
   ```

## Development Workflow

### Running Tests

```bash
just test          # Run tests with coverage
just test-fast     # Run tests in parallel
```

### Code Quality

```bash
just style         # Auto-format code
just style-check   # Check formatting without modifying files
just lint          # Run linters
just typecheck     # Run type checkers
```

### Full Preflight

Before committing, always run:

```bash
just preflight
```

This runs the complete quality gate: formatting check, linting, requirements check,
release notes check, type checking, and tests with coverage.

## Demo clips

The tutorial of each tool shows one animated GIF: `okf-schema` (10 s), `okfkb` (15 s) and `okfreq`
(25 s, ending on the HTML report). The README does not show them.

- **When to rebuild:** when a command shown in a clip, or what it prints, changes.
- **How:** run `just demo-clips` in a checkout prepared with `just dev`, which installs Chromium and
  Pillow. To build one clip, run `uv run --no-sync python scripts/demo_clips/render.py okfkb`. On
  Windows, Git Bash must be installed: the typed lines run in it.
- **GNU sed:** the `okf-schema` and `okfreq` clips edit files with `sed -i`, in the form GNU sed
  reads (Linux, Git Bash). With the BSD `sed` of macOS their build stops on that line, and
  `tests/test_demo_clips.py` skips the two clips there.
- **Where:** `scripts/demo_clips/` holds one script per clip (hidden preparation, typed commands,
  expected exit codes, pauses, report pages) and `render.py`. The GIFs are in
  `docs/source/_static/demo/`, stored with Git LFS.
- **Real output:** the clips show what the checkout's commands print. The only change is that the
  path of the disposable folder is removed, and `/` separates the rest of that path.
- **Limits:** each clip stays within 2 seconds of its length and weighs at most 3,000,000 bytes.
  The build stops, leaving the existing GIF, when a limit, an exit code or a path check fails.
- **Review:** neither `just preflight` nor CI rebuilds the clips. Watch them before committing.

## Coding Standards

- **Python version**: 3.12+
- **Line length**: 100 characters
- **Formatter**: `ruff`
- **Type checker**: `ty` (primary), `mypy` (secondary)
- **Test framework**: `pytest` with `pytest-cov`
- **Minimum coverage**: 95%

## Pull Request Process

1. Ensure `just preflight` passes locally.
2. Write tests for new functionality.
3. Follow the [product maintenance contract](.github/guidelines/product-maintenance.guidelines.md):
   update affected human docs, standalone skills, scaffold guidance, requirements,
   concrete examples and verification together. Record evidence in the
   [feature map](docs/source/explanation/project-feature-coverage.md).
4. Submit your PR with a clear description.

## How to Release

Releases start with a committed version change, not a manually created tag.
The package version lives in `pyproject.toml` (`[project] version`); the root `okf-schema`
entry of `uv.lock` must match it.

1. Fetch release tags and commit the changes to include in the release:

	```bash
	git fetch origin --tags
	```

2. Calculate the next version with Python Commitizen:

	```bash
	just bump-version
	```

	`feat:` commits produce a minor bump. A `!` before the colon or a
	`BREAKING CHANGE:` footer produces a major bump, including before version 1.0.
	Fixes, documentation, maintenance, other changes, and an empty release range produce
	a patch bump. Classification uses committed history since the baseline release tag;
	uncommitted feature changes do not count. The baseline is the newer of the current
	manifest version and the latest reachable stable release tag.

	To choose a version instead:

	```bash
	just version 1.2.3
	```

	Both commands update `pyproject.toml` and `uv.lock` and create a signed-off commit
	with subject `chore: version X.Y.Z`, using `git commit -s`. Neither creates a local tag.
	Only these two files are committed; unrelated staged work stays staged.
	Commit or stash existing edits to either version file before running the command.
	Explicit versions must be stable `X.Y.Z`, newer than the baseline, and not already tagged.

	Neither command touches the `Tool version` row in the header table of the three
	specifications (`docs/spec/okf-schema.md`, `okf-kb.md` and `okf-rec.md`), and
	`tests/test_public_specs.py` fails while it differs from the project version. Set the
	row to `X.Y.Z` in each file and commit them after the version commit, with the notes
	of the next step.

	On Windows, run the commands with Python 3.12 (`uv run --python 3.12 ...`, and
	`uv sync --python 3.12 --all-groups` for the checks): with another default interpreter,
	uv may find no wheel for `pyyaml` or `librt`, try to build them and fail for lack of a
	C++ compiler.

3. Write the release notes in the same pull request. Create
	`docs/releases-notes/YYYY-MM-DD-vX.Y.Z/release-notes.md`, where the date is the day you
	prepare the pull request and `X.Y.Z` is the new version. Write for users, from the
	commits since the previous release, using only the `##` headings `New Features`,
	`Enhancements`, `Bug Fixes`, `Breaking Changes`, `Examples`, `Documentation` and
	`Maintenance`, with flat `- ` bullets and links as inline HTTPS Markdown links
	(`Maintenance` stands alone). The
	[release process guideline](.github/guidelines/release-process.guidelines.md) gives the
	rules. Commit the file after the version commit.

4. Validate the pull request, then open it with the same notes in its description and
	merge it into `main`:

	```bash
	just preflight
	git show --stat HEAD
	```

	`just preflight` runs `just release-notes-check`, which fails when the version in
	`pyproject.toml` has no valid notes file, so a version without its notes never reaches
	the tag. When you change the file during review, update the description to match. Your
	merge is the act that publishes: after it, everything is automatic.

5. A merge into `main` also publishes the plain requirements report at
	<https://gsemet.github.io/okf-schema/> (the `publish-requirements-site` job, once the Linux
	`preflight` job is green), and updates the report in the `latest` documentation. Both
	can show requirements that are not in a released version yet. The job needs GitHub Pages
	set to the source "GitHub Actions" in the repository settings.

6. After the Linux and Windows CI jobs pass on `main`, the tagging job checks whether the
	pushed version changed and whether `vX.Y.Z` exists remotely. It verifies matching
	lockfile versions and an increasing version, then tags the exact tested commit. Ordinary
	pushes and existing tags are left unchanged. It never commits files back to `main`. The
	macOS job may fail and the tagging job does not wait for it, so it never holds a
	release.

7. CI starts **Release** (`publish.yml`) explicitly with that tag. A tag pushed by
	`GITHUB_TOKEN` does not trigger another push workflow, so this step is required. The
	release job verifies the tag, manifest, and default-branch ancestry, then prepares the
	reviewed notes committed at the tag with `scripts/release_notes.py --prepare`. A tag
	without valid notes stops the run before anything is built or published. It then builds
	the package, publishes to PyPI, and creates the GitHub release with the distributions
	and the reviewed notes as its text.

	CI starts the workflow with `gh workflow run publish.yml -f tag=vX.Y.Z` (the tagging
	job has `actions: write`) rather than calling it as a reusable workflow, because PyPI
	Trusted Publishing is bound to the `publish.yml` workflow file and does not support
	reusable workflows.

### GitHub Configuration

Create a GitHub environment named `pypi`, allowing releases from the default branch
and `v*` tags, and register `publish.yml` with environment `pypi` as the PyPI Trusted
Publisher of `okf-schema`. The workflow's normal `GITHUB_TOKEN` is used for tags and
GitHub releases; the release needs no other secret.
Repository rules must permit the CI token to create version tags. Environment approval
rules, when configured, pause publication after tagging. All committed dependency settings
and GitHub jobs use the public PyPI registry; corporate proxy and CA settings belong
only in the developer's local environment, never in workflow files or lockfile URLs.

### Recovery and Release Notes

The release notes are the committed file `docs/releases-notes/YYYY-MM-DD-vX.Y.Z/release-notes.md`;
recovery goes through the same file. If tagging succeeded but publication failed, rerun
the failed release job, or dispatch **Release** from `main` with the existing tag:

```bash
gh workflow run publish.yml --ref main -f tag=vX.Y.Z
```

Either way the workflow reads the notes committed at the tag. Do not move the tag or bump
again just to retry. PyPI publication skips already uploaded files, allowing a retry to
finish the GitHub release. Manual pushes of valid `vX.Y.Z` tags also run this workflow.

A tag older than this process has no notes file and is refused before publication.
Check a version's notes locally with `just release-notes-check`, or
`uv run python scripts/release_notes.py --prepare vX.Y.Z --output release-notes.md` to
see the exact text that the GitHub release receives.

## Evaluation

`okf-schema` includes an automated skill evaluation campaign in `skills-evals/` that validates the tool against a suite of fixture bundles. These evals verify that the validator correctly identifies conformant bundles, catches structural errors (E1–E6), reports warnings (W1–W7), and handles JSONSchema validation with both JSON and YAML schema databases.

| Eval | Description |
|------|-------------|
| `validate-conformant-bundle` | Validates a fully conformant OKF bundle (0 errors, 0 warnings) |
| `validate-non-conformant-bundle` | Validates a bundle with known errors (E1–E3) and warnings (W1–W7) |
| `create-okf-bundle` | Creates a new OKF bundle from scratch and validates it |
| `validate-with-schema-database` | Tests JSONSchema validation with `--schema-db` |
| `validate-with-yaml-schema-database` | Tests YAML schema file support in schema DB |

Run the eval campaign by asking in Copilot Chat `Execute instructions in skills-evals/eval.prompt.md`, or via Copilot-CLI:

```bash
# Trigger eval via Copilot-CLI
just copilot-cli-eval-okf-schema
# Open eval review in browser
just eval-view-okf-schema
```

The eval system supports A/B comparison (`with_skill` vs `without_skill`) across iteration directories. Results are rendered as an interactive HTML dashboard.

**Latest eval result:** [iteration-30.06.26-22.06](https://htmlpreview.github.io/?https://github.com/gsemet/okf-schema/blob/master/skills-evals/results/iteration-30.06.26-22.06/eval-result.html) — [skeptical review](skills-evals/results/iteration-30.06.26-22.06/skeptical-review.md)

## Reporting Issues

Please use [GitHub Issues](https://github.com/gsemet/okf-schema/issues) to report
bugs or request features.
