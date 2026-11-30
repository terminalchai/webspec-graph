"""Build and query one connected graph of web platform specifications in Relate.

Input is a W3C Webref snapshot (the ``ed`` folder at one commit). The graph keeps
names, ids and URLs only. It stores no specification prose.
"""
import gzip
import json
import re
import shutil
import subprocess
from pathlib import Path

import relate

ROOT = Path(__file__).resolve().parent
WEBREF = "https://github.com/w3c/webref"
FOLDERS = ("dfns", "links", "idlparsed", "algorithms")
HREF = re.compile(r'href="([^"]+)"')
MEMBER_TYPES = {"method", "attribute", "constructor"}
MAX_DEPTH = 6

SNAPSHOTS = {
    "current": (ROOT / "revision.txt").read_text().strip(),
    "2024-08-23": "89a4b5c30020ead33070e551406b9ae7b386685a",
    "2025-01-26": "1f8907c6ac76b035f4fcc9cf90b007a57433775f",
    "2025-05-08": "a618637e0abc5e606f99f7e821fe12e7dcb2b7a3",
    "2026-05-03": "3732966c59717e02380d351ef5e88063576075a1",
}


def store_path(snapshot="current"):
    if snapshot == "current":
        return ROOT / "webspec.rl"
    return ROOT / "history" / f"{snapshot}.rl"


def data_path(snapshot="current"):
    return ROOT / "webref" / SNAPSHOTS[snapshot] / "ed"


def fetch(snapshot="current"):
    """Download the four Webref folders this graph needs at the pinned commit."""
    revision = SNAPSHOTS[snapshot]
    target = ROOT / "webref" / revision
    if (target / "ed" / "index.json").exists():
        return target / "ed"
    target.mkdir(parents=True, exist_ok=True)

    def git(*args):
        subprocess.run(["git", *args], cwd=target, check=True)

    git("init", "-q")
    git("remote", "add", "origin", WEBREF)
    git("config", "core.sparseCheckout", "true")
    patterns = ["ed/index.json"] + [f"ed/{name}/" for name in FOLDERS]
    (target / ".git" / "info" / "sparse-checkout").write_text("\n".join(patterns) + "\n")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", revision)
    git("checkout", "-q", "FETCH_HEAD")
    return target / "ed"


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _hrefs(node, out):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "html" and isinstance(value, str):
                out.update(HREF.findall(value))
            else:
                _hrefs(value, out)
    elif isinstance(node, list):
        for item in node:
            _hrefs(item, out)


def _exposure(definition):
    for attr in definition.get("extAttrs", []):
        if attr["name"] == "Exposed":
            value = attr["rhs"]["value"]
            return ",".join(v["value"] for v in value) if isinstance(value, list) else str(value)
    return "*"


