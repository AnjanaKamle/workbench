"""Learning-path Markdown outline format: parse, export, and merge-on-reimport.

Format (every part except the headings is optional):

    # Path Name
    One paragraph description.
    - [Reference label](https://...)

    ## [x] Topic name
    One-line summary.
    - [Label](https://...)

    ### [~] Subtopic name {#explicit-id}

    #### [ ] A part of that subtopic
    ##### [ ] ...and a part of that part (subtopics nest to any depth)

Status markers: `[ ]` not started (also the default with no marker), `[~]` in progress, `[x]` done.
A trailing `{#id}` pins an item's id when it differs from the slug of its name.

`depends_on` links between subtopics have no Markdown form: the outline leaves them out, and a
re-import keeps the ones the path already has (see merge_learning_paths).
"""

from __future__ import annotations

import copy
import re
from typing import Any

from workbench.identity import slugify_name

STATUS_BY_MARKER = {" ": "not_started", "~": "in_progress", "x": "done", "X": "done"}
MARKER_BY_STATUS = {"not_started": " ", "in_progress": "~", "done": "x"}
STATUS_RANK = {"not_started": 0, "in_progress": 1, "done": 2}

_HEADING_RE = re.compile(r"^(#+)\s+(?:\[([ xX~])\]\s*)?(.*?)\s*(?:\{#([a-z0-9-]+)\})?\s*$")
_LINK_RE = re.compile(r"^[-*]\s+\[([^\]]+)\]\(([^)\s]+)\)\s*$")


def _new_item(name: str, marker: str | None, explicit_id: str | None) -> dict[str, Any]:
    return {
        "id": explicit_id or slugify_name(name),
        "name": name[:80],
        "status": STATUS_BY_MARKER.get(marker or " ", "not_started"),
        "summary": "",
        "references": [],
    }


def parse_learning_markdown(text: str, fallback_name: str) -> tuple[dict[str, Any], list[str]]:
    """Parse an outline into a learning path dict (without `updated`) plus warnings.

    `#` is the path, `##` a topic, and every deeper level (`###`, `####`, ...) a subtopic nested
    under the nearest shallower heading above it.
    """
    warnings: list[str] = []
    path: dict[str, Any] = {
        "schema_version": 1,
        "id": "",
        "name": fallback_name[:80],
        "description": "",
        "status": "active",
        "references": [],
        "topics": [],
    }
    texts: dict[int, list[str]] = {}  # id(item) -> free text lines under it
    items: list[dict[str, Any]] = []  # every topic and subtopic, in outline order
    current: dict[str, Any] = path
    # Open headings from the topic down to the current one: (heading level, item)
    stack: list[tuple[int, dict[str, Any]]] = []

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = _HEADING_RE.match(line)
        if heading and heading.group(3):
            hashes, marker, name, explicit_id = heading.groups()
            level = len(hashes)
            if level == 1:
                path["name"] = name[:80]
                current = path
                stack = []
                continue
            current = _new_item(name, marker, explicit_id)
            items.append(current)
            if level == 2:
                current["subtopics"] = []
                path["topics"].append(current)
                stack = [(2, current)]
                continue
            while stack and stack[-1][0] >= level:
                stack.pop()
            if not stack:
                general = _new_item("General", None, None)
                general["subtopics"] = []
                path["topics"].append(general)
                items.append(general)
                stack = [(2, general)]
            parent_level, parent = stack[-1]
            if level > parent_level + 1:
                warnings.append(
                    f"Heading '{name}' skips a level; it is placed directly under '{parent['name']}'"
                )
            parent.setdefault("subtopics", []).append(current)
            stack.append((level, current))
            continue
        link = _LINK_RE.match(line)
        if link:
            label, url = link.groups()
            if url.startswith("https://"):
                current["references"].append({"label": label[:40], "url": url})
            else:
                warnings.append(f"Skipped link '{label}': references must start with https://")
            continue
        texts.setdefault(id(current), []).append(line)

    path["id"] = slugify_name(path["name"])
    path["description"] = " ".join(texts.get(id(path), []))[:500]
    for item in items:
        item["summary"] = " ".join(texts.get(id(item), []))[:300]
    return path, warnings


def _heading(level: str, item: dict[str, Any]) -> str:
    marker = MARKER_BY_STATUS.get(item.get("status", "not_started"), " ")
    suffix = "" if item["id"] == slugify_name(item["name"]) else f" {{#{item['id']}}}"
    return f"{level} [{marker}] {item['name']}{suffix}"


def _body(item: dict[str, Any], text_key: str) -> list[str]:
    lines = [item[text_key]] if item.get(text_key) else []
    lines += [f"- [{ref['label']}]({ref['url']})" for ref in item.get("references") or []]
    return lines


def _export_subtopics(subtopics: list[dict[str, Any]], level: int, lines: list[str]) -> None:
    for sub in subtopics:
        lines += ["", _heading("#" * level, sub), *_body(sub, "summary")]
        _export_subtopics(sub.get("subtopics") or [], level + 1, lines)


