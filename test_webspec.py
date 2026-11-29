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

    def test_bad_input_is_an_error_not_a_crash(self):
        self.assertEqual(self.get("/api/impact?d=dom%23no-such-definition")[0], 404)
        self.assertEqual(self.get("/api/impact?d=dom%23concept-node-remove-ext&depth=99")[0], 400)
        self.assertEqual(self.get("/api/impact")[0], 400)
        self.assertEqual(self.get("/api/checklist")[0], 400)
        self.assertEqual(self.get("/secret.txt")[0], 404)


if __name__ == "__main__":
    unittest.main()
