"""WebSpec Graph: see which specifications, algorithms and APIs depend on a web platform definition."""
import argparse
import json
import subprocess
import sys

import graph

HOOKS = ("dom#concept-node-insert-ext", "dom#concept-node-remove-ext")


def show_impact(result, limit):
    print(f"Impact of {result['target']} (up to {result['depth']} hops)")
    for tier, title in ((1, "Review first (direct link or one-hop algorithm)"),
                        (2, "Weaker candidates (reached only through longer algorithm paths)")):
        print(f"\n{title}")
        specs = [spec for spec in result["specs"] if spec["tier"] == tier]
        for spec in specs:
            via = f"{spec['algorithms']} algorithm(s), nearest {spec['hops']} hop(s)" if spec["algorithms"] else "no algorithm path"
            print(f"  {spec['spec']:<32} {'links directly; ' if spec['direct'] else ''}{via}")
        if not specs:
            print("  none in this snapshot")
    print(f"\nAPI members that reach it: {len(result['apis'])}")
    if not limit:
        return
    for api in result["apis"][:limit]:
        print(f"  {api['interface']}.{api['member']} [{api['spec']}] {api['hops']} hop(s)  {api['href']}")
    if len(result["apis"]) > limit:
        print(f"  ... {len(result['apis']) - limit} more. Use --limit or --json.")


def checklist_markdown(result, snapshot):
    """Markdown that an editor can paste into a pull request description."""
    short = {t["href"]: f"{t['spec']}#{t['href'].partition('#')[2]}" for t in result["definitions"]}

    def line(spec):
        reasons = []
        if spec["direct"]:
            reasons.append("links directly to " + ", ".join(f"`{short[href]}`" for href in spec["direct"]))
        if spec["paths"]:
            count = sum(p["algorithms"] for p in spec["paths"])
            reasons.append(f"{count} algorithm {'dependency' if count == 1 else 'dependencies'}, "
                           f"nearest {min(p['hops'] for p in spec['paths'])} hop(s)")
        name = f"[{spec['title']}]({spec['url']})" if spec["url"] else spec["title"]
        return f"- [ ] {name} (`{spec['spec']}`): {'; '.join(reasons)}"

    first = [line(spec) for spec in result["specs"] if spec["tier"] == 1]
    weaker = [line(spec) for spec in result["specs"] if spec["tier"] == 2]
    kept = [line(spec) for spec in result["specs"] if spec["tier"] == 3]
    out = ["## Specifications to check", "",
           "Changed: " + ", ".join(f"[`{short[t['href']]}`]({t['href']})" for t in result["definitions"]), "",
           f"Source: Webref snapshot `{snapshot}` at commit `{graph.SNAPSHOTS[snapshot][:10]}`, "
           f"algorithm paths up to {result['depth']} hops.", "",
           f"### Review first ({len(first)})", "", *(first or ["None found in this snapshot."])]
    if weaker:
        out += ["", f"<details><summary>Weaker candidates ({len(weaker)}), reached only through longer "
                    "algorithm paths</summary>", "", *weaker, "", "</details>"]
    if kept:
        out += ["", f"<details><summary>Lower priority ({len(kept)}): they only reach definitions that were "
                    "edited but keep their name. No removed or renamed definition links to them, "
                    "but that does not prove they are unaffected</summary>", "", *kept, "", "</details>"]
    return "\n".join(out)


