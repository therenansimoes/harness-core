#!/usr/bin/env bash
# Install project-graph as plain Claude Code configuration (no plugin, no marketplace).
#
#   ./install.sh              install into ~/.claude        (every project on this machine)
#   ./install.sh --project    install into ./.claude        (this repo only; commit it)
#   ./install.sh --uninstall  remove whatever was installed, at the same scope
#
# Copies the skill and subagents, then merges the SessionStart digest hook into
# settings.json. Safe to re-run: every step is idempotent.

set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCOPE="user"
ACTION="install"

for arg in "$@"; do
  case "$arg" in
    --project)   SCOPE="project" ;;
    --user)      SCOPE="user" ;;
    --uninstall) ACTION="uninstall" ;;
    -h|--help)   sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \?//'; exit 0 ;;
    *) echo "unknown option: $arg (try --help)" >&2; exit 2 ;;
  esac
done

if [ "$SCOPE" = "project" ]; then
  TARGET="$PWD/.claude"
  GRAPH_SCRIPT='.claude/skills/project-graph/scripts/graph.py'
else
  TARGET="$HOME/.claude"
  GRAPH_SCRIPT="$HOME/.claude/skills/project-graph/scripts/graph.py"
fi

HOOK_CMD="test -f .claude/graph/triples.jsonl && python3 ${GRAPH_SCRIPT} digest --max 8 || true"
SETTINGS="$TARGET/settings.json"

command -v python3 >/dev/null || { echo "error: python3 is required" >&2; exit 1; }

merge_settings() {
  local mode="$1"
  python3 - "$SETTINGS" "$HOOK_CMD" "$mode" <<'PY'
import json, os, sys

path, hook_cmd, mode = sys.argv[1], sys.argv[2], sys.argv[3]
data = {}
if os.path.exists(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read().strip()
    if text:
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            sys.exit(f"error: {path} is not valid JSON ({exc}); fix it and re-run")

hooks = data.setdefault("hooks", {})
entries = hooks.setdefault("SessionStart", [])

def is_ours(entry):
    return any(
        "project-graph/scripts/graph.py" in h.get("command", "")
        for h in entry.get("hooks", [])
        if isinstance(h, dict)
    )

# Drop any prior version of our hook, then re-add if installing.
entries[:] = [e for e in entries if not is_ours(e)]
if mode == "install":
    entries.append({"hooks": [{"type": "command", "command": hook_cmd}]})

# Leave no empty scaffolding behind on uninstall.
if not entries:
    hooks.pop("SessionStart", None)
if not hooks:
    data.pop("hooks", None)

os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w", encoding="utf-8") as fh:
    json.dump(data, fh, indent=2)
    fh.write("\n")
print(f"  {'merged' if mode == 'install' else 'removed'} SessionStart hook in {path}")
PY
}

if [ "$ACTION" = "uninstall" ]; then
  echo "Removing project-graph from $TARGET"
  rm -rf "$TARGET/skills/project-graph"
  rm -f "$TARGET/agents/explorer.md" "$TARGET/agents/reviewer.md"
  echo "  removed skill and subagents"
  [ -f "$SETTINGS" ] && merge_settings uninstall
  echo "Done. Your graph at .claude/graph/triples.jsonl was left untouched."
  exit 0
fi

echo "Installing project-graph into $TARGET"
mkdir -p "$TARGET/skills" "$TARGET/agents"
rm -rf "$TARGET/skills/project-graph"
cp -R "$SRC/skills/project-graph" "$TARGET/skills/project-graph"
chmod +x "$TARGET/skills/project-graph/scripts/graph.py"
cp "$SRC/agents/explorer.md" "$SRC/agents/reviewer.md" "$TARGET/agents/"
echo "  installed skill + explorer/reviewer subagents"
merge_settings install

cat <<EOF

Installed. Next:
  1. Start Claude Code and run /project-graph to check it loads.
  2. Seed the graph — see the "Seed the graph" section of MANUAL.md.
  3. Query it any time:
       python3 ${GRAPH_SCRIPT} stats
EOF
