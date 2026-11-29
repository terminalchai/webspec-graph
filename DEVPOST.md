# WebSpec Graph

Draft for the Devpost form. Not submitted.

## Tagline

Change one web platform definition and see which of 775 specifications need a second look, with the path behind each answer.

## What it does

Web standards are hundreds of documents that depend on each other. When an editor changes a definition in DOM, Fetch or Web IDL, other specifications have to follow, and today someone finds them by searching by hand.

WebSpec Graph loads one pinned W3C Webref snapshot into a single Relate file: 54,703 definitions, 7,127 API members, 1,270 interfaces and 61,401 algorithm-to-definition edges across 775 specifications. You name a definition. It returns the specifications to review first, weaker candidates, the API members that reach the definition, and the chain of algorithms for any result. Every hop is a URL. A local explorer page shows the same answers as a graph, with clickable paths and the Cypher behind each one. A second command takes all the definitions a pull request changes and prints a Markdown checklist to paste into it.

## Who benefits

Specification editors, browser engineers reviewing a spec change, and test reviewers.

## Does it work on real changes?

We replayed four real upstream changes against the graph as it stood before each change. They were chosen by a written rule: 1,142 merged WHATWG pull requests were filtered mechanically to 20, and the 16 we left out are listed with reasons. One query over cross-specification links found 17 of the 21 specifications that later needed follow-up work, and 17 of its 21 flags were real. Multi-hop algorithm paths found one more and doubled the review list, so the tool shows them as a second tier. Three follow-ups were missed by every method. Four cases is a small sample. Reading the paths also surfaced a wrong link in the live WebDriver specification, where removing a map entry points at DOM's node removal.

## What connects to what

Algorithms use definitions. Specifications link to definitions in other specifications. API members are specified by definitions. Interfaces extend each other through inheritance and mixins.

## How it uses Relate

Embedded Python library, single-file persistent store, indexes, parameterized Cypher, variable-length path queries, read-only connections. Five stores ship in the repository: the current graph and four historical snapshots. The explorer uses only the Python standard library. Tests run on Windows, Linux and macOS.

## Tools and disclosure

Python and relate-db 1.4.0. Data from W3C Webref (MIT). Codex wrote the first prototype with design feedback from Antigravity. Claude Code wrote the current loader, queries, backtest and tests. Grok assisted with contest research. The running application uses no AI model and needs no API key.

## Still to do before submitting

- A new 1 to 2 minute demo video. The 45-second file in this folder shows the old prototype.
