# Graph Engineering as a per-project skill

A setup manual for the stack described in [Noisy's "Stop prompting AI tools one by
one. Graph Engineering connects them all"](https://x.com/noisyb0y1/status/2085360583499485654) —
rebuilt on what Claude Code actually ships in August 2026, with the source's
citations checked.

This is the reasoning behind the plugin in this folder. For installation only,
[`README.md`](./README.md) is shorter and enough — start there.

Nothing in this folder is active configuration for `harness-core` itself; it is
a self-contained plugin that happens to be hosted here.

> **Name collision warning.** This repo's `skills/*.md` is the *harness* skill
> registry — application domain data, not Claude Code config. Claude Code skills
> live in `.claude/skills/<name>/SKILL.md`. Do not cross the two.

---

## 1. What the source argues

The article stacks four layers and claims they compound:

| Layer | Claim |
| ----- | ----- |
| **1. Claude Code context files** | `AGENTS.md` + `CLAUDE.md` + skills + a state file mean you never re-explain the project. |
| **2. Loop Engineering** | Stop prompting; write loops that find work, run it, check the result, and repeat. `/goal` and `/loop`. |
| **3. Graph Engineering** | A knowledge graph of `subject → predicate → object` triples is the memory layer. Every tool starts with what every other tool learned. |
| **4. Model routing** | Route cheap work to a cheap model, hard work to an expensive one; use subagents with different models to review each other. |

The load-bearing idea is layer 3, and it is a good one: **prose memory does not
answer "what breaks if I change this."** A triple store does, because the
relationship is the record rather than something to be re-derived from
paragraphs. That is worth building.

The article's build order is also right and worth keeping verbatim: *get one
manual run reliable → turn it into a skill → wrap it in a loop with a stop
condition → only then put it on a schedule.* Scheduling something you have not
made reliable by hand is how loops burn money overnight.

## 2. Citation check

Three of the article's four headline citations do not support what they are
cited for. This matters because the numbers are the reason to build the thing.

| Article's claim | What the source actually says |
| --- | --- |
| "Microsoft GraphRAG proved it: 18% higher accuracy, 85% lower token cost" — cited to `arxiv.org/abs/2603.22528` | That arXiv ID is [ChatP&ID (Alimin & Schweidtmann, Mar 2026)](https://arxiv.org/abs/2603.22528) — graph retrieval over **piping-and-instrumentation engineering diagrams**. The 18% / 85% figures are that paper's, measured against feeding raw diagram images to a model. They are not Microsoft's, and they are not about code. |
| "Microsoft GraphRAG" | The real paper is [From Local to Global (arXiv 2404.16130)](https://arxiv.org/abs/2404.16130). It reports gains in answer **comprehensiveness and diversity** on global sensemaking questions over ~1M-token corpora. It does not publish an "18% accuracy / 85% cost" result. |
| "Stanford scaling laws compared 26 open models: smaller model + good graph beats larger model without graph, every time" — cited to `arxiv.org/abs/2505.16276` | That paper is [*How do Scaling Laws Apply to Knowledge Graph Engineering Tasks?* (Heim, Meyer, Schröder, Frey, Dengel)](https://arxiv.org/abs/2505.16276) — DFKI and InfAI Leipzig, not Stanford. It concludes scaling laws **generally do hold** for these tasks, with ceiling effects that make smaller models *cost-effective* on some of them. That is close to the opposite of the claim. |
| "Brian Cherny, head of Claude Code" on loops | The quote is real; the name is **Boris Cherny**. ([source](https://x.com/PawelHuryn/status/2069363303952818474)) |

The "$40,000 a month" framing and the Higgsfield/Seedance 2.5 sections are
promotional; the article is an ad for a video-generation product with an
engineering essay wrapped around it. **Build the graph because it answers
questions prose can't, not because of those numbers.**

## 3. Corrections to the mechanics

The article's technical picture is a few releases stale:

- **`.claude/agents/` model routing is native.** The article routes through
  [Claude Code Router](https://github.com/musistudio/claude-code-router), a
  third-party proxy. You do not need it for Claude models — subagents and skills
  take `model:` and `effort:` directly in frontmatter. The router's actual
  purpose is pointing Claude Code at *non-Anthropic* models.
- **The effort dial has five levels, not three:** `low`, `medium`, `high`,
  `xhigh`, `max`. `xhigh` is Claude Code's default for coding work, and on
  Opus 5 `low`/`medium` are unusually strong — sweep before assuming you need
  the top of the ladder.
- **Pricing** (per 1M tokens, input/output): Haiku 4.5 $1/$5 · Sonnet 5 $3/$15 ·
  Opus 5 $5/$25 · Fable 5 $10/$50. The article's table omits Haiku, which is the
  right model for the explorer role it describes.
- **Skills replaced custom commands.** `.claude/commands/foo.md` still works,
  but `.claude/skills/foo/SKILL.md` is the current form and is the only one that
  supports supporting files, `context: fork`, and per-skill model/effort.
- **Neo4j on day 5 is premature** for almost every project. See tiers below.

---

## 4. Setup

### Step 0 — pick a tier

| Tier | Store | Use when |
| ---- | ----- | -------- |
| **0 (default)** | `.claude/graph/triples.jsonl` + `graph.py` | Always start here. Zero dependencies, git-versioned, reviewable in a PR diff, works in cloud sessions and CI. Comfortable to several hundred triples. |
| **1** | MCP memory server backed by a local JSON file | You want the model to read/write the graph as tool calls instead of shell commands. |
| **2** | Neo4j or Memgraph via MCP ([Neo4j's MCP integrations](https://neo4j.com/developer/genai-ecosystem/model-context-protocol-mcp/)) | Thousands of triples, multi-repo graphs, or you need real Cypher — multi-hop path queries, centrality, temporal filtering. |

Tier 0 is not a toy stepping stone. A triple store *is* a knowledge graph; what
Tier 2 buys is a query language, not a data model. Most projects never need it,
and a graph you can read in a `git diff` is one the team will actually trust.

### Step 1 — install the skill

Three distribution paths, covering different execution environments. Full
commands are in [`README.md`](./README.md); this is how to choose.

**A. Plugin + marketplace — a team, versioned.** One catalog, one install line,
updates by `git push`. The right default when more than one person works on
these repos:

```
/plugin marketplace add therenansimoes/harness-core
/plugin install project-graph@renan-tools
```

The catalog lives at the repo **root** (`.claude-plugin/marketplace.json`) —
that location is fixed by Claude Code — and points at `./claude-project-graph`.
Plugin skills are namespaced: `/project-graph:project-graph`.

**B. Personal — every project on your machine.** `./install.sh` copies the skill
and subagents into `~/.claude/` and merges the hook into your `settings.json`.
Simplest, and invisible to teammates and to cloud sessions.

**C. Committed to the project — required for anything unattended.** Cloud
sessions and [routines](https://code.claude.com/docs/en/routines) do **not**
read `~/.claude/skills/` from your machine. `./install.sh --project` writes into
the repo's `.claude/`; commit the result.

Most teams want **A for humans and C for automation**, and that is not
redundant — they cover different execution environments.

### Step 2 — seed the graph

An empty graph never gets used; the first session finds nothing and stops
asking. Seed it in one pass, then let it grow by accretion. Ask Claude:

> Map the top-level components of this repo and the dependencies between them.
> Use the explorer subagent. Then write the resulting triples with
> `graph.py add`, one per real dependency, each with a `--src` pointing at the
> file that proves it. Stop at about twenty triples — structure only, no
> speculation.

Twenty structural triples is the target. Causal facts (`root cause`, `breaks`)
should not be seeded — they only mean anything once someone has actually paid to
learn them.

```bash
git add .claude/graph/triples.jsonl
git commit -m "Seed project knowledge graph"
```

### Step 3 — surface the graph at session start

Without this the graph is opt-in and gets forgotten. The hook prints a digest
into context at session start for a few dozen tokens. All three install paths
set it up for you; the placement differs and is worth knowing:

- **Plugin install:** ships as `hooks/hooks.json` at the plugin root and is
  picked up automatically.
- **`install.sh`:** merges the same object into the `hooks` key of your
  `settings.json`. Standalone hooks live in `settings.json` — there is no
  `.claude/hooks/hooks.json` outside a plugin.

The command is a `|| true` one-liner, so a missing graph or missing `python3`
degrades to silence rather than a broken session.

### Step 4 — subagents, and routing without a proxy

Both subagents install with the skill. They are ordinary files in
`.claude/agents/` (or the plugin's `agents/`), so edit them freely:

| Agent | Model | Effort | Why |
| ----- | ----- | ------ | --- |
| `explorer` | `haiku` | `low` | Mapping is search and summarize. Reading is the cost; reasoning is not. |
| *(main thread)* | Opus 5 | `xhigh` | Planning and implementation. Leave this on your session model. |
| `reviewer` | `fable` | `high` | Different model, different blind spots. |

The reviewer being a *different model* is the point, and the article gets this
right: a model that just wrote the code grades its own work generously. There is
no implementer subagent in this set on purpose — implementation belongs on the
main thread where the conversation context lives.

Opus 5 delegates to subagents more readily than its predecessors did. If you see
it spawning workers for jobs it could finish in three tool calls, cap it in
`CLAUDE.md` rather than deleting the agents.

### Step 5 — loops, in the order that doesn't blow up

`/goal` sets a persistent objective and keeps working until an **independent
completion-checker** verifies the condition; `/loop` re-runs work on an
interval. Follow the article's build order strictly:

1. **Get one manual run reliable.** Do the task by hand in a session. Watch what
   it gets wrong.
2. **Turn it into a skill.** Now the steps are fixed and cheap to invoke.
3. **Wrap it in `/goal` with a verifiable stop condition.** A condition is
   verifiable if a *command* can decide it — `pytest -q` exits zero, a file
   exists, a count is zero. "The code is clean" is not a stop condition and will
   loop until your budget is gone.
4. **Only then schedule it** with `/loop` or a routine.

Two guardrails the article omits:

- **Bound the spend.** Unattended loops need a ceiling. Give the goal an
  explicit iteration or budget limit, and prefer `effort: medium` in loop skills
  — most loop iterations are mechanical.
- **Set `disallowedTools: AskUserQuestion`** in any skill meant to run
  unattended. A background loop that stops to ask a question is a loop that
  silently stopped.

Loops and the graph close on each other: a loop that finds a root cause should
write it as a triple, so the *next* iteration starts knowing it. Without the
write-back, a loop rediscovers the same failure every night.

The article's metric — **cost per accepted change**, with 50% acceptance as the
floor below which the loop costs more than it saves — is a sound way to decide
whether to keep one running.

### Step 6 — the per-new-project checklist

Once the plugin is installed (path A), the skill, subagents, and hook are
already present in every project. Standing up a new repo is then:

```bash
# 1. Context files (once per repo)
claude          # then: /init      → writes CLAUDE.md

# 2. Seed the graph  (Step 2 prompt above)

# 3. Commit — the graph is a shared asset
git add .claude/graph CLAUDE.md && git commit -m "Bootstrap project graph"
```

If the repo also runs unattended work, add path C so cloud sessions and routines
see the skill too:

```bash
git clone https://github.com/therenansimoes/harness-core.git /tmp/pg
/tmp/pg/claude-project-graph/install.sh --project
git add .claude && git commit -m "Vendor project-graph for cloud sessions"
```

`CLAUDE.md` holds facts that are true every session and cheap to state.
The graph holds relationships that are expensive to derive. When a section of
`CLAUDE.md` grows into a procedure, it wants to be a skill; when it grows into a
web of "X depends on Y," it wants to be triples.

---

## 5. Upgrading to Tier 2

Move when you have a real query you cannot answer, not when you hit a triple
count. The signals:

- You want multi-hop paths — "every path from the API layer to the billing DB."
- You want ranking — "which component has the highest betweenness," i.e. what
  breaks the most when it changes.
- You want time — "what did we believe about this in March."
- The graph spans repos.

Then add a graph MCP server ([Neo4j Labs' memory servers](https://neo4j.com/developer/genai-ecosystem/model-context-protocol-mcp/),
[`mcp-neo4j-memory`](https://pypi.org/project/mcp-neo4j-memory/), or Memgraph),
and replay `triples.jsonl` into it — the JSONL is a clean import source, one
`MERGE` per line. Keep the JSONL as the git-visible source of truth even after
the database is live; it is what makes graph changes reviewable.

## 6. What to skip

- **Neo4j on day 5** — Tier 0 first. You will learn what your predicates should
  be by using them, and renaming a predicate in a JSONL file is `sed`.
- **Claude Code Router**, unless you are routing to non-Anthropic models.
- **The article's day-by-day 7-day plan.** Days 1–4 (context files, skills,
  subagents, GitHub MCP) are fine; day 5 is premature and day 7 is the ad.
- **Recording everything.** The failure mode of a knowledge graph is not being
  too small, it is becoming a landfill nobody trusts. Prune.

## 7. Files in this folder

This folder is a complete Claude Code plugin — the layout below is the one
Claude Code expects, so it loads as-is with `--plugin-dir` or from a marketplace.

```
claude-project-graph/
├── README.md                        install instructions — the link you share
├── MANUAL.md                        this document
├── install.sh                       no-marketplace installer (user or project scope)
├── marketplace.example.json         catalog for when this moves to its own repo
├── .claude-plugin/plugin.json       plugin manifest
├── skills/project-graph/
│   ├── SKILL.md                     when to read and write the graph
│   ├── reference/schema.md          predicates, record shape, query recipes
│   └── scripts/graph.py             the triple store (stdlib only)
├── agents/{explorer,reviewer}.md    subagents with model routing
└── hooks/hooks.json                 SessionStart digest
```

The marketplace catalog that makes `/plugin marketplace add` work is the one
file that cannot live here — Claude Code only reads it from a repo root, so it
sits at `harness-core/.claude-plugin/marketplace.json` and points back at this
folder.

## Sources

- [Noisy, "Stop prompting AI tools one by one. Graph Engineering connects them all"](https://x.com/noisyb0y1/status/2085360583499485654) — the article this manual responds to
- [Boris Cherny on loop engineering](https://x.com/PawelHuryn/status/2069363303952818474)
- [Edge et al., *From Local to Global: A Graph RAG Approach to Query-Focused Summarization* (arXiv 2404.16130)](https://arxiv.org/abs/2404.16130)
- [Alimin & Schweidtmann, *GraphRAG for Engineering Diagrams: ChatP&ID* (arXiv 2603.22528)](https://arxiv.org/abs/2603.22528)
- [Heim et al., *How do Scaling Laws Apply to Knowledge Graph Engineering Tasks?* (arXiv 2505.16276)](https://arxiv.org/abs/2505.16276)
- [Claude Code — Skills](https://code.claude.com/docs/en/skills) · [Subagents](https://code.claude.com/docs/en/sub-agents) · [Plugins](https://code.claude.com/docs/en/plugins)
- [Neo4j MCP integrations](https://neo4j.com/developer/genai-ecosystem/model-context-protocol-mcp/) · [`mcp-neo4j-memory`](https://pypi.org/project/mcp-neo4j-memory/)
- [`/goal` and `/loop` for autonomous runs](https://www.mindstudio.ai/blog/claude-code-goal-loop-commands-autonomous-tasks)