def export_learning_markdown(path: dict[str, Any]) -> str:
    """Render a learning path dict in the outline format parse_learning_markdown reads."""
    lines = [f"# {path['name']}", *_body(path, "description")]
    for topic in path.get("topics") or []:
        lines += ["", _heading("##", topic), *_body(topic, "summary")]
        _export_subtopics(topic.get("subtopics") or [], 3, lines)
    return "\n".join(lines) + "\n"


def _merge_references(old: list[dict], new: list[dict]) -> list[dict]:
    seen = {ref["url"] for ref in old}
    return list(old) + [ref for ref in new if ref["url"] not in seen]


def _merge_depends_on(old: list[str], new: list[str]) -> list[str]:
    return list(old) + [dep for dep in new if dep not in old]


def _merge_items(old_items: list[dict], new_items: list[dict], is_topic: bool) -> list[dict]:
    """Merge one list of siblings by id, in the new outline's order, recursing into subtopics."""
    old_by_id = {item["id"]: item for item in old_items}
    merged: list[dict] = []
    # Stubs (see _place_like_old) are merged but keep the old item's place among its siblings
    stubs: dict[str, dict] = {}
    for new in new_items:
        is_stub = bool(new.get("_stub"))
        old = old_by_id.get(new["id"]) if is_stub else old_by_id.pop(new["id"], None)
        if old is None:
            merged.append(new)
            continue
        item = dict(old)
        item["name"] = new["name"]
        if STATUS_RANK.get(new["status"], 0) > STATUS_RANK.get(old.get("status"), 0):
            item["status"] = new["status"]
        if new.get("summary"):
            item["summary"] = new["summary"]
        item["references"] = _merge_references(
            old.get("references") or [], new.get("references") or []
        )
        if new.get("depends_on"):
            item["depends_on"] = _merge_depends_on(old.get("depends_on") or [], new["depends_on"])
        subs = _merge_items(old.get("subtopics") or [], new.get("subtopics") or [], False)
        # Topics always carry the list; a subtopic only once it has parts
        if is_topic or subs or "subtopics" in old:
            item["subtopics"] = subs
        if is_stub:
            stubs[item["id"]] = item
        else:
            merged.append(item)
    # Items missing from the new outline are kept: an outline never deletes progress
    merged.extend(stubs.get(item_id, item) for item_id, item in old_by_id.items())
    return merged


def _index_tree(topics: list[dict]) -> tuple[dict[str, dict], dict[str, str | None]]:
    """(id -> item, id -> parent id or None for a topic) over every topic and subtopic."""
    nodes: dict[str, dict] = {}
    parents: dict[str, str | None] = {}

    def walk(items: list[dict], parent: str | None) -> None:
        for item in items:
            nodes[item["id"]] = item
            parents[item["id"]] = parent
            walk(item.get("subtopics") or [], item["id"])

    walk(topics, None)
    return nodes, parents


def _place_like_old(old_topics: list[dict], new_topics: list[dict]) -> list[dict]:
    """A copy of the new tree in which every item the old tree has sits under its old parent.

    Merging works one sibling list at a time, so an item the outline moved to another parent
    would otherwise be both kept (old place) and added (new place) and the id would repeat.
    The path keeps its structure instead; a missing old parent is added as a bare stub that
    the merge then fills from the old item, leaving it in its old place.
    """
    new_topics = copy.deepcopy(new_topics)
    old_nodes, old_parents = _index_tree(old_topics)
    new_nodes, new_parents = _index_tree(new_topics)

    def children_of(parent_id: str | None) -> list[dict]:
        if parent_id is None:
            return new_topics
        return new_nodes[parent_id].setdefault("subtopics", [])

    def ensure(parent_id: str | None) -> None:
        if parent_id is None or parent_id in new_nodes:
            return
        old = old_nodes[parent_id]
        stub = {
            "id": old["id"],
            "name": old["name"],
            "status": "not_started",
            "subtopics": [],
            "_stub": True,
        }
        grand = old_parents[parent_id]
        ensure(grand)
        children_of(grand).append(stub)
        new_nodes[parent_id] = stub
        new_parents[parent_id] = grand

    for item_id in list(new_parents):
        if item_id not in old_parents or new_parents[item_id] == old_parents[item_id]:
            continue
        node = new_nodes[item_id]
        siblings = children_of(new_parents[item_id])
        siblings[:] = [s for s in siblings if s is not node]
        target = old_parents[item_id]
        ensure(target)
        children_of(target).append(node)
        new_parents[item_id] = target
    return new_topics


def merge_learning_paths(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Merge a re-imported outline into an existing path: statuses only move forward, nothing is dropped.

    Fields the outline does not carry (status, related_projects, depends_on, ...) keep their
    existing values; related_projects and depends_on named by a YAML import are added to the
    existing lists. Subtopics merge at every depth, and an item the outline places under a
    different parent stays where the path has it.
    """
    merged = dict(old)
    old_related = list(old.get("related_projects") or [])
    extra_related = [p for p in new.get("related_projects") or [] if p not in old_related]
    if extra_related:
        merged["related_projects"] = old_related + extra_related
    if new.get("description"):
        merged["description"] = new["description"]
    merged["references"] = _merge_references(
        old.get("references") or [], new.get("references") or []
    )
    old_topics = old.get("topics") or []
    merged["topics"] = _merge_items(
        old_topics, _place_like_old(old_topics, new.get("topics") or []), True
    )
    return merged