def review_markdown(result, snapshot):
    """The checklist for a pull request, with how its definitions were read and which APIs are involved."""
    pull = result["pull_request"]
    head = [f"Pull request [{pull['owner']}/{pull['repo']}#{pull['number']}]({pull['url']}): {pull['title']}"]
    head += [f"\n> {note}" for note in result["notes"]]
    if not result["definitions"]:
        nearby = [f"- [{d['text'] or d['id']}]({d['href']})" for d in result["nearby"]]
        if nearby:
            nearby = ["", "Definitions near the edits, to look up yourself:", "", *nearby]
        return "\n".join(["## Specifications to check", "", *head, "", "Nothing to list.", *nearby])
    body = checklist_markdown(result, snapshot).split("\n")
    edited = sum(1 for d in result["definitions"] if d.get("kind") == "edited")
    head.append(f"\nDefinitions read from the change: {len(result['definitions']) - edited} removed or renamed, "
                f"{edited} edited but kept.")
    out = [body[0], "", *head, "", *body[2:]]
    if result["apis"]:
        out += ["", f"<details><summary>APIs that reach the changed definitions ({len(result['apis'])})</summary>", ""]
        out += [f"- [`{a['interface']}.{a['member']}`]({a['href']}) ({a['spec']}, {a['hops']} hop(s))"
                for a in result["apis"][:25]]
        if len(result["apis"]) > 25:
            out.append(f"- and {len(result['apis']) - 25} more")
        out += ["", "</details>"]
    return "\n".join(out)


def count(text):
    if not text.isdigit():
        raise argparse.ArgumentTypeError("must be a whole number, 0 or more")
    return int(text)


def main(argv=None):
    try:
        return run(argv)
    except (OSError, subprocess.CalledProcessError) as error:
        # A missing store, a port already in use, or git failing during fetch.
        print(error)
        return 2


