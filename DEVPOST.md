# WebSpec Graph

## Tagline

Paste a web specification pull request and see which other specifications to check, with the reason for each.

## What it does

Web standards are hundreds of documents that depend on each other. When an editor changes a definition in DOM, Fetch or Web IDL, other specifications may have to follow. W3C Webref (`backrefs`) and Webdex already show which specifications link to a single term. WebSpec Graph answers for a whole pull request.

WebSpec Graph loads one pinned W3C Webref snapshot into a single Relate file: 54,703 definitions, 7,127 API members, 1,270 interfaces and 61,401 algorithm-to-definition edges across 775 specifications. Paste a pull request link: it reads the existing definitions the change removes, renames or edits and returns the specifications to review first, weaker candidates and the API members involved, as a checklist. You can also name a definition and open the chain of algorithms for any result. Every hop is a URL. A local explorer page shows the answers as a graph, with clickable paths, the Cypher behind each one and a console for your own queries. Four saved pull requests work offline.

## Who benefits

Specification editors, browser engineers reviewing a spec change, and test reviewers.

## Does it work on changes it had not seen?

We wrote down the extraction rules, the test population and the pass mark, committed them, and only then listed the pull requests (WHATWG, January 2022 to July 2024). On the five that removed, renamed or edited a definition's line, the tool found 10 of 15 linked follow-ups with a median of 5 repositories flagged; a popularity baseline (the same number of repositories, ranked by how often they link to the changed specification; not Webdex) found 3. Only the removed-definition rule was validated this way. It passed, on the smallest sample the mark allowed. On seven pull requests that touched no definition's line, our fallback guess found 1 of 15, worse than the baseline, so we removed it. Across all thirteen the tool found 11 of 32.

## And when the definition is known?

We replayed four real upstream changes against the graph as it stood before each change. They were chosen by a written rule: 1,142 merged WHATWG pull requests were filtered mechanically to 20, and the 16 we left out are listed with reasons. One query over cross-specification links found 17 of the 21 specifications that later needed follow-up work, and 17 of its 21 flags were real. Multi-hop algorithm paths found one more and doubled the review list, so the tool shows them as a second tier. Three follow-ups were missed by every method. Four cases is a small sample, and one of them (Fetch) is also the case the rules were tuned on, so treat 17 of 21 as in-sample. Reading the paths also surfaced a wrong link in the live WebDriver specification, where removing a map entry points at DOM's node removal.

## What connects to what

Algorithms use definitions. Specifications link to definitions in other specifications. API members are specified by definitions. Interfaces extend each other through inheritance and mixins.

## How it uses Relate

Embedded Python library, single-file persistent store, indexes, parameterized Cypher, variable-length path queries, read-only connections. Five stores ship in the repository: the current graph and four historical snapshots. The explorer uses only the Python standard library. Tests run on Windows, Linux and macOS.

## Tools and disclosure

Python and relate-db 1.4.0. Data from W3C Webref (MIT). Codex wrote the first prototype with design feedback from Antigravity. Claude Code wrote the current loader, queries, pull request review, tests, explorer and held-out test, and scripted and rendered the demo video. The video is a scripted screen capture of the real application; its narration is an AI voice from ElevenLabs reading our script (AI use disclosed here and in the README). Grok assisted with contest research. The running application uses no AI model and needs no API key.

## Try it in 2 minutes

No install: open the pre-captured preview at https://terminalchai.github.io/webspec-graph/demo/ (real Relate answers for the four example pull requests; a recording, not a live database).

Needs Python 3.9 or later. No database server, no API keys.

```
git clone https://github.com/terminalchai/webspec-graph
cd webspec-graph
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # macOS/Linux: .venv/bin/python
.venv/Scripts/python webspec.py review https://github.com/whatwg/fetch/pull/1823
.venv/Scripts/python webspec.py serve                      # opens http://127.0.0.1:8765/
```

The four saved pull requests work offline. In the explorer, click an example chip, then a specification to see its path and "Cypher behind this". `python -m unittest` runs the 29 tests.
