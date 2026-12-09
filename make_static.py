"""Build docs/demo/index.html: the explorer with answers pre-captured from Relate, for a zero-install preview.

The page works from a table of real responses that the local server produced for the four saved pull requests,
the four example definitions and the four starter Cypher queries. Anything else needs the local app:
    python make_static.py
"""
import json
import re
from pathlib import Path

import graph
import server

ROOT = Path(__file__).resolve().parent
PRS = ["https://github.com/whatwg/fetch/pull/1823", "https://github.com/whatwg/webidl/pull/1465",
       "https://github.com/whatwg/html/pull/12416", "https://github.com/whatwg/dom/pull/1307"]
DEFINITIONS = ["dom#concept-node-remove-ext", "fetch#concept-fetch", "html#navigate", "webidl#quotaexceedederror"]
WHY_PER_DEFINITION = 40

stores = {}


def open_graph(name):
    if name not in stores:
        stores[name] = graph.open_store(name)
    return stores[name]


def key(path, params):
    return path + "?" + "&".join(f"{k}={v}" for k, v in sorted((k, str(v)) for k, v in params.items()))


table = {}


def capture(path, **params):
    query = {k: [str(v)] for k, v in params.items()}
    try:
        body = server.answer(open_graph, "current", path, query)
    except (LookupError, ValueError) as error:
        print("skipped", path, params, error)
        return None
    table[key(path, params)] = body
    return body


def capture_definition(href, snapshot):
    params = {"d": href, "depth": 3}
    if snapshot != "current":
        params["snapshot"] = snapshot
    impact = capture("/api/impact", **params)
    if not impact:
        return
    shown = [s for s in impact["specs"] if s["algorithms"]][:WHY_PER_DEFINITION]
    for spec in shown:
        capture("/api/why", **{**params, "d": impact["target"], "spec": spec["spec"], "depth": impact["depth"]})


capture("/api/info")
for link in PRS:
    review = capture("/api/review", pr=link)
    if not review:
        continue
    snapshot = review["snapshot"]
    hrefs = {d["href"] for d in review["definitions"]}
    for spec in review["specs"]:
        hrefs.add(spec["direct"][0] if spec["direct"] else spec["paths"][0]["definition"])
    for href in sorted(hrefs):
        capture_definition(href, snapshot)
for reference in DEFINITIONS:
    capture_definition(reference, "current")

page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
block = re.search(r"const QUERIES = (\[.*?\n\]);", page, re.S).group(1)
for label, text in json.loads(re.sub(r",\s*\]", "]", block)):
    capture("/api/cypher", q=text)

shim = """<script id="captured" type="application/json">%s</script>
<script>
// Pre-captured answers: this page has no server. Each entry is what the real local app returned from its Relate store.
const CAPTURED = JSON.parse(document.getElementById("captured").textContent);
window.fetch = async resource => {
  const url = new URL(resource, location.href), params = [...url.searchParams.entries()].sort();
  const body = CAPTURED[url.pathname.replace(/^.*(\\/api\\/)/, "$1") + "?" + params.map(([k, v]) => k + "=" + v).join("&")];
  if (!body) return new Response(JSON.stringify({ error: "This preview only holds pre-captured answers: the four example pull requests, " +
    "the four example definitions and the starter queries. Run the app locally (python webspec.py serve) for any other question." }), { status: 404 });
  return new Response(JSON.stringify(body), { status: 200 });
};
</script>
""" % json.dumps(table, separators=(",", ":")).replace("</", "<\\/")

banner = ('<div style="background:#1b2a3a;color:#cfe3f5;padding:8px 16px;font:14px system-ui;text-align:center">'
          'Zero-install preview: answers were captured from a real Relate store. Install the repository for live queries, '
          'your own pull requests and Cypher. <a style="color:#6cd4ff" href="https://github.com/terminalchai/webspec-graph">'
          'github.com/terminalchai/webspec-graph</a></div>')
page = page.replace("<script>", shim + "<script>", 1).replace("<body>", "<body>" + banner, 1)
out = ROOT / "docs" / "demo"
out.mkdir(parents=True, exist_ok=True)
(out / "index.html").write_text(page, encoding="utf-8")
print(f"{len(table)} captured answers, {len(page) / 1e6:.1f} MB -> {out / 'index.html'}")
