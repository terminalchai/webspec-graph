"""Save the backtest pull requests into examples/ so their reviews work without the network.

Each file holds the pull request's diff and only the old source lines the review rules read.
The text comes from WHATWG standards, which are licensed CC BY 4.0. Needs the GitHub CLI (``gh``).
"""
import json
import subprocess

import graph
import pull_request
import review


def gh(*args):
    return subprocess.run(["gh", *args], check=True, capture_output=True, encoding="utf-8", errors="replace").stdout


def main():
    folder = graph.ROOT / "examples"
    folder.mkdir(exist_ok=True)
    for case in json.loads((graph.ROOT / "cases.json").read_text(encoding="utf-8"))["cases"]:
        owner, repo, number = pull_request.parse_url(case["upstream"])
        name = f"{owner}/{repo}"
        pull = json.loads(gh("api", f"repos/{name}/pulls/{number}"))
        diff = gh("pr", "diff", str(number), "--repo", name)
        base = gh("api", f"repos/{name}/compare/{pull['base']['sha']}...{pull['head']['sha']}?per_page=1",
                  "--jq", ".merge_base_commit.sha").strip()
        lines = {}
        for change in review.changed_positions(diff):
            old = gh("api", f"repos/{name}/contents/{change['path']}?ref={base}",
                     "-H", "Accept: application/vnd.github.raw").split("\n")
            wanted = set()
            for position in set(change["removed"]) | change["inserted"]:
                wanted.update(range(max(position - review.ENCLOSING_LINES, 1), min(position + 2, len(old)) + 1))
            lines[change["path"]] = {str(n): old[n - 1] for n in sorted(wanted)}
        target = folder / f"{owner}-{repo}-{number}.json".lower()
        target.write_text(json.dumps({"title": pull["title"], "url": pull["html_url"], "merged": bool(pull["merged_at"]),
                                      "merge_base": base, "diff": diff, "lines": lines}, indent=0), encoding="utf-8")
        print(target.name, target.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
