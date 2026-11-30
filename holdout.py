"""Run the held-out test defined in HOLDOUT.md and write holdout_results.json.

Needs the GitHub CLI (``gh``, signed in), git and about 1 GB of disk for the Webref extracts.
    python holdout.py [cache-folder]
"""
import json
import statistics
import subprocess
import sys
from pathlib import Path

import graph
import review
from find_cases import LINK, NOT_SPECS, REPOS

PERIODS = ("2022-01-01..2022-12-31", "2023-01-01..2023-12-31", "2024-01-01..2024-07-31")
SEEN = {"whatwg/html#9546", "whatwg/html#10528"}
CACHE = Path(sys.argv[1]) if len(sys.argv) > 1 else graph.ROOT / "webref" / "holdout"


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout


def raw(path):
    return gh("api", path, "-H", "Accept: application/vnd.github.raw")


def candidates():
    for name in REPOS:
        repo = f"whatwg/{name}"
        for period in PERIODS:
            pulls = json.loads(gh("pr", "list", "--repo", repo, "--state", "merged", "--search", f"merged:{period}",
                                  "--limit", "1000", "--json", "number,title,body,createdAt"))
            if len(pulls) >= 1000:
                raise RuntimeError(f"{repo} {period}: more results than one search returns")
            for pull in pulls:
                others = {o.lower() for o, _ in LINK.findall(pull["body"] or "")} - NOT_SPECS - {repo}
                if len(others) >= 2 and f"{repo}#{pull['number']}" not in SEEN:
                    yield {"repo": repo, "number": pull["number"], "title": pull["title"],
                           "opened": pull["createdAt"], "linked": sorted(others)}


def snapshot(revision):
    """Check out the dfns and links extracts of one Webref commit and parse them."""
    target = CACHE / "webref"

    def git(*args):
        subprocess.run(["git", *args], cwd=target, check=True, capture_output=True)

    if not (target / ".git").exists():
        target.mkdir(parents=True, exist_ok=True)
        git("init", "-q")
        git("remote", "add", "origin", graph.WEBREF)
        git("config", "core.sparseCheckout", "true")
        (target / ".git" / "info" / "sparse-checkout").write_text("ed/index.json\ned/dfns/\ned/links/\n")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", revision)
    git("checkout", "-q", "--force", revision)
    ed = target / "ed"
    repositories = {}
    for entry in json.loads((ed / "index.json").read_text(encoding="utf-8"))["results"]:
        url = (entry.get("nightly") or {}).get("repository") or ""
        if "github.com/" in url:
            repositories[entry["shortname"]] = url.split("github.com/")[1].strip("/").lower()
    return graph.parse(ed), repositories


def judge(pull, revision):
    rows, repositories = snapshot(revision)
    upstream = {spec for spec, repo in repositories.items() if repo == pull["repo"]}
    known = set(repositories.values())
    expected = sorted(set(pull["linked"]) & known - {pull["repo"]})
    if len(expected) < 2:
        return None
    definitions = [d for d in rows["dfns"] if d["spec"] in upstream]
    owner_repo, number = pull["repo"], pull["number"]
    diff = gh("pr", "diff", str(number), "--repo", owner_repo)
    base, head = json.loads(gh("api", f"repos/{owner_repo}/pulls/{number}", "--jq", "[.base.sha, .head.sha]"))
    merge_base = gh("api", f"repos/{owner_repo}/compare/{base}...{head}", "--jq", ".merge_base_commit.sha").strip()
    hrefs, rule = review.extract(
        diff, lambda path: raw(f"repos/{owner_repo}/contents/{path}?ref={merge_base}"), definitions)

    def as_repos(specs):
        return [repositories.get(spec, spec) for spec in specs]

    changed = set(hrefs)
    flagged = set(as_repos({s for s, d in rows["links"] if d in changed and s not in upstream})) - {owner_repo}
    # Baseline: the repositories that link most often to the changed specification as a whole.
    spec_of = {d["href"]: d["spec"] for d in definitions}
    popularity = {}
    for spec, href in rows["links"]:
        repo = repositories.get(spec, spec)
        if href in spec_of and spec not in upstream and repo != owner_repo:
            popularity[repo] = popularity.get(repo, 0) + 1
    baseline = set(sorted(popularity, key=lambda r: (-popularity[r], r))[:len(flagged)])
    return {**pull, "revision": revision, "rule": rule, "definitions": hrefs, "expected": expected,
            "found": sorted(flagged & set(expected)), "flagged": sorted(flagged),
            "baseline_found": sorted(baseline & set(expected))}


def summary(results):
    expected = sum(len(r["expected"]) for r in results)
    found = sum(len(r["found"]) for r in results)
    return {"pull_requests": len(results), "expected": expected, "found": found,
            "recall": round(found / expected, 3) if expected else 0,
            "flagged": sum(len(r["flagged"]) for r in results),
            "median_flagged": statistics.median([len(r["flagged"]) for r in results]) if results else 0,
            "baseline_found": sum(len(r["baseline_found"]) for r in results)}


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    done_file = CACHE / "done.json"
    done = json.loads(done_file.read_text(encoding="utf-8")) if done_file.exists() else {}
    pulls = sorted(candidates(), key=lambda p: p["opened"])
    print(f"{len(pulls)} candidate pull requests")
    for pull in pulls:
        key = f"{pull['repo']}#{pull['number']}"
        if key not in done:
            revision = gh("api", f"repos/w3c/webref/commits?until={pull['opened']}&per_page=1",
                          "--jq", ".[0].sha").strip()
            done[key] = judge(pull, revision)
            done_file.write_text(json.dumps(done), encoding="utf-8")
        result = done[key]
        print(key, "skipped: fewer than two linked specification repositories" if result is None else
              f"{result['rule']:<9} found {len(result['found'])}/{len(result['expected'])}, "
              f"flagged {len(result['flagged'])}", flush=True)
    results = [done[f"{p['repo']}#{p['number']}"] for p in pulls]
    results = [r for r in results if r]
    target = summary([r for r in results if r["rule"] == "removed"])
    verdict = ("inconclusive" if target["pull_requests"] < 5 else
               "pass" if target["recall"] >= 0.5 and target["median_flagged"] <= 10
               and target["found"] > target["baseline_found"] else "fail")
    report = {"candidates": len(pulls), "included": len(results), "verdict": verdict,
              "removed_rule": target, "all": summary(results),
              "enclosing_rule": summary([r for r in results if r["rule"] == "enclosing"]),
              "no_definition": summary([r for r in results if r["rule"] == "none"]), "results": results}
    (graph.ROOT / "holdout_results.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=1))


if __name__ == "__main__":
    main()
