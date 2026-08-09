# Graph schema and query recipes

Loaded on demand by `SKILL.md`. Keep it here rather than inline so the skill
body stays cheap.

## Record shape

One JSON object per line in `.claude/graph/triples.jsonl`:

```json
{"id":"35308f1f18e7","s":"AuthService","p":"depends on","o":"Redis Cache","src":"src/auth/service.py:42","conf":1.0,"ts":"2026-08-09T14:02:11Z"}
```

| Field  | Meaning                                                                 |
| ------ | ----------------------------------------------------------------------- |
| `id`   | First 12 hex of `sha256(s\0p\0o)`. Same triple always gets the same id.  |
| `s`    | Subject — a component, file, commit, decision, symptom.                  |
| `p`    | Predicate — from the standard set below.                                 |
| `o`    | Object — what the subject relates to.                                    |
| `src`  | Provenance: `file:line`, `PR #418`, `git sha`, `loop run 47`.            |
| `conf` | 0–1. Use below 1.0 for inference you have not directly verified.         |
| `ts`   | UTC write time.                                                          |

The store is append-only. A repeated triple is a no-op; a tombstone
(`"deleted": true`) retires one. The reader keeps the last record per `id`, so
history stays readable with `git log -p` while queries see only live facts.

## Standard predicates

### Code layer — how the system is wired

| Predicate    | Subject → Object            | Example                                        |
| ------------ | --------------------------- | ---------------------------------------------- |
| `depends on` | component → component       | `AuthService --depends on--> Redis Cache`      |
| `calls`      | component → interface       | `Checkout --calls--> POST /v2/charges`         |
| `defines`    | file → symbol               | `src/auth/token.py --defines--> TokenProvider` |
| `tested by`  | component → test            | `TokenProvider --tested by--> tests/test_token.py` |
| `owned by`   | symbol → component          | `TokenProvider --owned by--> AuthService`      |

### Causal layer — what went wrong and why

| Predicate     | Subject → Object        | Example                                                  |
| ------------- | ----------------------- | -------------------------------------------------------- |
| `root cause`  | symptom → cause         | `token refresh 500s --root cause--> TTL below clock skew` |
| `breaks`      | change → component      | `raising cache TTL --breaks--> session pinning`           |
| `fixes`       | change → symptom        | `PR #418 --fixes--> token refresh 500s`                   |
| `regressed by`| component → change      | `login latency --regressed by--> commit abc123`           |

`breaks` is the highest-value relation in the graph — it is the one thing that
is expensive to rediscover and cheap to look up. Query it before every risky
edit.

### Decision layer — why the code looks like this

| Predicate       | Subject → Object      | Example                                             |
| --------------- | --------------------- | --------------------------------------------------- |
| `decided`       | decision → choice     | `session storage --decided--> Redis over Postgres`  |
| `because`       | decision → constraint | `Redis over Postgres --because--> sub-5ms p99 budget` |
| `superseded by` | decision → decision   | `Redis over Postgres --superseded by--> move to DynamoDB` |
| `constrained by`| component → constraint| `Checkout --constrained by--> PCI scope`            |

Record `decided` and `because` as a pair. A decision without its constraint
gets cargo-culted forward long after the constraint is gone.

### Convention layer

| Predicate    | Subject → Object   | Example                                                |
| ------------ | ------------------ | ------------------------------------------------------ |
| `convention` | area → rule        | `API errors --convention--> RFC 7807 problem+json`     |
| `applies to` | rule → scope       | `RFC 7807 problem+json --applies to--> services/*/api` |

## Query recipes

Set `G` to this skill's own `scripts/graph.py` — `.claude/skills/project-graph/`
for a project install, `~/.claude/skills/project-graph/` for a user install, or
the plugin's cached directory for a plugin install. Always run from the repo
root, so the store resolves to `.claude/graph/triples.jsonl`.

```bash
G="python3 <this-skill-dir>/scripts/graph.py"

# Blast radius: what sits downstream of a component I am about to change
$G neighbors "Redis Cache" --depth 2

# Reverse dependencies: who points at this
$G q --o "Redis Cache" --p "depends on"

# Every known breakage before a risky edit
$G q --p "breaks"

# Why is this the way it is
$G q --s "session storage"
$G q --p "because"

# Everything a subsystem touches, as JSON for further processing
$G q --s "/^Auth/" --json

# Recent learning, cheap enough for a session-start hook
$G digest --max 10
```

## Growth guidance

| Graph size        | What it should contain                                              |
| ----------------- | -------------------------------------------------------------------- |
| First 20 triples  | Top-level components and their `depends on` edges. Nothing else.      |
| 20–100            | Add causal facts as you debug, and decisions as you make them.        |
| 100–500           | Add conventions and test mappings. Start pruning stale triples.       |
| Over ~500         | Move to a real graph store with Cypher (see the manual, Tier 2).      |

The file-based store stays fast well past 500 triples; the limit is the
human-and-model attention budget, not the I/O.