def parse(ed):
    """Read a Webref ``ed`` folder into plain rows. No database involved."""
    specs = {}
    for entry in _read(ed / "index.json")["results"]:
        specs[entry["shortname"]] = {"name": entry["shortname"], "title": entry.get("title") or "",
                                     "url": (entry.get("nightly") or {}).get("url") or entry.get("url") or ""}

    def spec(name):
        return specs.setdefault(name, {"name": name, "title": "", "url": ""})["name"]

    dfns, member_dfns = {}, {}
    for path in sorted((ed / "dfns").glob("*.json")):
        for d in _read(path).get("dfns", []):
            href = d.get("href")
            if not href or href in dfns:
                continue
            texts = d.get("linkingText") or [""]
            dfns[href] = {"href": href, "spec": spec(path.stem), "id": d.get("id") or "",
                          "type": d.get("type") or "", "text": texts[0][:200], "algorithm": False}
            if d.get("type") in MEMBER_TYPES:
                for owner in d.get("for") or []:
                    for text in texts:
                        name = owner if d["type"] == "constructor" else text.split("(")[0]
                        member_dfns.setdefault((owner, name), href)

    uses, unresolved, total = set(), 0, 0
    for path in sorted((ed / "algorithms").glob("*.json")):
        for algorithm in _read(path).get("algorithms", []):
            href = algorithm.get("href")
            if not href:
                continue
            if href in dfns:
                dfns[href]["algorithm"] = True
            else:
                dfns[href] = {"href": href, "spec": spec(path.stem), "id": href.partition("#")[2],
                              "type": "algorithm", "text": (algorithm.get("name") or "")[:200],
                              "algorithm": True}
            found = set()
            _hrefs(algorithm, found)
            for target in found:
                if "#" in target and target != href:
                    total += 1
                    uses.add((href, target))
    resolved = {(a, b) for a, b in uses if b in dfns}
    unresolved = len(uses) - len(resolved)

    links = set()
    for path in sorted((ed / "links").glob("*.json")):
        body = _read(path).get("links", {})
        # Newer extracts split links into rawlinks and autolinks; older ones are a single map.
        split = "rawlinks" in body or "autolinks" in body
        for group in ([body.get("rawlinks"), body.get("autolinks")] if split else [body]):
            for url, info in (group or {}).items():
                for anchor in (info if isinstance(info, list) else info.get("anchors", [])):
                    href = f"{url}#{anchor}"
                    if href in dfns and dfns[href]["spec"] != path.stem:
                        links.add((spec(path.stem), href))

    idl, extends, members, realms = {}, set(), [], set()
    for path in sorted((ed / "idlparsed").glob("*.json")):
        data = _read(path)["idlparsed"]
        definitions = list(data.get("idlNames", {}).values())
        for extensions in data.get("idlExtendedNames", {}).values():
            definitions.extend(extensions)
        for item in definitions:
            if item["type"] == "includes":
                child, parent, kind = item["target"], item["includes"], "includes"
            elif item["type"] in ("interface", "interface mixin"):
                child, parent, kind = item["name"], item.get("inheritance"), "inherits"
                node = idl.setdefault(child, {"name": child, "concrete": False, "exposure": "*", "spec": ""})
                if item["type"] == "interface" and not item.get("partial"):
                    node.update(concrete=True, exposure=_exposure(item), spec=spec(path.stem))
                for member in item.get("members", []):
                    if member["type"] == "constructor":
                        name = child
                    elif member["type"] in ("operation", "attribute") and member.get("name"):
                        name = member["name"]
                    else:
                        continue
                    members.append({"owner": child, "name": name, "kind": member["type"],
                                    "block": _exposure(item), "exposure": _exposure(member),
                                    "spec": spec(path.stem), "dfn": member_dfns.get((child, name), "")})
            else:
                continue
            if parent:
                for name in (child, parent):
                    idl.setdefault(name, {"name": name, "concrete": False, "exposure": "*", "spec": ""})
                extends.add((child, parent, kind, spec(path.stem)))
        for alias, names in data.get("globals", {}).items():
            for name in names:
                realms.add((name, alias))

    return {"specs": list(specs.values()), "dfns": list(dfns.values()), "uses": sorted(resolved),
            "links": sorted(links), "idl": list(idl.values()), "extends": sorted(extends),
            "members": members, "realms": sorted(realms),
            "stats": {"algorithm_links": len(uses), "resolved": len(resolved), "unresolved": unresolved}}


