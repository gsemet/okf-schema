# Requirements report

Generated: 2026-09-01T00:00:00+00:00

## Summary

- Requirements: 4 (3 coverage targets)
- SwRS source coverage: 66.67% (2/3)
- SwRS test-link coverage: 66.67% (2/3)
- StRS test coverage: 0.0% (0/1)
- StRS paths: tested 1/1, accepted 1/1
- Combined traceability: 66.67% (2/3)

## By scope

| Scope | Title | Description | Requirements | Source | Tests | Combined |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Core | Report export | Selecting rows and writing them as a *CSV* report for offline review. | 3 | 66.67% | 66.67% | 66.67% |

## Standards followed

### Report export

Follows [RFC 4180](https://www.rfc-editor.org/rfc/rfc4180) October 2005: 1 known deviation

- SwRS-CORE-001 The export writes CSV output: RFC 4180, section 2: records end with LF, where the standard asks for CRLF.

## By stakeholder requirement

| Scope | Tier | ID | Name | Tests | Tested | Accepted |
| --- | --- | --- | --- | --- | --- | --- |
| Core | StRS | StRS-CORE-001 | A user exports a report | ❌ missing | 1/1 ✅ | 1/1 ✅ |

*Note: current configuration is that an StRS is considered as covered when it is linked to at least one SwRS, every linked SwRS is test-covered (every declared transition has a test marker with its fragment, or at least one test marker when none is declared) or carries its own justified annotation exemption, and the StRS is accepted: every declared main path has an acceptance marker with its fragment, or at least one fragmentless acceptance marker when no path is declared; a justified whole-StRS acceptance waiver replaces acceptance without counting as acceptance. The separate tested counter follows the test markers of the StRS paths and does not change its coverage status.*

## By software requirement

| Scope | Tier | ID | Name | Source | Tests | Missing transitions |
| --- | --- | --- | --- | --- | --- | --- |
| Core | SwRS | SwRS-CORE-001 | The export writes CSV output | ✅ covered | ✅ covered | — |
| Core | SwRS | SwRS-CORE-002 | The Rust export formats CSV rows | ✅ covered | ✅ covered | — |
| Core | SwRS | SwRS-CORE-003 | The export writes TSV output | ❌ missing | ❌ missing | S1, S2 |
