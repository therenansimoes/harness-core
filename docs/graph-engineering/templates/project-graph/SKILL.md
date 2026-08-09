---
name: project-graph
description: Read and write the project's knowledge graph — the durable record of how this codebase fits together and what past sessions learned. Use before touching unfamiliar code (query dependencies and known breakages first), after finding something durable (a dependency, a root cause, a decision, a convention), and when asked what the project knows about a component. Triggers on "what depends on", "what breaks if", "why is this like this", "remember that", "what did we learn".
allowed-tools: Bash(python3 scripts/graph.py:*) Read Grep Glob
---

# Project knowledge graph

The graph is an append-only triple store at `.claude/graph/triples.jsonl`. Every
fact is `subject --predicate--> object`, so relationships are queryable directly
instead of being buried in prose. It is committed to git: it is a shared project
asset, not a scratchpad.

All commands run from the repo root. `SKILL_DIR` below is this skill's own
directory (`.claude/skills/project-graph/`).

## Read before you write code

Before editing an unfamiliar file or component, query the graph first. It is
cheaper than reading the files and it carries what earlier sessions already
paid to learn.

```bash
python3 $SKILL_DIR/scripts/graph.py neighbors "AuthService" --depth 2
python3 $SKILL_DIR/scripts/graph.py q --o "Redis Cache"      # what points at it
python3 $SKILL_DIR/scripts/graph.py q --p "breaks"           # known breakages
```

Query patterns are case-insensitive substrings. Wrap in slashes for regex:
`--s "/^Auth/"`.

Treat what you find as a lead, not as proof. Facts can go stale. If a triple
contradicts the code in front of you, the code wins — fix the triple (see
Correcting below) and say so.

## Write when you learn something durable

Record a fact when it took real work to establish and a future session would
otherwise re-derive it. Give `--src` whenever you can: a fact without
provenance cannot be re-checked later.

```bash
python3 $SKILL_DIR/scripts/graph.py add \
  "AuthService" "depends on" "Redis Cache" --src "src/auth/service.py:42"

python3 $SKILL_DIR/scripts/graph.py add \
  "token refresh 500s" "root cause" "TTL shorter than clock skew" \
  --src "PR #418" --conf 0.9
```

**Write these:** dependencies between components; root causes of bugs you
actually diagnosed; decisions and the constraint behind them; conventions that
are not obvious from the code; what broke when something changed; where a
subsystem's entry point is.

**Do not write these:** anything already stated plainly in the code, README, or
CLAUDE.md; a restatement of a single diff (git already has it); speculation you
have not verified; anything you would not want a teammate to read six months
from now. A noisy graph is worse than a small one — every triple is re-read at
the start of future sessions.

Never record secrets, tokens, credentials, or customer data. The graph is
committed and replayed into future contexts verbatim.

## Use the standard predicates

Consistency is what makes the graph queryable. Prefer these; add a new
predicate only when none fits, and record it in `reference/schema.md` when you
do.

| Layer        | Predicates                                                    |
| ------------ | ------------------------------------------------------------- |
| Code         | `depends on`, `calls`, `defines`, `tested by`, `owned by`      |
| Causal       | `root cause`, `breaks`, `fixes`, `regressed by`                |
| Decisions    | `decided`, `because`, `superseded by`, `constrained by`        |
| Conventions  | `convention`, `applies to`                                     |

Full schema, worked examples, and query recipes: `reference/schema.md`.

## Correcting and forgetting

Facts decay. When one turns out to be wrong, tombstone it rather than editing
history — the store is append-only so the correction stays auditable:

```bash
python3 $SKILL_DIR/scripts/graph.py q --s "AuthService" --json   # find the id
python3 $SKILL_DIR/scripts/graph.py forget --id 35308f1f18e7
```

Then add the corrected triple. For a decision that was replaced rather than
wrong, keep both and link them with `superseded by`.

## Health

`python3 $SKILL_DIR/scripts/graph.py stats` prints triple and relation counts.
If one predicate dominates, or the count is growing without the graph getting
more useful, prune before adding more.
