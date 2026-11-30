import unittest

import graph

REMOVE = "https://dom.spec.whatwg.org/#concept-node-remove-ext"
INSERT = "https://dom.spec.whatwg.org/#concept-node-insert-ext"


class CurrentGraphTests(unittest.TestCase):
    def setUp(self):
        self.db = graph.open_store()
        self.addCleanup(self.db.close)

    def test_graph_is_one_component_across_layers(self):
        """A prose definition, an API member and an interface are joined by real edges."""
        rows = self.db.execute("""
            MATCH (:Spec {name:'dom'})<-[:DEFINED_IN]-(d:Dfn)<-[:SPECIFIED_BY]-(m:Member)-[:ON]->(i:IDL {name:'ChildNode'})
            WHERE m.name = 'remove' RETURN d.href AS href""").data()
        self.assertEqual([r["href"] for r in rows], ["https://dom.spec.whatwg.org/#dom-childnode-remove"])

    def test_resolve_short_reference(self):
        self.assertEqual(graph.resolve(self.db, "dom#concept-node-remove-ext")["href"], REMOVE)
        with self.assertRaises(LookupError):
            graph.resolve(self.db, "dom#no-such-definition")

    def test_impact_crosses_specs_and_reaches_apis(self):
        result = graph.impact(self.db, REMOVE, 3)
        specs = {s["spec"]: s for s in result["specs"]}
        self.assertEqual(specs["html"]["hops"], 1)
        self.assertTrue(specs["html"]["direct"])
        self.assertGreater(specs["page-lifecycle"]["hops"], 1)
        self.assertEqual(specs["fullscreen"]["algorithms"], 0)
        self.assertIn(("ChildNode", "remove"), {(a["interface"], a["member"]) for a in result["apis"]})

    def test_deeper_search_never_loses_results(self):
        shallow = {a["href"] for a in graph.impact(self.db, REMOVE, 1)["algorithms"]}
        deep = {a["href"] for a in graph.impact(self.db, REMOVE, 3)["algorithms"]}
        self.assertTrue(shallow < deep)

    def test_why_returns_a_connected_path(self):
        rows = graph.why(self.db, REMOVE, "page-lifecycle", 3)
        self.assertTrue(rows)
        chain = rows[0]["chain"]
        self.assertEqual(chain[0], REMOVE)
        self.assertTrue(chain[-1].startswith("https://wicg.github.io/page-lifecycle/"))
        for target, user in zip(chain, chain[1:]):
            self.assertTrue(self.db.execute(
                "MATCH (:Dfn {href:$a})-[:USES]->(:Dfn {href:$b}) RETURN 1 AS ok", {"a": user, "b": target}).data())

    def test_depth_is_bounded(self):
        with self.assertRaises(ValueError):
            graph.impact(self.db, REMOVE, 99)

    def test_worker_inherits_fetch(self):
        rows = graph.exposure(self.db, "WindowOrWorkerGlobalScope", "fetch", "DedicatedWorkerGlobalScope")
        self.assertIn(["DedicatedWorkerGlobalScope", "WorkerGlobalScope", "WindowOrWorkerGlobalScope"],
                      [row["chain"] for row in rows])
        self.assertNotIn("Window", [row["target"] for row in rows])

    def test_partial_window_only(self):
        self.assertTrue(graph.exposure(self.db, "Window", "fetchLater", "Window"))
        self.assertFalse(graph.exposure(self.db, "Window", "fetchLater", "DedicatedWorkerGlobalScope"))

    def test_unknown_realm(self):
        with self.assertRaises(ValueError):
            graph.exposure(self.db, "Window", "fetchLater", "Unknown")

    def test_changeset_merges_definitions_and_leaves_out_their_own_spec(self):
        result = graph.changeset(self.db, ["dom#concept-node-insert-ext", "dom#concept-node-remove-ext"])
        specs = {s["spec"]: s for s in result["specs"]}
        self.assertNotIn("dom", specs)
        self.assertEqual(specs["html"]["direct"], [INSERT, REMOVE])
        self.assertEqual(specs["fullscreen"]["direct"], [REMOVE])
        self.assertEqual(result["specs"][0]["spec"], "html")
        self.assertEqual(specs["html"]["title"], "HTML Standard")
        self.assertEqual([s["tier"] for s in result["specs"]], sorted(s["tier"] for s in result["specs"]))

    def test_bad_input_gets_a_plain_message(self):
        import contextlib
        import io
        import webspec
        with self.assertRaisesRegex(LookupError, "No specification called 'nospec'"):
            graph.why(self.db, REMOVE, "nospec")
        with self.assertRaisesRegex(ValueError, "depth must be between"):
            graph.impact(self.db, REMOVE, "abc")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as errors:
            webspec.main(["impact", "dom#concept-node-remove-ext", "--limit", "-1"])
        self.assertIn("0 or more", errors.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(webspec.main(["find", "zzzzqqqq"]), 1)
        self.assertIn("No definition matches.", output.getvalue())

    def test_find(self):
        self.assertIn(REMOVE, [row["href"] for row in graph.find(self.db, "removing steps")])


class HistoricalGraphTests(unittest.TestCase):
    """The snapshot taken before the DOM moveBefore() proposal."""

    def setUp(self):
        self.db = graph.open_store("2024-08-23")
        self.addCleanup(self.db.close)

    def test_snapshot_is_pinned(self):
        row = self.db.execute("MATCH (s:Snapshot) RETURN s.revision AS revision").data()[0]
        self.assertEqual(row["revision"], graph.SNAPSHOTS["2024-08-23"])

    def test_html_depended_on_both_hooks_before_the_proposal(self):
        for hook in (INSERT, REMOVE):
            specs = {s["spec"]: s for s in graph.impact(self.db, hook, 3)["specs"]}
            self.assertEqual(specs["html"]["hops"], 1)
            self.assertTrue(specs["html"]["direct"])


class BacktestTests(unittest.TestCase):
    def test_cases_run_and_report_misses_honestly(self):
        import json
        cases = json.loads((graph.ROOT / "cases.json").read_text(encoding="utf-8"))["cases"]
        results = {case["name"]: graph.backtest(case) for case in cases}
        self.assertEqual(len(results), 4)
        rename = {row["spec"]: row for row in results["HTML renames the HTMLOrSVGElement mixin"]["expected"]}
        self.assertTrue(rename["SVG2"]["direct"])
        self.assertFalse(rename["mathml-core"]["direct"])
        totals = [sum(m["hits"] for r in results.values() for m in r["methods"] if m["method"] == "direct links"),
                  sum(m["flagged"] for r in results.values() for m in r["methods"] if m["method"] == "direct links")]
        self.assertEqual(totals, [17, 21])
        move = {row["spec"]: row for row in results["DOM moveBefore()"]["expected"]}
        self.assertTrue(move["html"]["direct"])
        self.assertIsNone(move["selection-api"]["hops"])
        self.assertFalse(move["selection-api"]["direct"])
        for result in results.values():
            for method in result["methods"]:
                self.assertLessEqual(method["hits"], min(method["flagged"], method["expected"]))
        fetch = {m["method"]: m for m in results["Fetch request window becomes traversable for user prompts"]["methods"]}
        self.assertEqual((fetch["direct links"]["hits"], fetch["direct or <= 2"]["hits"]), (8, 9))


class ExplorerTests(unittest.TestCase):
    """The local web explorer answers from the same store."""

    @classmethod
    def setUpClass(cls):
        import threading
        import server
        cls.server = server.make_server("current", 0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path):
        import urllib.error
        import urllib.request
        try:
            with urllib.request.urlopen(self.base + path) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def test_page_and_impact(self):
        import json
        status, page = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn(b"WebSpec Graph", page)
        status, body = self.get("/api/impact?d=dom%23concept-node-remove-ext")
        result = json.loads(body)
        self.assertEqual(status, 200)
        self.assertEqual(result["target"], REMOVE)
        self.assertEqual(result["specs"][0]["title"], "HTML Standard")
        status, body = self.get("/api/why?d=dom%23concept-node-remove-ext&spec=html")
        self.assertEqual(json.loads(body)[0]["chain"][0], REMOVE)
        status, body = self.get("/api/checklist?d=dom%23concept-node-remove-ext&d=dom%23concept-node-insert-ext")
        self.assertIn("### Review first (2)", json.loads(body)["markdown"])

    def test_query_console_reads_and_cannot_write(self):
        import json
        status, body = self.get("/api/cypher?q=MATCH%20(s%3ASpec)%20RETURN%20count(s)%20AS%20specs")
        self.assertEqual((status, json.loads(body)["rows"]), (200, [{"specs": 775}]))
        self.assertEqual(self.get("/api/cypher?q=CREATE%20(%3AX)")[0], 400)
        status, body = self.get("/api/review?pr=whatwg%2Ffetch%231823")
        review = json.loads(body)
        self.assertEqual((status, review["offline"], review["snapshot"]), (200, True, "2025-05-08"))

    def test_bad_input_is_an_error_not_a_crash(self):
        self.assertEqual(self.get("/api/impact?d=dom%23no-such-definition")[0], 404)
        self.assertEqual(self.get("/api/impact?d=dom%23concept-node-remove-ext&depth=99")[0], 400)
        self.assertEqual(self.get("/api/impact")[0], 400)
        self.assertEqual(self.get("/api/checklist")[0], 400)
        self.assertEqual(self.get("/secret.txt")[0], 404)


DIFF = """diff --git a/dom.bs b/dom.bs
--- a/dom.bs
+++ b/dom.bs
@@ -2,3 +2,3 @@
 before
-<dfn export id=concept-node-remove-ext>removing steps</dfn> for
+<dfn export id=concept-node-remove-ext>detaching steps</dfn> for
 after
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1 @@
-<dfn id=concept-node-insert-ext>x</dfn>
+y
"""
OLD = "intro\nbefore\n<dfn export id=concept-node-remove-ext>removing steps</dfn> for\nafter\n"
HEAD = "diff --git a/x.bs b/x.bs\n--- a/x.bs\n+++ b/x.bs\n"


class ReviewTests(unittest.TestCase):
    """Reading a pull request. No network: the diff and the old file are given."""

    DEFINITIONS = [{"href": "h#a", "id": "a", "text": "alpha"}, {"href": "h#b", "id": "b", "text": "beta"},
                   {"href": "h#c1", "id": "c1", "text": "twin"}, {"href": "h#c2", "id": "c2", "text": "twin"}]

    def extract(self, diff, old):
        import review
        return review.extract(diff, lambda path: old, self.DEFINITIONS)

    def test_removed_definition_by_id_and_by_text(self):
        old = '<dfn id=a>zzz</dfn>\n<dfn lt="beta|b2">b</dfn>\n'
        diff = HEAD + '@@ -1,2 +0,0 @@\n-<dfn id=a>zzz</dfn>\n-<dfn lt="beta|b2">b</dfn>\n'
        self.assertEqual(self.extract(diff, old), (["h#a", "h#b"], "removed"))

    def test_ambiguous_text_is_not_matched(self):
        diff = HEAD + "@@ -1 +0,0 @@\n-<dfn>twin</dfn>\n"
        self.assertEqual(self.extract(diff, "<dfn>twin</dfn>\n"), ([], "none"))

    def test_enclosing_rule_when_nothing_is_removed(self):
        diff = HEAD + "@@ -2,2 +2,3 @@\n step\n+new step\n end\n"
        self.assertEqual(self.extract(diff, "<dfn id=a>alpha</dfn>\nstep\nend\n"), (["h#a"], "enclosing"))

    def test_other_files_are_ignored(self):
        diff = HEAD.replace("x.bs", "x.md") + "@@ -1 +0,0 @@\n-<dfn id=a>alpha</dfn>\n"
        self.assertEqual(self.extract(diff, "<dfn id=a>alpha</dfn>\n"), ([], "none"))

    def test_pull_request_links(self):
        import pull_request
        self.assertEqual(pull_request.parse_url("https://github.com/whatwg/fetch/pull/1823/files"),
                         ("whatwg", "fetch", 1823))
        self.assertEqual(pull_request.parse_url("whatwg/dom#1307"), ("whatwg", "dom", 1307))
        for bad in ("https://example.com/a/b/pull/1", "whatwg/..#1", "https://github.com/whatwg/dom", ""):
            with self.assertRaises(ValueError):
                pull_request.parse_url(bad)

    def test_review_lists_specs_and_apis(self):
        import pull_request
        import webspec
        db = graph.open_store()
        self.addCleanup(db.close)
        pull = {"owner": "whatwg", "repo": "dom", "number": 1, "title": "Example", "url": "https://example.invalid",
                "merged": False, "diff": DIFF, "source": lambda path: OLD}
        self.assertEqual(pull_request.specs_of(db, "whatwg", "dom"), ["dom"])
        result = pull_request.run(db, pull)
        self.assertEqual([d["href"] for d in result["definitions"]], [REMOVE])
        self.assertEqual([s["spec"] for s in result["specs"] if s["direct"]], ["html", "fullscreen"])
        self.assertIn(("ChildNode", "remove"), {(a["interface"], a["member"]) for a in result["apis"]})
        text = webspec.review_markdown(result, "current")
        self.assertIn("1 removed or renamed, 0 edited but kept", text)
        self.assertIn("ChildNode.remove", text)

    def test_review_gives_no_list_when_nothing_is_removed(self):
        import pull_request
        import webspec
        db = graph.open_store()
        self.addCleanup(db.close)
        diff = DIFF.replace("-<dfn export id=concept-node-remove-ext>removing steps</dfn> for\n"
                            "+<dfn export id=concept-node-remove-ext>detaching steps</dfn> for\n",
                            " <dfn export id=concept-node-remove-ext>removing steps</dfn> for\n+one more step\n")
        pull = {"owner": "whatwg", "repo": "dom", "number": 3, "title": "Add", "url": "https://example.invalid",
                "merged": False, "diff": diff, "source": lambda path: OLD}
        result = pull_request.run(db, pull)
        self.assertEqual((result["rule"], result["definitions"], result["specs"]), ("enclosing", [], []))
        self.assertEqual([d["href"] for d in result["nearby"]], [REMOVE])
        self.assertIn("Definitions near the edits", webspec.review_markdown(result, "current"))

    def test_older_link_extracts_are_read(self):
        import json
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            ed = Path(folder)
            (ed / "dfns").mkdir()
            (ed / "links").mkdir()
            (ed / "index.json").write_text(json.dumps({"results": []}))
            (ed / "dfns" / "a.json").write_text(json.dumps({"dfns": [{"href": "https://a/#x"}, {"href": "https://a/#y"},
                                                                     {"href": "https://a/#z"}]}))
            for name, links in (("old", {"https://a/": ["x"]}), ("mid", {"https://a/": {"anchors": ["y"]}}),
                                ("new", {"autolinks": {"https://a/": {"anchors": ["z"]}}})):
                (ed / "links" / f"{name}.json").write_text(json.dumps({"links": links}))
            self.assertEqual(graph.parse(ed)["links"], [("mid", "https://a/#y"), ("new", "https://a/#z"),
                                                        ("old", "https://a/#x")])

    def test_shipped_example_reviews_offline_and_labels_edits(self):
        import pull_request
        import review
        pull = pull_request.fetch("https://github.com/whatwg/fetch/pull/1823")
        self.assertTrue(pull["offline"])
        db = graph.open_store("2025-05-08")
        self.addCleanup(db.close)
        result = pull_request.run(db, pull, snapshot="2025-05-08")
        self.assertEqual([(d["id"] if "id" in d else d["href"].split("#")[1], d["kind"]) for d in result["definitions"]],
                         [("concept-request-window", "changed")])
        self.assertEqual(len([s for s in result["specs"] if s["tier"] == 1]), 8)
        kept = HEAD + "@@ -1 +1 @@\n-<dfn id=a>alpha</dfn> old\n+<dfn id=a>alpha</dfn> new\n"
        self.assertEqual(review.kinds(kept, lambda path: "<dfn id=a>alpha</dfn> old\n", self.DEFINITIONS),
                         {"h#a": "edited"})

    def test_review_rejects_an_unknown_specification(self):
        import pull_request
        db = graph.open_store()
        self.addCleanup(db.close)
        pull = {"owner": "whatwg", "repo": "dom", "number": 4, "title": "x", "url": "https://example.invalid",
                "merged": False, "diff": DIFF, "source": lambda path: OLD}
        with self.assertRaisesRegex(LookupError, "No specification called 'nope'"):
            pull_request.run(db, pull, spec="nope")

    def test_review_with_nothing_matched_says_so(self):
        import pull_request
        import webspec
        db = graph.open_store()
        self.addCleanup(db.close)
        pull = {"owner": "whatwg", "repo": "dom", "number": 2, "title": "Docs", "url": "https://example.invalid",
                "merged": False, "diff": "", "source": lambda path: ""}
        result = pull_request.run(db, pull)
        self.assertEqual((result["rule"], result["specs"]), ("none", []))
        self.assertIn("Nothing to list.", webspec.review_markdown(result, "current"))


if __name__ == "__main__":
    unittest.main()
