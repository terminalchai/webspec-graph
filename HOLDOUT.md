# Held-out test of pull request review

Written and committed **before** any pull request in the test population was listed or read.
The commit history of this file shows what was fixed in advance.

## Amendment, 2026-11-30, after the first run was stopped

The first run flagged nothing for the pull requests it reached. The cause was in the graph loader, not in the rules:
Webref's `links` extracts from before August 2024 are a single map, and the loader only read the newer
`rawlinks` and `autolinks` groups. The run was stopped, the loader was fixed (`graph.parse`), cached results were
discarded and the test was run again from the start. The extraction rules, population, measurement and pass mark
below are unchanged. Partial output from the broken run (all zero) had been seen.

## Result

**Pass**, by the mark set below, on the smallest sample it allowed. Run on 2026-11-30; full data in
`holdout_results.json`. 19 pull requests matched the search; 13 had two or more linked specification repositories.

| Group | Pull requests | Expected found | Flagged (total, median) | Baseline found |
| --- | ---: | --- | --- | --- |
| **Removed rule (the test group)** | 5 | **10 of 15 (67%)** | 30, median 5 | 3 of 15 |
| Enclosing rule | 7 | 1 of 15 | 33, median 0 | 2 of 15 |
| Nothing matched | 1 | 0 of 2 | 0 | 0 of 2 |
| All | 13 | 11 of 32 (34%) | 63, median 1 | 5 of 32 |

What this means:

* When a pull request removes, renames or edits a definition's line, the tool did far better than the baseline. 10 of the 30
  repositories it flagged were linked follow-ups.
* The enclosing guess did worse than the baseline. It was removed from the tool after this test: such pull requests
  now get no list, only the nearby definitions.
* Across all 13 pull requests the tool found about a third of the linked work. Changes that add new things have no
  existing dependency to follow.
* Five pull requests is a small sample. "Linked in the description" is an imperfect record of follow-up work.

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
