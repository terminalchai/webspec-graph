"""Review a specification pull request: fetch it, read the changed definitions and ask the graph what depends on them.

Reads public data from GitHub. Set GITHUB_TOKEN if the anonymous rate limit (60 requests an hour) is reached.
"""
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

import graph
import review

URL = re.compile(r"^(?:https://github\.com/)?([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:/pull/|#)(\d+)(?:[/?#][\w./?#=&-]*)?$")
API = "https://api.github.com/repos/"


def parse_url(text):
    found = URL.match(text.strip())
    if not found or found.group(2) in (".", ".."):
        raise ValueError("Give a pull request link such as https://github.com/whatwg/fetch/pull/1823")
    return found.group(1), found.group(2), int(found.group(3))


def _get(url, accept="application/vnd.github+json"):
    headers = {"Accept": accept, "User-Agent": "webspec-graph"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith(API):
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            raise LookupError("GitHub has no such public pull request or file.") from error
        if error.code in (403, 429):
            raise ValueError("GitHub's rate limit is reached. Set GITHUB_TOKEN or try again later.") from error
        raise ValueError(f"GitHub answered {error.code}. A very large pull request cannot be read this way.") from error
    except urllib.error.URLError as error:
        raise ValueError(f"Could not reach GitHub: {error.reason}") from error


def example(owner, repo, number):
    """A pull request shipped with the repository, so the examples work offline (see make_examples.py)."""
    path = graph.ROOT / "examples" / f"{owner}-{repo}-{number}.json".lower()
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))

    def source(name):
        kept = saved["lines"].get(name, {})
        lines = [""] * max(map(int, kept), default=0)
        for number_, line in kept.items():
            lines[int(number_) - 1] = line
        return "\n".join(lines)

    return {"owner": owner, "repo": repo, "number": number, "title": saved["title"], "url": saved["url"],
            "merged": saved["merged"], "diff": saved["diff"], "source": source, "offline": True}


def fetch(text):
    """Return what a review needs from a public pull request."""
    owner, repo, number = parse_url(text)
    saved = example(owner, repo, number)
    if saved:
        return saved
    base = f"{API}{owner}/{repo}"
    pull = json.loads(_get(f"{base}/pulls/{number}"))
    compare = json.loads(_get(f"{base}/compare/{pull['base']['sha']}...{pull['head']['sha']}?per_page=1"))
    merge_base = compare["merge_base_commit"]["sha"]

    files = {}

    def source(path):
        if path not in files:
            files[path] = _get(
                f"https://raw.githubusercontent.com/{owner}/{repo}/{merge_base}/{urllib.parse.quote(path)}", "text/plain")
        return files[path]

    return {"owner": owner, "repo": repo, "number": number, "title": pull["title"], "url": pull["html_url"],
            "merged": bool(pull.get("merged_at")), "diff": _get(f"{base}/pulls/{number}", "application/vnd.github.diff"),
            "source": source}


def case_snapshot(text):
    """The pre-change snapshot shipped for this pull request, if it is one of the backtest cases."""
    wanted = parse_url(text)
    cases = json.loads((graph.ROOT / "cases.json").read_text(encoding="utf-8"))["cases"]
    for case in cases:
        if parse_url(case["upstream"]) == wanted:
            return case["snapshot"]
    return None


def specs_of(db, owner, repo):
    """Specifications in the graph that are written in this repository."""
    if owner.lower() == "whatwg":
        prefix = f"https://{repo.lower()}.spec.whatwg.org/"
    else:
        prefix = f"https://{owner.lower()}.github.io/{repo}/"
    rows = db.execute("MATCH (s:Spec) RETURN s.name AS name, s.url AS url").data()
    return sorted(row["name"] for row in rows if row["url"].lower().startswith(prefix.lower()))


def run(db, pull, spec=None, depth=3, snapshot="current"):
    """Review one fetched pull request against an open store."""
    depth = graph.check_depth(depth)
    if spec:
        graph.require_spec(db, spec)
    specs = [spec] if spec else specs_of(db, pull["owner"], pull["repo"])
    if not specs:
        raise LookupError(f"No specification in this snapshot matches {pull['owner']}/{pull['repo']}. "
                          "Name it with --spec.")
    definitions = db.execute("MATCH (d:Dfn) WHERE d.spec IN $specs RETURN d.href AS href, d.id AS id, d.text AS text",
                             {"specs": specs}).data()
    hrefs, rule = review.extract(pull["diff"], pull["source"], definitions)
    nearby, notes = [], []
    if rule == "enclosing":
        # The held-out test (HOLDOUT.md) showed this guess finds almost nothing, so no list is built from it.
        known = {d["href"]: d for d in definitions}
        nearby, hrefs = [known[href] for href in hrefs], []
        notes.append("No line defining an existing term was removed or edited, so there is no list. In our test, "
                     "guessing from the surrounding definitions found 1 of 15 follow-ups.")
    if rule == "none":
        notes.append("No definition in this snapshot could be matched to the change. It may only add new text.")
    if snapshot != "current":
        notes.append(f"Shown against the graph from {snapshot}, taken before this change.")
    elif pull["merged"]:
        notes.append("This pull request is already merged, so the current graph shows what depends on it now, "
                     "after any follow-up work.")
    result = graph.changeset(db, hrefs, depth) if hrefs else {"definitions": [], "depth": depth, "specs": [], "apis": []}
    labels = review.kinds(pull["diff"], pull["source"], definitions) if hrefs else {}
    for definition in result["definitions"]:
        definition["kind"] = labels.get(definition["href"], "changed")
    for entry in result["specs"]:
        reached = set(entry["direct"]) | {p["definition"] for p in entry["paths"]}
        if all(labels.get(href) == "edited" for href in reached):
            entry["tier"] = 3  # only reaches terms that are edited but kept
    result["specs"].sort(key=lambda entry: entry["tier"])
    if any(entry["tier"] == 3 for entry in result["specs"]):
        notes.append("Some definitions are edited but keep their name, so links to them still work. Specifications "
                     "that only reach those are listed last.")
    result.update({"pull_request": {k: pull[k] for k in ("owner", "repo", "number", "title", "url")},
                   "rule": rule, "notes": notes, "nearby": nearby, "snapshot": snapshot,
                   "offline": bool(pull.get("offline"))})
    return result