def run(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, help_text):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--snapshot", default="current", choices=sorted(graph.SNAPSHOTS))
        return command

    add("fetch", "download the pinned Webref data (needs git and network)")
    add("build", "rebuild the Relate store from downloaded data")
    add("stats", "count what the store holds")
    add("find", "look up a definition by text").add_argument("text")
    add("cypher", "run your own read-only Cypher against the store").add_argument("query")
    for name, help_text in (("impact", "what depends on a definition"), ("why", "show the paths from one spec")):
        command = add(name, help_text)
        command.add_argument("definition", help="spec#id or a full URL")
        if name == "why":
            command.add_argument("spec")
        command.add_argument("--depth", type=int, default=3)
        command.add_argument("--limit", type=count, default=15 if name == "impact" else 3)
        command.add_argument("--json", action="store_true")
    command = add("checklist", "Markdown review checklist for one or more changed definitions")
    command.add_argument("definitions", nargs="+", metavar="definition", help="spec#id or a full URL")
    command.add_argument("--depth", type=int, default=3)
    command.add_argument("--json", action="store_true")
    command = add("exposure", "which interfaces receive a member")
    command.add_argument("owner")
    command.add_argument("member")
    command.add_argument("--realm")
    add("replay", "DOM moveBefore() case on the pre-proposal snapshot").set_defaults(snapshot="2024-08-23")
    command = add("review", "read a specification pull request and list what to check (needs network)")
    command.add_argument("pull_request", help="https://github.com/owner/repo/pull/N or owner/repo#N")
    command.set_defaults(snapshot=None)  # a backtest case uses its pre-change graph unless told otherwise
    command.add_argument("--spec", help="specification short name, if it cannot be told from the repository")
    command.add_argument("--depth", type=int, default=3)
    command.add_argument("--json", action="store_true")
    command = add("serve", "open the visual explorer in your browser (local only)")
    command.add_argument("--port", type=int, default=8765)
    command.add_argument("--no-browser", action="store_true")
    commands.add_parser("backtest", help="replay known historical changes and score the results") \
        .add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "backtest":
        cases = json.loads((graph.ROOT / "cases.json").read_text(encoding="utf-8"))["cases"]
        results = [graph.backtest(case) for case in cases]
        if args.json:
            print(json.dumps(results, indent=1))
            return 0
        totals = {}
        for result in results:
            print(f"{result['name']} (snapshot {result['snapshot']})")
            for row in result["expected"]:
                found = "; ".join(filter(None, ["direct link" if row["direct"] else "",
                                                 f"path, {row['hops']} hop(s)" if row["hops"] else ""]))
                print(f"  {row['spec']:<28} {found or ('MISSED' if row['in_snapshot'] else 'MISSED, not in snapshot')}")
            for method in result["methods"]:
                print(f"    {method['method']:<14} found {method['hits']} of {method['expected']}, "
                      f"flagged {method['flagged']} spec(s)")
                total = totals.setdefault(method["method"], [0, 0, 0])
                for index, key in enumerate(("hits", "expected", "flagged")):
                    total[index] += method[key]
            print()
        print(f"All {len(results)} cases")
        for name, (hits, expected, flagged) in totals.items():
            print(f"  {name:<14} found {hits} of {expected}, flagged {flagged} spec(s)")
        return 0

    if args.command == "serve":
        import server
        return server.run(args.snapshot, args.port, not args.no_browser)
    if args.command == "fetch":
        print(graph.fetch(args.snapshot))
        return 0
    if args.command == "build":
        stats = graph.build(args.snapshot)
        print(f"Built {graph.store_path(args.snapshot).name}: {stats['resolved']} of {stats['algorithm_links']} "
              f"algorithm links resolved to a definition.")
        return 0

    if args.command == "review" and not args.snapshot:
        import pull_request
        try:
            args.snapshot = pull_request.case_snapshot(args.pull_request) or "current"
        except ValueError as error:
            print(error)
            return 2

    db = graph.open_store(args.snapshot)
    try:
        if args.command == "stats":
            for query in ("MATCH (n) RETURN labels(n)[0] AS kind, count(*) AS total ORDER BY total DESC",
                          "MATCH ()-[r]->() RETURN type(r) AS kind, count(*) AS total ORDER BY total DESC",
                          "MATCH (s:Snapshot) RETURN s.name AS kind, s.revision AS total"):
                for row in db.execute(query).data():
                    print(f"{row['kind']:<14} {row['total']}")
        elif args.command == "cypher":
            rows = db.execute(args.query).data()
            for row in rows[:50]:
                print(json.dumps(row, default=str))
            print(f"{len(rows)} row(s)" + ("; first 50 shown" if len(rows) > 50 else ""))
        elif args.command == "find":
            rows = graph.find(db, args.text)
            if not rows:
                print("No definition matches.")
            for row in rows:
                print(f"{row['spec']}#{row['href'].partition('#')[2]:<44} {row['type']:<12} {row['text']}")
            return 0 if rows else 1
        elif args.command == "impact":
            result = graph.impact(db, graph.resolve(db, args.definition)["href"], args.depth)
            print(json.dumps(result, indent=1)) if args.json else show_impact(result, args.limit)
        elif args.command == "checklist":
            result = graph.changeset(db, args.definitions, args.depth)
            print(json.dumps(result, indent=1) if args.json else checklist_markdown(result, args.snapshot))
        elif args.command == "review":
            import pull_request
            result = pull_request.run(db, pull_request.fetch(args.pull_request), args.spec, args.depth, args.snapshot)
            print(json.dumps(result, indent=1) if args.json else review_markdown(result, args.snapshot))
        elif args.command == "why":
            rows = graph.why(db, graph.resolve(db, args.definition)["href"], args.spec, args.depth, args.limit)
            if args.json:
                print(json.dumps(rows, indent=1))
            for number, row in enumerate([] if args.json else rows, 1):
                print(f"Path {number} ({row['hops']} hop(s))")
                for name, href in reversed(list(zip(row["names"], row["chain"]))):
                    print(f"  {name or '(unnamed)'}\n    {href}")
            if not rows:
                print("No path within this depth.")
                return 1
        elif args.command == "exposure":
            rows = graph.exposure(db, args.owner, args.member, args.realm)
            for row in rows:
                print(" -> ".join(row["chain"]), args.member, row["dfn"] or f"declared in {row['spec']}", sep=" | ")
            if not rows:
                print("No matching interface in the snapshot and selected realm.")
        elif args.command == "replay":
            for hook in HOOKS:
                show_impact(graph.impact(db, graph.resolve(db, hook)["href"], 3), 0)
                print()
    except (LookupError, ValueError, graph.relate.Error) as error:
        print(error)
        return 2
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
