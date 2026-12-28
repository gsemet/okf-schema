## New Features
- `okf-schema validate`, `okfkb validate` and `okfreq validate` name four breaks of OKF 0.3 that passed silently: a root `index.md` whose frontmatter cannot be read (`W25`), a frontmatter line that is not exactly `---` (`W26`), an `index.md` with no section of links (`W27`, not reported by `okfreq`) and a `log.md` with no date heading (`W28`). Each warning says what to change, and the last line no longer calls such a bundle conformant. See the [validation codes](https://github.com/gsemet/okf-schema/blob/v0.23.0/docs/source/reference/validation-codes.md#w25-root-index-frontmatter-cannot-be-read).

## Enhancements
- `okfreq move` and `okfreq purge` say what they did not see or could not rewrite: a source or test folder outside the project that is not scanned, an ID written in another case when `markers.id_pattern` ignores case, and the link definitions to check by hand. The preview of a move also announces each `W008` that the move would add. See [how to move a requirement](https://github.com/gsemet/okf-schema/blob/v0.23.0/docs/source/reference/okfreq-cli.md#move-a-requirement).
- `okfreq move` computes again the path of link definitions in more places, such as a quote or a list item, and `okfreq purge` is faster on a large bundle and leaves no line that holds only a comma.
- `okfreq config-merge` and `okfreq import` refuse a wrong `wording` or `missing_markers` value before they write it, instead of leaving a configuration that the next command refuses.

## Bug Fixes
- A `.md` file that is not UTF-8, or a frontmatter date that does not exist such as `2026-13-45`, gives one `E1` that names the file and the fix, in place of a Python traceback. The other files are still handled, and the unreadable file is never rewritten. `okf-schema index`, `list`, `backlinks` and `okfkb search` name it, where they used to leave it out in silence, and `index` keeps its entry. See [`E1`](https://github.com/gsemet/okf-schema/blob/v0.23.0/docs/source/reference/validation-codes.md#e1-unparseable-frontmatter-or-unreadable-file).
- `okfreq retire` refuses before it changes anything when `tiers/log.md` is not UTF-8. It used to delete the requirement, then fail.
- A schema file or `config.yml` that is not UTF-8 gives a clear message in place of a traceback.
- `okfreq` says in one line that `config.yml` is missing and where it looked, in place of a Python traceback. An empty `scopes:` key and a temporary folder that cannot be removed no longer end in a traceback either.

## Breaking Changes
- `validate --strict` and `validate-md --strict` fail on the new warnings `W25` to `W28`. Follow the fix that each message gives, or run without `--strict` until the files are corrected.
- `okfreq validate` and `okfreq lint` counted an error as a warning when its path started with `W`, such as a marker error in `Web/tests/` or a bundle on drive `W:`. It is now an error with exit code 1. Correct the error that the message names.

## Documentation
- The tutorials of `okf-schema`, `okfkb` and `okfreq` each open with a short animated clip of the tool at work. See the [getting started tutorial](https://github.com/gsemet/okf-schema/blob/v0.23.0/docs/source/tutorials/getting-started.md).
