# project-graph — a knowledge graph your Claude Code sessions actually keep

Claude forgets everything between sessions. `CLAUDE.md` fixes that for facts you
can write down once. It does **not** fix the expensive kind of knowledge — *what
depends on what, what broke last time somebody touched this, why it was built
this way.* That knowledge is relationships, and prose can't answer questions
about relationships.

This plugin gives every project an append-only graph of
`subject → predicate → object` facts, plus a skill that teaches Claude to read
it before touching unfamiliar code and write to it after learning something
worth keeping.

```
AuthService      --depends on-->  Redis Cache          [src/auth/service.py:42]
raising cache TTL --breaks-->     session pinning      [PR #418]
session storage  --decided-->     Redis over Postgres
Redis over Postgres --because-->  sub-5ms p99 budget
```

Ask *"what breaks if I change the cache TTL?"* and the answer is a lookup
instead of an afternoon.

**Everything is a plain text file.** The graph is JSONL committed to your repo,
so it shows up in pull requests and you can read it without any tooling. The
store is ~250 lines of Python using only the standard library — no database, no
services, no API keys, nothing to run.

---

## Install

### Option A — plugin (recommended)

Two lines inside Claude Code:

```
/plugin marketplace add therenansimoes/harness-core
/plugin install project-graph@renan-tools
```

Updates later come with `/plugin marketplace update renan-tools`. The skill
lands as `/project-graph:project-graph`.

### Option B — install script

Clone and run. Use this if you want the files in your own `.claude/` where you
can edit them, or if you'd rather not add a marketplace.

```bash
git clone https://github.com/therenansimoes/harness-core.git
cd harness-core/claude-project-graph

./install.sh              # → ~/.claude   (every project on this machine)
./install.sh --project    # → ./.claude   (one repo; commit it for your team)
./install.sh --uninstall  # removes it again, leaves your graph alone
```

Re-running is safe — it replaces its own files and merges the hook into
`settings.json` without duplicating it or disturbing your other settings.

### Option C — try it before committing to anything

```bash
claude --plugin-dir ./claude-project-graph
```

Loads for that session only, changes nothing on disk.

> **Which scope?** `~/.claude` follows you across every project but is invisible
> to teammates — and to cloud sessions and scheduled routines, which don't read
> your machine. If anything runs unattended, or your team should share the
> setup, install into the repo (`--project` or the plugin) and commit it.

---

## What lands on your machine

| Piece | What it does |
| ----- | ------------ |
| `skills/project-graph/` | The skill: when to query the graph, when to write to it, and the standard predicates. Includes `graph.py` and a schema reference Claude loads only when it needs it. |
| `agents/explorer.md` | Maps unfamiliar subsystems. Runs on Haiku at low effort — mapping is reading, not reasoning. |
| `agents/reviewer.md` | Reviews changes against the graph's known breakages. Runs on Fable so it doesn't share the implementer's blind spots. |
| SessionStart hook | Prints a short graph digest at the start of each session, so the graph gets used instead of forgotten. Costs a few dozen tokens. |

Nothing here talks to the network or runs in the background.

## First five minutes

**1. Check it loaded.** Start Claude Code and type `/project-graph`.

**2. Seed it.** An empty graph never gets used — the first session finds nothing
and stops asking. Paste this:

> Map the top-level components of this repo and the dependencies between them.
> Use the explorer subagent. Then write the resulting triples with
> `graph.py add`, one per real dependency, each with a `--src` pointing at the
> file that proves it. Stop at about twenty triples — structure only, no
> speculation.

**3. Commit it.** The graph is a shared asset, not a scratchpad:

```bash
git add .claude/graph/triples.jsonl && git commit -m "Seed project knowledge graph"
```

**4. Use it.** From then on it grows by itself as Claude works. Query it
directly any time:

```bash
G="python3 .claude/skills/project-graph/scripts/graph.py"   # or ~/.claude/... for a user install

$G neighbors "AuthService" --depth 2   # blast radius before a risky change
$G q --p "breaks"                      # everything known to break here
$G q --s "session storage"             # why is it like this
$G stats
```

## Keeping it useful

The failure mode of a knowledge graph is not being too small — it's becoming a
landfill nobody trusts. Record a fact when it took real work to establish and a
future session would otherwise re-derive it. Don't record what the code already
says plainly, and never record secrets or customer data; the graph is committed
and replayed into future contexts verbatim.

`$G stats` shows you when one predicate is taking over. Prune before adding.

## The reasoning behind it

[`MANUAL.md`](./MANUAL.md) is the long version: the four-layer stack this comes
from, a citation check on the article that proposed it (three of its four
headline claims don't survive contact with the sources), how to add autonomous
loops on top with `/goal` and `/loop`, model routing and what it costs, and when
to graduate from a text file to Neo4j.

## Moving this into its own repo

This folder is self-contained, so you can lift it out whenever you want its own
home:

```bash
git clone https://github.com/therenansimoes/harness-core.git
cp -r harness-core/claude-project-graph  ~/project-graph
cd ~/project-graph
mkdir -p .claude-plugin && cp marketplace.example.json .claude-plugin/marketplace.json
git init && git add -A && git commit -m "project-graph"
```

Edit the `owner` field, push, and the install line becomes
`/plugin marketplace add <you>/project-graph`. A marketplace catalog has to sit
at a repo's **root**, which is why it lives at the top of `harness-core` today
rather than inside this folder.
