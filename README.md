# WebSpec Graph

[![tests](https://github.com/terminalchai/webspec-graph/actions/workflows/test.yml/badge.svg)](https://github.com/terminalchai/webspec-graph/actions/workflows/test.yml)

Before you change a web platform definition, see every specification, algorithm and API that depends on it, with the path that connects them.

![The explorer showing which specifications depend on DOM's removing steps, and the paths from HTML](docs/explorer.png)

## Use case

Web standards are written as hundreds of separate documents that call into each other. When an editor changes one definition in DOM, algorithms in HTML, Fullscreen or WebDriver may need to change too. Finding them today means searching each document by hand.

WebSpec Graph is for specification editors, browser engineers reviewing a spec change, and test reviewers. You name a definition. It returns the specifications to review, the API members that reach the definition, and the chain of algorithms behind each answer. Every hop is a URL you can open.

The relationships that matter:

- an algorithm **uses** a definition (it links to it from its steps)
- a specification **links to** a definition in another specification
- an API member is **specified by** a definition
- an interface **extends** another through inheritance or a mixin

## How it uses Relate

- **Mode:** single file, embedded in Python (`relate-db` 1.4.0).
- **Why this mode:** the whole graph is one 43 MB file that ships in this repository. A judge can query it offline with no server, no keys and no download.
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

Without the graph, the first question means searching 775 separate documents. The second and third cannot be answered by text search at all, because they follow one algorithm into another.

## Setup and run

Requires Python 3.9 or later. Developed on Windows 11. The test workflow runs the same commands on Windows, Linux and macOS.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python webspec.py impact dom#concept-node-remove-ext
```

On macOS or Linux use `python3` and `.venv/bin/python`.

For the visual explorer shown above:

```powershell
.\.venv\Scripts\python webspec.py serve
```

It opens `http://127.0.0.1:8765/` in your browser. Search for a definition or pick an example, click a specification to see its paths, and open "Cypher behind this" to see the query Relate ran. It uses only the Python standard library, listens on your own machine only, and opens the store read-only.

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
| `python -m unittest` | 16 tests against the stores and the explorer |
| `python find_cases.py` | Repeat the backtest case selection (needs the GitHub CLI) |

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

## Does it find real follow-up work?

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

- `USES` means an algorithm's steps link to a definition. A link is a mention, not always a call. The backtest shows paths longer than one hop add few real results and many candidates.
- 90% of algorithm links resolve to a known definition (61,401 of 67,913). The rest point at anchors Webref does not list. Some specifications resolve poorly, for example JSON-LD and CSS Color 4.
- Algorithms that Webref extracts without an anchor are not in the graph.
- The graph describes specification text. Browser implementations, feature flags and runtime behaviour are separate questions.
- Comparison against existing tools such as W3C Strudy has not been done. The baseline in the backtest is this graph's own direct-link query.

## Credits and disclosure

- **Relate capabilities used:** embedded Python library, single-file persistent store, indexes, parameterized Cypher, variable-length path queries, read-only connections.
- **Third-party data:** extracts generated by [W3C Webref](https://github.com/w3c/webref) and Reffy from public specifications. The Webref MIT notice is in `WEBREF-LICENSE`. The stores hold definition names, ids and URLs, not specification prose.
- **AI tools:** Codex wrote the first prototype with design feedback from Antigravity. Claude Code wrote the current graph loader, queries and tests. Grok assisted with contest research. The running application uses no AI model and needs no API key.
