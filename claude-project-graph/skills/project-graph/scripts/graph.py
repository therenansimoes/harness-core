#!/usr/bin/env python3
"""Tiny append-only triple store for a project knowledge graph.

Storage: .claude/graph/triples.jsonl (one JSON object per line, append-only).
No dependencies beyond the standard library. Safe to commit to git.

Usage:
    graph.py add SUBJECT PREDICATE OBJECT [--src REF] [--conf 0.9]
    graph.py q [--s PAT] [--p PAT] [--o PAT] [--limit N]
    graph.py neighbors NODE [--depth 2] [--limit N]
    graph.py digest [--max N]
    graph.py stats
    graph.py forget --id ID

Matching is case-insensitive substring by default; wrap a pattern in slashes
(/^auth$/) to match it as a regular expression instead.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

DEFAULT_STORE = Path(os.environ.get("PROJECT_GRAPH_STORE", ".claude/graph/triples.jsonl"))


def store_path(args) -> Path:
    return Path(args.store) if getattr(args, "store", None) else DEFAULT_STORE


def load(path: Path) -> list[dict]:
    """Return live triples in insertion order.

    The store is append-only, so a triple can appear more than once (a re-add,
    or a tombstone). The last record for an id wins; if it is a tombstone the
    triple is dropped. Each surviving row carries a `_seq` insertion index so
    callers can order by recency without depending on timestamp resolution.
    """
    if not path.exists():
        return []
    latest: dict[str, dict] = {}
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            print(f"warning: skipping malformed line {lineno}", file=sys.stderr)
            continue
        key = record.get("id") or triple_id(record.get("s", ""), record.get("p", ""), record.get("o", ""))
        record.setdefault("id", key)
        record["_seq"] = lineno
        latest[key] = record
    return [r for r in latest.values() if not r.get("deleted")]


def triple_id(s: str, p: str, o: str) -> str:
    return hashlib.sha256(f"{s}\x00{p}\x00{o}".encode()).hexdigest()[:12]


def matcher(pattern: str | None):
    """Return a predicate for a field pattern. None matches everything."""
    if pattern is None:
        return lambda _value: True
    if len(pattern) > 1 and pattern.startswith("/") and pattern.endswith("/"):
        rx = re.compile(pattern[1:-1], re.IGNORECASE)
        return lambda value: bool(rx.search(value))
    needle = pattern.lower()
    return lambda value: needle in value.lower()


def cmd_add(args) -> int:
    path = store_path(args)
    path.parent.mkdir(parents=True, exist_ok=True)
    tid = triple_id(args.subject, args.predicate, args.object)
    existing = {r.get("id") for r in load(path)}
    if tid in existing and not args.allow_duplicate:
        print(f"exists {tid}")
        return 0
    record = {
        "id": tid,
        "s": args.subject,
        "p": args.predicate,
        "o": args.object,
        "src": args.src or "",
        "conf": args.conf,
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"added {tid}")
    return 0


def cmd_forget(args) -> int:
    """Append a tombstone so history stays intact but the triple stops matching."""
    path = store_path(args)
    rows = load(path)
    target = next((r for r in rows if r.get("id") == args.id), None)
    if target is None:
        print(f"no live triple with id {args.id}", file=sys.stderr)
        return 1
    with path.open("a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {**target, "deleted": True, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                ensure_ascii=False,
            )
            + "\n"
        )
    print(f"forgot {args.id}")
    return 0


def cmd_q(args) -> int:
    rows = load(store_path(args))
    ms, mp, mo = matcher(args.s), matcher(args.p), matcher(args.o)
    hits = [r for r in rows if ms(r.get("s", "")) and mp(r.get("p", "")) and mo(r.get("o", ""))]
    if args.json:
        print(json.dumps(hits[: args.limit], indent=2, ensure_ascii=False))
        return 0
    if not hits:
        print("(no matching triples)")
        return 0
    for r in hits[: args.limit]:
        src = f"  [{r['src']}]" if r.get("src") else ""
        print(f"{r['s']} --{r['p']}--> {r['o']}{src}")
    if len(hits) > args.limit:
        print(f"... {len(hits) - args.limit} more (raise --limit)")
    return 0


def cmd_neighbors(args) -> int:
    rows = load(store_path(args))
    adjacency: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for r in rows:
        adjacency[r["s"]].append((r["p"], r["o"], "out"))
        adjacency[r["o"]].append((r["p"], r["s"], "in"))

    # Seed with every node whose name matches, so partial names work.
    match = matcher(args.node)
    frontier = {n for n in adjacency if match(n)}
    if not frontier:
        print(f"(no node matching {args.node!r})")
        return 0

    seen = set(frontier)
    shown: set[tuple[str, str, str]] = set()
    printed = 0
    for depth in range(1, args.depth + 1):
        next_frontier: set[str] = set()
        for node in sorted(frontier):
            for pred, other, direction in adjacency[node]:
                edge = (node, pred, other) if direction == "out" else (other, pred, node)
                if edge not in shown:
                    shown.add(edge)
                    print(f"{'  ' * (depth - 1)}{edge[0]} --{edge[1]}--> {edge[2]}")
                    printed += 1
                    if printed >= args.limit:
                        print(f"... truncated at --limit {args.limit}")
                        return 0
                if other not in seen:
                    seen.add(other)
                    next_frontier.add(other)
        frontier = next_frontier
        if not frontier:
            break
    return 0


def cmd_digest(args) -> int:
    """Compact, token-cheap summary. Meant for a SessionStart hook."""
    rows = load(store_path(args))
    if not rows:
        print("Project graph: empty. Record facts with scripts/graph.py add.")
        return 0
    by_pred = Counter(r["p"] for r in rows)
    degree = Counter()
    for r in rows:
        degree[r["s"]] += 1
        degree[r["o"]] += 1
    recent = sorted(rows, key=lambda r: (r.get("ts", ""), r.get("_seq", 0)), reverse=True)[: args.max]

    print(f"Project graph: {len(rows)} triples, {len(degree)} nodes.")
    print("Top relations: " + ", ".join(f"{p}({n})" for p, n in by_pred.most_common(6)))
    print("Hub nodes: " + ", ".join(f"{n}({d})" for n, d in degree.most_common(6)))
    print(f"Most recent {len(recent)}:")
    for r in recent:
        print(f"  {r['s']} --{r['p']}--> {r['o']}")
    return 0


def cmd_stats(args) -> int:
    rows = load(store_path(args))
    nodes = {r["s"] for r in rows} | {r["o"] for r in rows}
    preds = Counter(r["p"] for r in rows)
    print(f"store:     {store_path(args)}")
    print(f"triples:   {len(rows)}")
    print(f"nodes:     {len(nodes)}")
    print(f"relations: {len(preds)}")
    for p, n in preds.most_common():
        print(f"  {p}: {n}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="graph.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", help=f"path to the JSONL store (default {DEFAULT_STORE})")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("add", help="append a triple")
    a.add_argument("subject")
    a.add_argument("predicate")
    a.add_argument("object")
    a.add_argument("--src", help="where this fact came from (file:line, PR, run id)")
    a.add_argument("--conf", type=float, default=1.0, help="confidence 0-1")
    a.add_argument("--allow-duplicate", action="store_true")
    a.set_defaults(func=cmd_add)

    q = sub.add_parser("q", help="query triples by pattern")
    q.add_argument("--s")
    q.add_argument("--p")
    q.add_argument("--o")
    q.add_argument("--limit", type=int, default=40)
    q.add_argument("--json", action="store_true")
    q.set_defaults(func=cmd_q)

    n = sub.add_parser("neighbors", help="walk edges out from a node")
    n.add_argument("node")
    n.add_argument("--depth", type=int, default=2)
    n.add_argument("--limit", type=int, default=60)
    n.set_defaults(func=cmd_neighbors)

    d = sub.add_parser("digest", help="compact summary for session start")
    d.add_argument("--max", type=int, default=10)
    d.set_defaults(func=cmd_digest)

    s = sub.add_parser("stats", help="counts by relation")
    s.set_defaults(func=cmd_stats)

    f = sub.add_parser("forget", help="tombstone a triple by id")
    f.add_argument("--id", required=True)
    f.set_defaults(func=cmd_forget)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
