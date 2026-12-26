# Audit what the markers and links mean

`okfreq validate` shows that a marker exists and that a link resolves. These seven checks
ask whether they mean something: whether each marker is in the right place, each scenario
is tested, each parent is the right one, and each StRS is true, complete and readable.

## Rules for the whole audit

- The audit is **read-only**. Change no requirement, marker, test, configuration,
  lifecycle or approval while auditing. A fix comes afterwards, under the confirmation and
  approval rules of the `okfreq-gardening` skill.
- Every finding names four things: the **requirement** ID, the **evidence** (`file:line`),
  the **proposed change** and **who decides** (the owner of the requirement for its intent,
  its text once approved, an exemption or a new use case; the user for code, tests,
  markers and scope mappings).
- Report what you read. A check that you did not run, or ran on a part of the bundle only,
  is stated as such.
- Limits, patterns and extra rules come from the project's own guideline.

Report findings in one table per check:

| Requirement | Evidence (`file:line`) | Proposed change | Who decides |
| --- | --- | --- | --- |

## 1. Marker placement

**Compare** each marker with the code or the test beside it.

`okfreq trace . --json` gives the files of the markers, and the line of test and
acceptance markers only. It lists a file once for repeated markers. So search the marker
lines themselves and read each one with what follows it. Use the keywords of `markers` in
`config.yml` and the folders of the scopes; with the default keywords:

```console
grep -rnE "@implements_req|@tests_req|@accepts_req" <source_dirs> <test_dirs>
```

**Report**:

- a block of markers in a file header, away from the code that does the work;
- a comment that lists many IDs. okfreq links only the first ID after each keyword, so
  the others are linked to nothing;
- a companion file (a file that carries the markers of another file) whose IDs are
  attached to no test;
- one declaration (function, class, rule, test) that carries many unrelated IDs;
- a marker on a test that checks another requirement.

**Do not conclude** from a count: no number of IDs is a limit. The question is whether the
code or the test beside the marker does what the requirement says. A companion file that
the project's guideline allows is reported only when its IDs are attached to no test. The
same ID marked in several places is not a finding.

## 2. Tests against scenarios

**Compare**, for each SwRS, its GIVEN-WHEN-THEN scenarios (nominal, boundary, refusal)
with its marked tests, read side by side.

**Report**:

- the scenarios that no test checks;
- the real tests cited in the verification notes that carry no marker.

**Do not conclude** that a scenario is checked because a test carries a marker or a
`#S<n>` fragment: read the assertions. Do not conclude that it is unchecked before you
have searched the tests that carry no marker, and do not say that a test passes unless you
ran it.

## 3. Parent fit

**Compare** each SwRS with the use case of every StRS it derives from (`derives_from`;
`okfreq graph . --json` gives the reverse links).

**Report**:

- a SwRS that does not serve the use case it derives from, with the StRS that fits, or
  the lack of one;
- a shared rule derived by many StRS: the SwRS that rely on it should cite it with
  `depends_on`.

**Do not conclude** that a shared rule needs no parent: it still needs one valid parent.
Several parents are right when the requirement really serves each of them.

## 4. StRS consistency

**Compare** the text of each StRS with its SwRS and with the code: counts, settings, known
issues that are already fixed.

**Report** each contradiction with the evidence of both sides, and say which side looks
out of date. An `approved` StRS is **only reported**: its fix needs the owner.

**Do not conclude** that the code is right: the StRS states what the stakeholder wants, and
the difference may be a defect of the code.

## 5. Missing StRS

**Compare** the StRS in force (not `draft`, `deprecated` or `superseded`) with what the
product offers: commands, settings, documentation, release notes, groups of end-to-end
tests.

**Report**:

- the use cases that have no StRS;
- the umbrella StRS, each of which holds several use cases.

**Create none** without a decision. **Do not conclude** that each command or setting is a
use case of its own: several may serve one, and a draft StRS may already propose it.

## 6. Readability of StRS

**Compare** each StRS with what a reader who does not know the code can follow in one
reading. Count the words of the body, without the frontmatter and the generated Links
section.

**Report**:

- the longest StRS, each with its word count;
- a missing diagram, only where the project's guideline defines one.

**Do not conclude** that a long StRS is wrong. A limit comes from the project's guideline;
this skill sets none.

## 7. Large bundles

When the bundle is too large to read with its code and tests in one pass, run the whole
audit, read-only, **before any change**:

1. Split it into one part per scope.
2. Write one brief that every part shares, and give each part to a sub-agent. Without
   sub-agents, do the scopes one after the other with the same brief.
3. Each part returns one table per StRS of its scope.
4. Write one synthesis that merges the duplicates and orders the findings.

The reports are written outside `tiers/`, for example in the project's `dist/` folder.

The shared brief says:

- **Task**: run checks 1 to 6 of this file on one scope. Read-only: change no file of the
  project; write only your report.
- **Inputs**: the bundle root; the scope name with its `source_dirs` and `test_dirs`; this
  file; the bundle's guidelines and `config.yml`; where to write the report.
- **Output**: one table per StRS, covering the StRS and the SwRS that derive from it, with
  the columns requirement, check, evidence (`file:line`), proposed change and who
  decides. A StRS with no finding says so. A SwRS whose parent is in another scope goes in
  a table of that parent. Findings tied to no StRS (a marker block, a missing use case) go
  in one more table for the scope.
- **Limits**: what was not read or not checked.

The synthesis merges the findings that several parts report (a shared rule, one missing
use case seen from two scopes), checks across scopes what one part cannot see (checks 3
and 5), and puts first the contradictions and unchecked scenarios, then the traceability
and hierarchy findings, then readability.
