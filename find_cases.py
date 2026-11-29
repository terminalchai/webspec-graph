"""List the upstream pull requests that match the backtest selection rule in cases.json.

Needs the GitHub CLI (``gh``), signed in. It only reads public pull request descriptions.
"""
import json
import re
import subprocess

REPOS = ("dom fetch infra webidl url streams html storage fullscreen encoding mimesniff notifications "
         "xhr console compat fs websockets urlpattern").split()
SINCE = "2024-08-01"
LINK = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/(?:pull|issues)/(\d+)")
# Test suites, implementations, tools and position trackers are not specifications.
NOT_SPECS = {
    "web-platform-tests/wpt", "web-platform-tests/interop", "web-platform-tests/rfcs", "mozilla/standards-positions",
    "webkit/standards-positions", "w3ctag/design-reviews", "whatwg/meta", "whatwg/sg", "whatwg/html-build",
    "whatwg/wattsi", "whatwg/whatwg.org", "whatwg/participate.whatwg.org", "whatwg/spec-factory", "mdn/content",
    "mdn/browser-compat-data", "mdn/mdn", "mdn/sprints", "webkit/webkit", "tc39/test262", "w3c/webref", "w3c/reffy",
    "w3c/browser-specs", "speced/bikeshed", "validator/validator", "nodejs/node", "nodejs/undici", "denoland/deno",
    "oven-sh/bun", "chromium/chromium", "servo/servo", "jsdom/jsdom", "jsdom/whatwg-url",
    "googlechromelabs/chromium-bidi", "ladybirdbrowser/ladybird", "mozilla/wg-decisions", "plinss/widlparser",
    "w3c/webidl2.js"}


def main():
    total = 0
    for name in REPOS:
        repo = f"whatwg/{name}"
        out = subprocess.run(["gh", "pr", "list", "--repo", repo, "--state", "merged", "--search", f"merged:>={SINCE}",
                              "--limit", "3000", "--json", "number,title,body,createdAt"],
                             check=True, capture_output=True, encoding="utf-8").stdout
        pulls = json.loads(out)
        total += len(pulls)
        for pull in pulls:
            others = {other.lower() for other, _ in LINK.findall(pull["body"] or "")} - NOT_SPECS - {repo}
            if len(others) >= 2:
                print(f"{repo}#{pull['number']} opened {pull['createdAt'][:10]}: {pull['title']}")
                print("    " + ", ".join(sorted(others)))
    print(f"{total} merged pull requests checked")


if __name__ == "__main__":
    main()
