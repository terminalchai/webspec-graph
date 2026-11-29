"""Local visual explorer for WebSpec Graph. Standard library only, bound to 127.0.0.1, read-only."""
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import graph
import webspec

PAGE = graph.ROOT / "web" / "index.html"

# Shown in the page beside each answer, so a reader can see what Relate ran.
CYPHER = {
    "links": "MATCH (s:Spec)-[:LINKS_TO]->(:Dfn {href:$h}) RETURN s.name AS spec ORDER BY spec",
    "algorithms": "MATCH p=(d:Dfn {href:$h})<-[:USES*1..$depth]-(a:Dfn)\n"
                  "RETURN a.href, a.spec, a.text, min(length(p)) AS hops ORDER BY hops, spec, href",
    "apis": "MATCH p=(d:Dfn {href:$h})<-[:USES*0..$depth]-(a:Dfn)<-[:SPECIFIED_BY]-(m:Member)-[:ON]->(i:IDL)\n"
            "RETURN i.name, m.name, m.kind, m.spec, a.href, min(length(p)) - 2 AS hops",
    "why": "MATCH p=(d:Dfn {href:$h})<-[:USES*1..$depth]-(a:Dfn {spec:$spec})\n"
           "RETURN [n IN nodes(p) | n.href] AS chain, [n IN nodes(p) | n.text] AS names, length(p) AS hops\n"
           "ORDER BY hops, chain LIMIT 3",
}


def titles(db, names):
    rows = db.execute("MATCH (s:Spec) WHERE s.name IN $names RETURN s.name AS name, s.title AS title, s.url AS url",
                      {"names": sorted(names)}).data()
    return {row["name"]: row for row in rows}


def answer(db, snapshot, path, query):
    """Return the JSON body for one API call. Raises LookupError or ValueError on bad input."""
    def one(name, default=None):
        values = query.get(name) or ([default] if default is not None else [])
        if not values:
            raise ValueError(f"missing parameter: {name}")
        return values[0]

    if path == "/api/info":
        counts = db.execute("MATCH (n) RETURN labels(n)[0] AS kind, count(*) AS total").data()
        edges = db.execute("MATCH ()-[r]->() RETURN type(r) AS kind, count(*) AS total").data()
        return {"snapshot": snapshot, "revision": graph.SNAPSHOTS[snapshot],
                "nodes": {row["kind"]: row["total"] for row in counts},
                "relationships": {row["kind"]: row["total"] for row in edges}, "cypher": CYPHER}
    if path == "/api/find":
        text = one("q").strip()
        return graph.find(db, text, 12) if len(text) >= 2 else []
    if path == "/api/impact":
        target = graph.resolve(db, one("d"))
        result = graph.impact(db, target["href"], int(one("depth", "3")))
        known = titles(db, {spec["spec"] for spec in result["specs"]})
        for spec in result["specs"]:
            spec["title"] = known.get(spec["spec"], {}).get("title") or spec["spec"]
            spec["url"] = known.get(spec["spec"], {}).get("url") or ""
        result["definition"] = target
        del result["algorithms"]
        return result
    if path == "/api/why":
        target = graph.resolve(db, one("d"))
        return graph.why(db, target["href"], one("spec"), int(one("depth", "3")), 3)
    if path == "/api/checklist":
        result = graph.changeset(db, query.get("d") or [], int(one("depth", "3")))
        if not result["definitions"]:
            raise ValueError("missing parameter: d")
        return {"markdown": webspec.checklist_markdown(result, snapshot)}
    raise LookupError("unknown address")


def make_server(snapshot="current", port=8765):
    graph.open_store(snapshot).close()  # fail now, with the fetch and build hint, if the store is missing
    local = threading.local()

    def connection():
        # Relate connections belong to the thread that opened them, so open one on the serving thread.
        if not hasattr(local, "db"):
            local.db = graph.open_store(snapshot)
        return local.db

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body, kind):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/":
                return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            try:
                body = answer(connection(), snapshot, url.path, parse_qs(url.query))
                status = 200
            except (LookupError, ValueError, graph.relate.Error) as error:
                body, status = {"error": str(error)}, 404 if isinstance(error, LookupError) else 400
            self.send(status, json.dumps(body).encode("utf-8"), "application/json; charset=utf-8")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", port), Handler)
    server.close_store = lambda: hasattr(local, "db") and local.db.close()
    return server


def run(snapshot="current", port=8765, browser=True):
    server = make_server(snapshot, port)
    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"WebSpec Graph explorer: {address}  (Ctrl+C to stop)")
    if browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        server.close_store()
    return 0
