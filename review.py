"""Work out which definitions a specification pull request changes.

The extraction rules are described and were fixed in advance in HOLDOUT.md.
"""
import html
import re

DFN = re.compile(r"<dfn\b([^>]*)>(.*?)(?:</dfn>|$)", re.S)
ENCLOSING_LINES = 80


def is_spec_source(path):
    return path.endswith((".bs", ".src.html")) or path.rsplit("/", 1)[-1] == "source"


def changed_positions(diff):
    """Per changed specification source: old path, removed old line numbers and insertion points (1-based)."""
    files = []
    current, old, replacing = None, 0, False
    for line in diff.split("\n"):
        if line.startswith("diff --git "):
            current, old = None, 0
        elif not old and line.startswith("--- "):
            path = line[4:].strip()
            if path.startswith("a/") and is_spec_source(path[2:]):
                current = {"path": path[2:], "removed": [], "inserted": set()}
                files.append(current)
        elif current is None:
            continue
        elif line.startswith("@@ "):
            old, replacing = int(re.match(r"@@ -(\d+)", line).group(1)), False
        elif not old:
            continue
        elif line.startswith("-"):
            current["removed"].append(old)
            old, replacing = old + 1, True
        elif line.startswith("+"):
            if not replacing:
                current["inserted"].add(max(old - 1, 1))
        elif line.startswith(" "):
            old, replacing = old + 1, False
    return files


def _dfn(attrs, body):
    def attribute(name):
        found = re.search(rf"""(?:^|\s){name}=(?:"([^"]*)"|'([^']*)'|([^\s"'>]+))""", attrs)
        return next((group for group in found.groups() if group is not None), "") if found else ""

    text = attribute("lt").split("|")[0] or re.sub(r"<[^>]+>|\{\{|\}\}", "", body)
    return attribute("id"), re.sub(r"\s+", " ", html.unescape(text)).strip().strip('"')


def _starting_on(lines, number):
    """Definitions whose opening tag is on this line; their text may run onto the next two lines."""
    first = lines[number - 1]
    chunk = "\n".join(lines[number - 1:number + 2])
    return [_dfn(m.group(1), m.group(2)) for m in DFN.finditer(chunk) if m.start() < len(first)]


def removed_definitions(lines, change):
    return [d for n in change["removed"] if n <= len(lines) for d in _starting_on(lines, n)]


def enclosing_definitions(lines, change):
    found = []
    for position in sorted(set(change["removed"]) | change["inserted"]):
        for number in range(min(position, len(lines)), max(position - ENCLOSING_LINES, 0), -1):
            here = _starting_on(lines, number)
            if here:
                found.append(here[-1])
                break
    return found


def match_each(found, definitions):
    """Pair source definitions with graph definitions (dicts with href, id, text) of the changed specification."""
    by_id = {d["id"]: d["href"] for d in definitions if d["id"]}
    by_text = {}
    for d in definitions:
        by_text.setdefault(d["text"].lower(), set()).add(d["href"])
    for identifier, text in found:
        if identifier in by_id:
            yield identifier, text, by_id[identifier]
        elif text and len(by_text.get(text.lower(), ())) == 1:
            yield identifier, text, next(iter(by_text[text.lower()]))


def match(found, definitions):
    return {href for _, _, href in match_each(found, definitions)}


def kinds(diff, old_source, definitions):
    """Label each definition the removed rule finds: "changed" (removed or renamed) or "edited".

    "edited" means the added lines define the same term again, with the same id if it had one, so
    links to it keep working. This only labels results. It does not change which definitions are found.
    """
    added = "\n".join(line[1:] for line in diff.split("\n") if line.startswith("+") and not line.startswith("+++"))
    again = [_dfn(m.group(1), m.group(2)) for m in DFN.finditer(added)]
    ids = {identifier for identifier, _ in again if identifier}
    texts = {text.lower() for _, text in again if text}
    found = {}
    for change in changed_positions(diff):
        lines = old_source(change["path"]).split("\n")
        for identifier, text, href in match_each(removed_definitions(lines, change), definitions):
            kept = text.lower() in texts and (not identifier or identifier in ids)
            if found.get(href) != "changed":
                found[href] = "edited" if kept else "changed"
    return found


def extract(diff, old_source, definitions):
    """Return (matched hrefs, rule used). ``old_source(path)`` returns the file as it was before the change."""
    sources = [(change, old_source(change["path"]).split("\n")) for change in changed_positions(diff)]
    for rule, find in (("removed", removed_definitions), ("enclosing", enclosing_definitions)):
        matched = match([d for change, lines in sources for d in find(lines, change)], definitions)
        if matched:
            return sorted(matched), rule
    return [], "none"
