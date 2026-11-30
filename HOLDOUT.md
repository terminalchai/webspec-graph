# Held-out test of pull request review

Written and committed **before** any pull request in the test population was listed or read.
The commit history of this file shows what was fixed in advance.

## Amendment, 2026-11-30, after the first run was stopped

The first run flagged nothing for the pull requests it reached. The cause was in the graph loader, not in the rules:
Webref's `links` extracts from before August 2024 are a single map, and the loader only read the newer
`rawlinks` and `autolinks` groups. The run was stopped, the loader was fixed (`graph.parse`), cached results were
discarded and the test was run again from the start. The extraction rules, population, measurement and pass mark
below are unchanged. Partial output from the broken run (all zero) had been seen.

## Question

Given only a specification pull request, can the tool work out which definitions it changes and name the other
specifications that need follow-up work?

## Frozen extraction rules (`review.py`)

Developed on the four cases in `cases.json`, which are not part of this test.

1. Read only specification sources in the diff: files ending `.bs` or `.src.html`, and HTML's `source`.
2. **Removed rule.** Take every `<dfn` that starts on a removed or replaced line of the old file.
3. **Enclosing rule**, used only if the removed rule matches nothing: for every changed or inserted position, take the
   nearest `<dfn` at or before it, at most 80 lines back.
4. Match a source definition to the graph by `id`; otherwise by its first linking text (`lt`, else its content),
   only if exactly one definition in that specification has that text.
5. Flag every other specification that links to a matched definition.

On those four development cases the rules find 18 of 21 expected specifications and flag 27. That figure is not
evidence of how they do on new changes; this test is.

## Frozen test population

* Merged pull requests, 2022-01-01 to 2024-07-31, in the 18 WHATWG repositories listed in `find_cases.py`.
* Description links pull requests or issues in at least two other specification repositories
  (same exclusion list as `find_cases.py`).
* At least two of those repositories belong to a specification listed in the Webref snapshot used.
* Excluded because they were read while building the rules: whatwg/html#9546 and whatwg/html#10528.
* No manual filtering. Pull requests that match nothing count as finding nothing.

## Frozen measurement

* Snapshot: the last Webref commit before the pull request was opened.
* Expected: the linked specification repositories. Found and flagged are counted per repository.
* Baseline: flag the same number of repositories, taking those whose specifications link most often to the changed
  specification as a whole.

## Frozen pass mark

Judged on pull requests where the **removed rule** matched at least one definition, which is the case the tool is for:

* at least 5 such pull requests, otherwise the result is inconclusive;
* at least 50% of expected repositories found;
* median flagged repositories per pull request no higher than 10;
* more expected repositories found than the baseline.

Results for all pull requests, including the others, are reported either way.