def build(snapshot="current"):
    """Rebuild the store for a snapshot from the downloaded Webref data."""
    import tempfile
    rows = parse(data_path(snapshot))
    store = store_path(snapshot)
    store.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        draft = Path(folder) / store.name
        db = relate.connect(str(draft))

        def run(query, items, size=5000):
            for start in range(0, len(items), size):
                db.execute(query, {"rows": items[start:start + size]})

        try:
            for label, key in (("Dfn", "href"), ("Spec", "name"), ("IDL", "name")):
                db.execute(f"CREATE INDEX {label.lower()}_{key} FOR (n:{label}) ON (n.{key})")
            db.execute("CREATE (:Snapshot {name:$n, revision:$r, source:$s})",
                       {"n": snapshot, "r": SNAPSHOTS[snapshot], "s": f"{WEBREF}/tree/{SNAPSHOTS[snapshot]}/ed"})
            run("UNWIND $rows AS r CREATE (:Spec {name:r.name, title:r.title, url:r.url})", rows["specs"])
            run("""UNWIND $rows AS r CREATE (:Dfn {href:r.href, id:r.id, type:r.type, text:r.text,
                   spec:r.spec, algorithm:r.algorithm})""", rows["dfns"])
            run("""UNWIND $rows AS r MATCH (d:Dfn {href:r.href}) MATCH (s:Spec {name:r.spec})
                   CREATE (d)-[:DEFINED_IN]->(s)""", [{"href": d["href"], "spec": d["spec"]} for d in rows["dfns"]])
            run("UNWIND $rows AS r MATCH (a:Dfn {href:r.a}) MATCH (b:Dfn {href:r.b}) CREATE (a)-[:USES]->(b)",
                [{"a": a, "b": b} for a, b in rows["uses"]])
            run("UNWIND $rows AS r MATCH (s:Spec {name:r.s}) MATCH (d:Dfn {href:r.d}) CREATE (s)-[:LINKS_TO]->(d)",
                [{"s": s, "d": d} for s, d in rows["links"]])
            run("UNWIND $rows AS r CREATE (:IDL {name:r.name, concrete:r.concrete, exposure:r.exposure, spec:r.spec})",
                rows["idl"])
            run("""UNWIND $rows AS r MATCH (i:IDL {name:r.name}) MATCH (s:Spec {name:r.spec})
                   CREATE (i)-[:DEFINED_IN]->(s)""", [i for i in rows["idl"] if i["spec"]])
            run("""UNWIND $rows AS r MATCH (c:IDL {name:r.c}) MATCH (p:IDL {name:r.p})
                   CREATE (c)-[:EXTENDS {kind:r.k, spec:r.s}]->(p)""",
                [{"c": c, "p": p, "k": k, "s": s} for c, p, k, s in rows["extends"]])
            run("""UNWIND $rows AS r MATCH (i:IDL {name:r.owner})
                   CREATE (:Member {name:r.name, kind:r.kind, block:r.block, exposure:r.exposure,
                                    spec:r.spec, owner:r.owner, dfn:r.dfn})-[:ON]->(i)""", rows["members"])
            db.execute("CREATE INDEX member_dfn FOR (n:Member) ON (n.dfn)")
            run("""UNWIND $rows AS r MATCH (m:Member {dfn:r}) MATCH (d:Dfn {href:r})
                   CREATE (m)-[:SPECIFIED_BY]->(d)""", sorted({m["dfn"] for m in rows["members"] if m["dfn"]}))
            run("UNWIND $rows AS r CREATE (:Realm {name:r.n, alias:r.a})",
                [{"n": n, "a": a} for n, a in rows["realms"]])
        finally:
            db.close()
        draft.replace(store)
    return rows["stats"]


def open_store(snapshot="current"):
    store = store_path(snapshot)
    packed = store.with_name(store.name + ".gz")
    if not store.exists() and packed.exists():
        # History stores ship compressed. Unpack next to the archive on first use.
        draft = store.with_name(store.name + ".part")
        with gzip.open(packed, "rb") as source, open(draft, "wb") as target:
            shutil.copyfileobj(source, target)
        draft.replace(store)
    if not store.exists():
        raise FileNotFoundError(f"{store.name} is missing. Run: python webspec.py fetch --snapshot {snapshot} "
                                f"then python webspec.py build --snapshot {snapshot}")
    return relate.connect(str(store), read_only=True)


def check_depth(depth):
    try:
        depth = int(depth)
    except ValueError:
        depth = 0
    if not 1 <= depth <= MAX_DEPTH:
        raise ValueError(f"depth must be between 1 and {MAX_DEPTH}")
    return depth


def require_spec(db, name):
    if not db.execute("MATCH (s:Spec {name:$name}) RETURN s.name AS name", {"name": name}).data():
        raise LookupError(f"No specification called {name!r} in this snapshot. Use its short name, such as html.")


