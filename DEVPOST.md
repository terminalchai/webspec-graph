# WebSpec Graph

## Tagline

Paste a web specification pull request and see which other specifications to check, with the reason for each.

## What it does

Web standards are hundreds of documents that depend on each other. When an editor changes a definition in DOM, Fetch or Web IDL, other specifications may have to follow. W3C Webref (`backrefs`) and Webdex already show which specifications link to a single term. WebSpec Graph answers for a whole pull request.

WebSpec Graph loads one pinned W3C Webref snapshot into a single Relate file: 54,703 definitions, 7,127 API members, 1,270 interfaces and 61,401 algorithm-to-definition edges across 775 specifications. Paste a pull request link: it reads the existing definitions the change removes, renames or edits and returns the specifications to review first, weaker candidates and the API members involved, as a checklist. You can also name a definition and open the chain of algorithms for any result. Every hop is a URL. A local explorer page shows the answers as a graph, with clickable paths, the Cypher behind each one and a console for your own queries. Four saved pull requests work offline.

## Who benefits

Specification editors, browser engineers reviewing a spec change, and test reviewers.

## Does it work on changes it had not seen?

We wrote down the extraction rules, the test population and the pass mark, committed them, and only then listed the pull requests (WHATWG, January 2022 to July 2024). On the five that removed, renamed or edited a definition's line, the tool found 10 of 15 linked follow-ups with a median of 5 repositories flagged; a popularity baseline found 3. It passed, on the smallest sample the mark allowed. On seven pull requests that touched no definition's line, our fallback guess found 1 of 15, worse than the baseline, so we removed it. Across all thirteen the tool found 11 of 32.

## And when the definition is known?

We replayed four real upstream changes against the graph as it stood before each change. They were chosen by a written rule: 1,142 merged WHATWG pull requests were filtered mechanically to 20, and the 16 we left out are listed with reasons. One query over cross-specification links found 17 of the 21 specifications that later needed follow-up work, and 17 of its 21 flags were real. Multi-hop algorithm paths found one more and doubled the review list, so the tool shows them as a second tier. Three follow-ups were missed by every method. Four cases is a small sample. Reading the paths also surfaced a wrong link in the live WebDriver specification, where removing a map entry points at DOM's node removal.

## What connects to what

Algorithms use definitions. Specifications link to definitions in other specifications. API members are specified by definitions. Interfaces extend each other through inheritance and mixins.

## How it uses Relate

Embedded Python library, single-file persistent store, indexes, parameterized Cypher, variable-length path queries, read-only connections. Five stores ship in the repository: the current graph and four historical snapshots. The explorer uses only the Python standard library. Tests run on Windows, Linux and macOS.

## Tools and disclosure

Python and relate-db 1.4.0. Data from W3C Webref (MIT). Codex wrote the first prototype with design feedback from Antigravity. Claude Code wrote the current loader, queries, pull request review, tests, explorer and held-out test, and scripted and rendered the demo video. The video's narration is an AI voice from ElevenLabs, and its music and sound effects are synthesised with ffmpeg. Grok assisted with contest research. The running application uses no AI model and needs no API key.
