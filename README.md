# WebSpec Graph

[![tests](https://github.com/terminalchai/webspec-graph/actions/workflows/test.yml/badge.svg)](https://github.com/terminalchai/webspec-graph/actions/workflows/test.yml)

Paste a web specification pull request and see which other specifications to check, with the reason for each.

**Demo video (2 min):** https://youtu.be/VGd56Uy3nVE · **Zero-install preview:** https://terminalchai.github.io/webspec-graph/demo/

![The explorer reviewing Fetch pull request 1823: the definition it renames and the specifications to check](docs/review.png)

## Use case

Web standards are written as hundreds of separate documents that call into each other. When an editor changes one definition in DOM, algorithms in HTML, Fullscreen or WebDriver may need to change too.

The basic links are already public. [W3C Webref](https://github.com/w3c/webref) publishes them as `backrefs` data, and [Webdex](https://dontcallmedom.github.io/webdex/) shows, term by term, which specifications link to it. WebSpec Graph starts where those stop: it answers for a whole change, ranks what to check, shows the chain of algorithms behind each answer and names the API members involved.

WebSpec Graph is for specification editors, browser engineers reviewing a spec change, and test reviewers. You give it a pull request, or name a definition. It returns the specifications to review, the API members that reach the changed definitions, and the chain of algorithms behind each answer. Every hop is a URL you can open.

The relationships that matter:

- an algorithm **uses** a definition (it links to it from its steps)
- a specification **links to** a definition in another specification
- an API member is **specified by** a definition
- an interface **extends** another through inheritance or a mixin

## How it uses Relate

- **Mode:** single file, embedded in Python (`relate-db` 1.4.0).
- **Why this mode:** the whole graph is one 43 MB file that ships in this repository. A judge can query it offline with no database server, no keys and no download.
- **What the graph models:** the 775 specifications listed in one pinned [W3C Webref](https://github.com/w3c/webref) commit. 568 of them contribute definitions.

| Nodes | Count | Relationships | Count |
| --- | ---: | --- | ---: |
| `Dfn` (definitions and algorithms) | 54,703 | `USES` (algorithm to definition) | 61,401 |
| `Member` (API operations and attributes) | 7,127 | `DEFINED_IN` | 55,874 |
| `IDL` (interfaces and mixins) | 1,270 | `LINKS_TO` (spec to definition) | 30,929 |
| `Spec` | 775 | `ON` (member to interface) | 7,127 |
| `Realm` (browser globals) | 18 | `SPECIFIED_BY` (member to definition) | 6,677 |
| | | `EXTENDS` (inheritance, mixins) | 908 |

Three Cypher queries answer the core question from the same file:

```cypher
// 1. Which other specifications link to this definition?
MATCH (s:Spec)-[:LINKS_TO]->(:Dfn {href:$h}) RETURN s.name

// 2. Which algorithms depend on it, across specifications, and how far away?
MATCH p=(d:Dfn {href:$h})<-[:USES*1..3]-(a:Dfn) RETURN a.spec, a.href, min(length(p)) AS hops

// 3. Which API members reach it?
MATCH p=(d:Dfn {href:$h})<-[:USES*0..3]-(a:Dfn)<-[:SPECIFIED_BY]-(m:Member)-[:ON]->(i:IDL)
RETURN i.name, m.name, min(length(p)) - 2 AS hops
```

The first question is the one Webref's `backrefs` and Webdex already answer; for DOM's removing steps both list Fullscreen and HTML, the same as this graph's direct links. The second and third follow one algorithm into another and join the result to API members, which we have not seen either of them do.

## Setup and run

Requires Python 3.9 or later. Developed on Windows 11. The test workflow runs the same commands on Windows, Linux and macOS.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python webspec.py impact dom#concept-node-remove-ext
```

On macOS or Linux use `python3` and `.venv/bin/python`.

### Review a pull request

The four pull requests from the backtest are saved in `examples/`, so this runs offline. Any other pull request is read from GitHub.

```powershell
.\.venv\Scripts\python webspec.py review https://github.com/whatwg/fetch/pull/1823
```

It reads which existing definitions the change removes, renames or edits, asks the graph what depends on them and prints a checklist to paste into the pull request. [Fetch #1823](https://github.com/whatwg/fetch/pull/1823) renames one definition; the "Review first" list holds eight specifications, and all eight are ones the pull request links follow-up work in. (It is one of the cases the rules were developed on. See the held-out test below for how they do on unseen changes.)

For those four, the review runs on the graph taken before the change. Any other pull request runs on the current graph, so it works best on open pull requests: once a change is merged, the definitions it renamed may no longer be there.

* Changing the line that defines a term is enough to count. Where the added lines define the same term again, it is labelled "edited but kept", and specifications that only reach such terms are listed last as "Lower priority". That tier is a heuristic, not a verdict: it means no removed or renamed definition links to them, and it was not tested separately. The label is a rough guide: on [HTML #12416](https://github.com/whatwg/html/pull/12416) it moves one of three unneeded specifications out of "Review first".
* If a change touches no definition's line, the tool says so and gives no list. It shows the definitions near the edits for you to look up.
* The specification is found from the repository (`whatwg/<name>` or `<owner>.github.io/<name>`). Otherwise add `--spec <shortname>`.
* Sources must be Bikeshed (`.bs`), `.src.html` or HTML's `source`.
* For pull requests that are not saved examples, GitHub allows 60 anonymous requests an hour and a review uses three. Set `GITHUB_TOKEN` for more.

### Zero-install preview

Open it in a browser: https://terminalchai.github.io/webspec-graph/demo/ . `docs/demo/index.html` is the same explorer with answers captured from a real Relate store: the four example pull requests, four example definitions and the starter queries. It is a recording, not a live database, and anything else needs the local app. Rebuild it with `python make_static.py`.

### The visual explorer

![The explorer showing which specifications depend on DOM's removing steps](docs/explorer.png)

```powershell
.\.venv\Scripts\python webspec.py serve
```

It opens `http://127.0.0.1:8765/` in your browser. Paste a pull request link, or search for a definition or pick an example, click a specification to see its paths, and open "Cypher behind this" to see the query Relate ran. At the bottom, "Ask the graph yourself" runs your own Cypher against the store, with four starter queries. It uses only the Python standard library, listens on your own machine only, and opens the stores read-only. Only a pull request review reaches out to GitHub.

Expected first lines:

```text
Impact of https://dom.spec.whatwg.org/#concept-node-remove-ext (up to 3 hops)

Review first (direct link or one-hop algorithm)
  html                             links directly; 37 algorithm(s), nearest 1 hop(s)
  fullscreen                       links directly; no algorithm path
  dom                              20 algorithm(s), nearest 1 hop(s)

Weaker candidates (reached only through longer algorithm paths)
  webdriver2                       1 algorithm(s), nearest 2 hop(s)
  nav-tracking-mitigations         1 algorithm(s), nearest 3 hop(s)
  page-lifecycle                   1 algorithm(s), nearest 3 hop(s)
```

The two tiers come from the backtest below: direct links and one-hop paths found most real follow-up work, longer paths found little.

### A checklist for a pull request

A real change often touches several definitions. `checklist` merges them and prints Markdown you can paste into the pull request description:

```powershell
.\.venv\Scripts\python webspec.py checklist dom#concept-node-insert-ext dom#concept-node-remove-ext
```

```markdown
## Specifications to check

Changed: [`dom#concept-node-insert-ext`](https://dom.spec.whatwg.org/#concept-node-insert-ext), [`dom#concept-node-remove-ext`](https://dom.spec.whatwg.org/#concept-node-remove-ext)

Source: Webref snapshot `current` at commit `a02c9bd2a6`, algorithm paths up to 3 hops.

### Review first (2)

- [ ] [HTML Standard](https://html.spec.whatwg.org/multipage/) (`html`): links directly to `dom#concept-node-insert-ext`, `dom#concept-node-remove-ext`; 75 algorithm dependencies, nearest 1 hop(s)
- [ ] [Fullscreen API Standard](https://fullscreen.spec.whatwg.org/) (`fullscreen`): links directly to `dom#concept-node-remove-ext`
```

Three weaker candidates follow in a collapsed section. The specification that owns the changed definitions is left out. An algorithm that depends on two of the changed definitions counts once for each.

More commands:

| Command | What it answers |
| --- | --- |
| `webspec.py review <pull request link>` | What should be checked because of this change? |
| `webspec.py serve` | The same answers in a browser, with a graph view and clickable paths |
| `webspec.py find "removing steps"` | Which definition do I mean? |
| `webspec.py impact dom#concept-node-remove-ext --depth 2` | What depends on it? |
| `webspec.py why dom#concept-node-remove-ext page-lifecycle` | Show me the path from that spec |
| `webspec.py checklist <definition> [<definition> ...]` | What should this pull request's author check? |
| `webspec.py exposure WindowOrWorkerGlobalScope fetch --realm DedicatedWorkerGlobalScope` | Which interfaces receive this member in a worker? |
| `webspec.py backtest` | Does it find real follow-up work? |
| `webspec.py replay` | The `moveBefore()` case in full |
| `webspec.py stats` | What is in the store? |
| `webspec.py cypher "MATCH (s:Spec) RETURN count(s) AS specs"` | Your own read-only Cypher |
| `python -m unittest` | 29 tests against the stores, the review rules and the explorer |
| `python find_cases.py` | Repeat the backtest case selection (needs the GitHub CLI) |
| `python holdout.py` | Repeat the held-out test (needs the GitHub CLI and network) |
| `python make_examples.py` | Save the example pull requests again (needs the GitHub CLI) |

Add `--json` to `impact`, `why`, `checklist` and `backtest` for machine-readable output.

### Queries to try

```cypher
// Definitions most algorithms depend on
MATCH (a:Dfn)-[:USES]->(d:Dfn) RETURN d.href, count(a) AS users ORDER BY users DESC LIMIT 10

// Specifications that lean on DOM the most
MATCH (s:Spec)-[:LINKS_TO]->(d:Dfn {spec:'dom'}) RETURN s.name, count(d) AS links ORDER BY links DESC LIMIT 10

// API members whose steps use a definition from another specification
MATCH (m:Member)-[:SPECIFIED_BY]->(a:Dfn)-[:USES]->(d:Dfn) WHERE a.spec <> d.spec
RETURN m.owner, m.name, d.href LIMIT 20
```

## Where the data lives

- `webspec.rl` is the current graph, built from Webref commit `a02c9bd` (see `revision.txt`).
- `history/2024-08-23.rl.gz`, `2025-01-26.rl.gz`, `2025-05-08.rl.gz` and `2026-05-03.rl.gz` are the same graph built from the Webref commit before each backtest case. Commits are listed in `graph.py`. They ship compressed (about 4 MB each) and unpack to a 33 to 37 MB `.rl` file beside the archive the first time a command opens them.

All are Relate single-file stores and open read-only. The 2026-05-03 snapshot has no interface layer, because Webref did not publish parsed IDL at that commit; the backtest does not use that layer. To rebuild one from source (needs git and network, 110 to 140 MB of download per snapshot, under a minute to build):

```powershell
.\.venv\Scripts\python webspec.py fetch
.\.venv\Scripts\python webspec.py build
```

Add `--snapshot 2024-08-23` (or another date from `graph.py`) to both commands for a history store.

## Does it work on changes it has not seen?

The rules for reading a pull request, the pull requests to test them on, and the pass mark were written down and committed before any of those pull requests was listed ([HOLDOUT.md](HOLDOUT.md)). The population is every WHATWG pull request merged from January 2022 to July 2024 whose description links work in at least two other specification repositories. Each was run on Webref as it was before the pull request opened.

| Pull requests | Count | Linked follow-ups found | Baseline | Flagged |
| --- | ---: | --- | --- | --- |
| **Removing, renaming or editing a definition's line** | 5 | **10 of 15** | 3 of 15 | 30, median 5 |
| Touching no definition's line (surrounding definition guessed) | 7 | 1 of 15 | 2 of 15 | 33, median 0 |
| Nothing matched | 1 | 0 of 2 | 0 of 2 | 0 |
| All | 13 | 11 of 32 | 5 of 32 | 63 |

The baseline is a popularity ranking, not Webdex or Webref backrefs: for each pull request it flags the same number of repositories as the tool did, taking those that link most often to the changed specification as a whole. Only the removed-definition rule was validated on unseen changes. Renames and edits share that row, and the "Lower priority" tier was not tested on its own. The numbers come from direct links; the longer paths were not shown to add recall (see the backtest).

* It passed its mark for changes that remove, rename or edit a definition's line, on the smallest sample the mark allowed. One in three flagged repositories was a linked follow-up; the others may or may not have needed work.
* The guess for other changes did worse than the baseline, so it was removed from the tool.
* One run was stopped and repeated: the loader could not read Webref's older link files. The rules did not change, and HOLDOUT.md records it.

## Does it find real follow-up work when the definition is known?

`webspec.py backtest` replays four real upstream changes. For each one it opens the graph built from Webref as it was the day before the pull request was opened, asks what depends on the changed definition, and compares the answer with the specifications that the pull request itself links follow-up work in.

The cases come from a written rule with two steps. First, mechanically: every pull request merged since August 2024 in 18 WHATWG repositories whose description links work in at least two other specification repositories. Of 1,142 merged pull requests, 20 match; `find_cases.py` repeats this. Second, by reading each match: it is a case only if it changes, renames or removes a definition that already existed and the linked items are follow-up changes. Four qualify. The second step is a judgment, so `cases.json` lists the other 16 with the reason each was left out.

| Case | Follow-ups | Direct links | Direct or paths up to 2 hops |
| --- | ---: | --- | --- |
| [DOM `moveBefore()`](https://github.com/whatwg/dom/pull/1307) | 3 | found 1, flagged 2 | found 1, flagged 5 |
| [Fetch request window](https://github.com/whatwg/fetch/pull/1823) | 9 | found 8, flagged 8 | found 9, flagged 25 |
| [Web IDL QuotaExceededError](https://github.com/whatwg/webidl/pull/1465) | 7 | found 7, flagged 10 | found 7, flagged 11 |
| [HTML mixin rename](https://github.com/whatwg/html/pull/12416) | 2 | found 1, flagged 1 | found 1, flagged 1 |
| **All** | **21** | **found 17, flagged 21** | **found 18, flagged 42** |

What this says, plainly:

- One query over cross-specification links found 17 of the 21 specifications that later needed work, and 17 of the 21 it flagged were real.
- Multi-hop algorithm paths added one more (HTML in the Fetch case, two hops away) and doubled the number of specifications to look at. They are a second tier, not the headline.
- Three follow-ups were missed by every method. For `moveBefore()`, Selection API and Pointer Events were affected through range handling and pointer capture, which the two input hooks do not cover. For the mixin rename, MathML Core had its own copy of the mixin under another name, so it never referred to the HTML one.
- Four cases is a small sample. "Flagged but not expected" may include specifications that needed work nobody linked.

`webspec.py replay` prints the full `moveBefore()` result.

### A mistake it surfaced in a live specification

The result for DOM's removing steps lists WebDriver as a weaker candidate. Its path shows why: WebDriver's [reset the input state](https://w3c.github.io/webdriver/#dfn-reset-the-input-state) removes an entry from a map, but the word "remove" links to DOM's definition for removing a node from a tree. We checked this in the live editor's draft on 2026-11-30. So that dependency is not real, and the link looks like a mistake in the source. It has not been reported upstream.

This is the practical reason every result carries its path. A reviewer can open each hop and dismiss a false candidate in seconds, or spot a wrong link.

## Limits

- Pull request review lists specifications only when a change removes, renames or edits the line that defines a term. An edit that leaves the term's meaning alone is still counted. Changes that only add features have no existing dependency to follow.
- `USES` means an algorithm's steps link to a definition. A link is a mention, not always a call. The backtest shows paths longer than one hop add few real results and many candidates.
- 90% of algorithm links resolve to a known definition (61,401 of 67,913). The rest point at anchors Webref does not list. Some specifications resolve poorly, for example JSON-LD and CSS Color 4.
- Algorithms that Webref extracts without an anchor are not in the graph.
- The graph describes specification text. Browser implementations, feature flags and runtime behaviour are separate questions.
- The direct-link lookup is not new (see Related work). The backtest's "direct links" column shows what that existing information can find; the longer paths are what this graph adds, and they add little recall.

## For judges: where each criterion shows up

| Criterion | Where to look |
| --- | --- |
| Relate and connected context | One embedded Relate file per snapshot, five in all. Six relationship types join specifications, definitions, algorithms, API members and interfaces. Every answer is a Cypher query you can open in the explorer, including variable-length paths, and you can run your own |
| Functionality and completeness | `webspec.py serve`, then click a saved example: it works offline. 29 tests run on Windows, Linux and macOS |
| Usefulness | Review of a real pull request, with a checklist to paste. Measured on changes the rules had not seen, misses included |
| Documentation and reproducibility | This README follows the hackathon template. The stores ship in the repository and rebuild from pinned sources. The case selection and the held-out test can be repeated |
| Creativity | A graph of the web's own rulebooks, tested against their history |

## Related work

| Project | What it offers | How this differs |
| --- | --- | --- |
| [Webref `backrefs`](https://github.com/w3c/webref/tree/curated/ed/backrefs) | For each definition, the specifications that link to it | This graph adds algorithm chains, API members and a ranked answer for several definitions |
| [Webdex](https://dontcallmedom.github.io/webdex/) | A website listing where each term is defined and referenced | One term at a time, without chains |
| [WebIDLpedia](https://dontcallmedom.github.io/webidlpedia/) | Explorer for Web IDL across specifications | Centred on interfaces, not on algorithm steps |
| [Strudy](https://github.com/w3c/strudy) | Reports anomalies in specifications | Looks for defects, not for what a change affects |

These descriptions come from each project's own pages, read on 2026-11-30.

## Credits and disclosure

- **Relate capabilities used:** embedded Python library, single-file persistent store, indexes, parameterized Cypher, variable-length path queries, read-only connections.
- **Third-party data:** extracts generated by [W3C Webref](https://github.com/w3c/webref) and Reffy from public specifications. The Webref MIT notice is in `WEBREF-LICENSE`. The stores hold definition names, ids and URLs, not specification prose. `examples/` holds the diffs of four WHATWG pull requests and the source lines around them; WHATWG standards are licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), copyright WHATWG (Apple, Google, Mozilla, Microsoft).
- **AI tools:** Codex wrote the first prototype with design feedback from Antigravity. Claude Code wrote the current graph loader, queries, pull request review, explorer and tests, and scripted and rendered the demo video, whose narration is an AI voice from ElevenLabs. Grok assisted with contest research. The running application uses no AI model and needs no API key.