def find(db, text, limit=20):
    """Look up definitions by id or linking text."""
    return db.execute("""MATCH (d:Dfn) WHERE toLower(d.id) CONTAINS $t OR toLower(d.text) CONTAINS $t
                         RETURN d.href AS href, d.spec AS spec, d.type AS type, d.text AS text
                         ORDER BY size(d.text), href LIMIT $n""", {"t": text.lower(), "n": limit}).data()


def resolve(db, reference):
    """Accept a full URL or ``spec#id`` and return the definition row."""
    if reference.startswith("http"):
        rows = db.execute("MATCH (d:Dfn {href:$h}) RETURN d.href AS href, d.spec AS spec, d.text AS text",
                          {"h": reference}).data()
    else:
        spec, _, anchor = reference.partition("#")
        rows = db.execute("""MATCH (d:Dfn {id:$id})-[:DEFINED_IN]->(:Spec {name:$spec})
                             RETURN d.href AS href, d.spec AS spec, d.text AS text""",
                          {"id": anchor, "spec": spec}).data()
    if len(rows) != 1:
        raise LookupError(f"No single definition matches {reference!r}. Try: python webspec.py find <text>")
    return rows[0]


def impact(db, href, depth=3):
    """Everything that depends on one definition: specs, algorithms and exposed API members."""
    depth = check_depth(depth)
    algorithms = db.execute(f"""
        MATCH p=(d:Dfn {{href:$h}})<-[:USES*1..{depth}]-(a:Dfn)
        RETURN a.href AS href, a.spec AS spec, a.text AS text, min(length(p)) AS hops
        ORDER BY hops, spec, href""", {"h": href}).data()
    direct = db.execute("MATCH (s:Spec)-[:LINKS_TO]->(:Dfn {href:$h}) RETURN s.name AS spec ORDER BY spec",
                        {"h": href}).data()
    apis = db.execute(f"""
        MATCH p=(d:Dfn {{href:$h}})<-[:USES*0..{depth}]-(a:Dfn)<-[:SPECIFIED_BY]-(m:Member)-[:ON]->(i:IDL)
        RETURN i.name AS interface, m.name AS member, m.kind AS kind, m.spec AS spec,
               a.href AS href, min(length(p)) - 2 AS hops
        ORDER BY hops, interface, member""", {"h": href}).data()
    specs = {}
    for row in algorithms:
        entry = specs.setdefault(row["spec"], {"spec": row["spec"], "hops": row["hops"], "algorithms": 0, "direct": False})
        entry["algorithms"] += 1
        entry["hops"] = min(entry["hops"], row["hops"])
    for row in direct:
        specs.setdefault(row["spec"], {"spec": row["spec"], "hops": None, "algorithms": 0, "direct": False})["direct"] = True
    for entry in specs.values():
        # Tier 1 is the evidence the backtest found reliable: a direct link or a one-hop algorithm path.
        entry["tier"] = 1 if entry["direct"] or entry["hops"] == 1 else 2
    ranked = sorted(specs.values(), key=lambda s: (s["tier"], not s["direct"], -s["algorithms"], s["hops"] or 0, s["spec"]))
    return {"target": href, "depth": depth, "specs": ranked, "algorithms": algorithms, "apis": apis}


def changeset(db, references, depth=3):
    """Merge the impact of several definitions changed together into one list of specs to review."""
    targets = [resolve(db, reference) for reference in references]
    own = {target["spec"] for target in targets}
    specs, apis = {}, {}
    for target in targets:
        result = impact(db, target["href"], depth)
        for api in result["apis"]:
            key = (api["interface"], api["member"])
            if key not in apis or api["hops"] < apis[key]["hops"]:
                apis[key] = api
        for row in result["specs"]:
            if row["spec"] in own:
                continue
            entry = specs.setdefault(row["spec"], {"spec": row["spec"], "tier": 2, "direct": [], "paths": []})
            entry["tier"] = min(entry["tier"], row["tier"])
            if row["direct"]:
                entry["direct"].append(target["href"])
            if row["algorithms"]:
                entry["paths"].append({"definition": target["href"], "algorithms": row["algorithms"], "hops": row["hops"]})
    names = sorted(specs)
    found = db.execute("MATCH (s:Spec) WHERE s.name IN $names RETURN s.name AS name, s.title AS title, s.url AS url",
                       {"names": names}).data()
    details = {row["name"]: row for row in found}
    for entry in specs.values():
        entry["title"] = details.get(entry["spec"], {}).get("title") or entry["spec"]
        entry["url"] = details.get(entry["spec"], {}).get("url") or ""
    ranked = sorted(specs.values(), key=lambda s: (s["tier"], not s["direct"],
                                                   -sum(p["algorithms"] for p in s["paths"]), s["spec"]))
    return {"definitions": targets, "depth": check_depth(depth), "specs": ranked,
            "apis": [apis[key] for key in sorted(apis, key=lambda k: (apis[k]["hops"], k))]}


def why(db, href, spec, depth=3, limit=3):
    """Shortest dependency paths from algorithms in one spec to the definition."""
    depth = check_depth(depth)
    require_spec(db, spec)
    return db.execute(f"""
        MATCH p=(d:Dfn {{href:$h}})<-[:USES*1..{depth}]-(a:Dfn {{spec:$spec}})
        RETURN [n IN nodes(p) | n.href] AS chain, [n IN nodes(p) | n.text] AS names, length(p) AS hops
        ORDER BY hops, chain LIMIT $n""", {"h": href, "spec": spec, "n": limit}).data()


def backtest(case, depths=(1, 2, 3)):
    """Replay one historical change on its pre-change snapshot and compare with known follow-ups."""
    db = open_store(case["snapshot"])
    try:
        direct, hops = set(), {}
        for reference in case["definitions"]:
            result = impact(db, resolve(db, reference)["href"], max(depths))
            for spec in result["specs"]:
                if spec["direct"]:
                    direct.add(spec["spec"])
                if spec["hops"] is not None:
                    hops[spec["spec"]] = min(spec["hops"], hops.get(spec["spec"], MAX_DEPTH))
        known = {row["name"] for row in db.execute("MATCH (s:Spec) RETURN s.name AS name").data()}
    finally:
        db.close()
    direct.discard(case["upstream_spec"])
    hops.pop(case["upstream_spec"], None)
    expected = case["expected"]
    methods = {"direct links": direct}
    for depth in depths:
        methods[f"paths <= {depth}"] = {spec for spec, hop in hops.items() if hop <= depth}
    for depth in depths:
        methods[f"direct or <= {depth}"] = direct | methods[f"paths <= {depth}"]
    return {"name": case["name"], "snapshot": case["snapshot"],
            "expected": [{"spec": spec, "follow_up": url, "in_snapshot": spec in known,
                          "direct": spec in direct, "hops": hops.get(spec)} for spec, url in expected.items()],
            "methods": [{"method": name, "flagged": len(found), "hits": len(found & set(expected)),
                         "expected": len(expected)} for name, found in methods.items()]}


def exposure(db, owner, member, realm=None):
    """Which concrete interfaces receive a member through inheritance and mixins."""
    aliases = {"*"}
    if realm:
        found = db.execute("MATCH (r:Realm {name:$r}) RETURN r.alias AS alias", {"r": realm}).data()
        if not found:
            raise ValueError(f"Unknown global interface in snapshot: {realm}")
        aliases.update(row["alias"] for row in found)
    rows = db.execute("""
        MATCH (m:Member {name:$member})-[:ON]->(o:IDL {name:$owner})
        MATCH p=(t:IDL)-[:EXTENDS*0..32]->(o) WHERE t.concrete = true
        RETURN DISTINCT t.name AS target, t.exposure AS targetScope, m.block AS blockScope,
               m.exposure AS memberScope, m.spec AS spec, m.dfn AS dfn,
               [n IN nodes(p) | n.name] AS chain ORDER BY target""", {"member": member, "owner": owner}).data()
    return [row for row in rows if not realm or all(
        aliases.intersection(row[field].split(",")) for field in ("targetScope", "blockScope", "memberScope"))]
