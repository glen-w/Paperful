#!/usr/bin/env bash
# Apply paperful twenty ocean-sync to every path in the nightshift cursor (no advance).
#
# Usage:
#   ./scripts/ocean-twenty-backfill-all.sh [summary.jsonl]
# Env:
#   FRESH=1     truncate summary.jsonl (default)
#   FRESH=0     resume: skip paths already logged with exit 0
#   LIVE_LOG=   tee each folder's paperful output (default: sibling .live.log)
set -euo pipefail

PAPERFUL_DIR="${PAPERFUL_DIR:-$HOME/Documents/paperful}"
PAPERFUL="${PAPERFUL_BIN:-$PAPERFUL_DIR/.venv/bin/paperful}"
CURSOR="$PAPERFUL_DIR/state/nightshift-ocean-twenty-cursor.json"
LOG="${1:-$PAPERFUL_DIR/state/ocean-twenty-backfill-$(date -u +%Y-%m-%d).jsonl}"
LIVE_LOG="${LIVE_LOG:-${LOG%.jsonl}.live.log}"
LOCKDIR="$PAPERFUL_DIR/state/ocean-twenty-backfill.lock"
FRESH="${FRESH:-1}"

export PATH="$PAPERFUL_DIR/.venv/bin:$PATH"
export PYTHONUNBUFFERED=1
export COLUMNS=500

if ! mkdir "$LOCKDIR" 2>/dev/null; then
  echo "another backfill holds $LOCKDIR — not starting" >&2
  exit 1
fi
trap 'rmdir "$LOCKDIR" 2>/dev/null || true' EXIT INT TERM

if [ -z "${TWENTY_API_KEY:-}" ] && [ -f "$HOME/.cursor/mcp.json" ]; then
  TWENTY_API_KEY="$("$PAPERFUL_DIR/.venv/bin/python" - "$HOME/.cursor/mcp.json" <<'PY'
import json, sys
from pathlib import Path
raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
hdrs = ((raw.get("mcpServers") or {}).get("twenty") or {}).get("headers") or {}
auth = str(hdrs.get("Authorization") or "")
if auth.lower().startswith("bearer "):
    auth = auth[7:]
print(auth.strip())
PY
)"
  export TWENTY_API_KEY
fi

[ -n "${TWENTY_API_KEY:-}" ] || { echo "TWENTY_API_KEY unset" >&2; exit 1; }
curl -sf -m 10 -o /dev/null "http://127.0.0.1:23119/api/users/0/items?limit=1" || {
  echo "Zotero not reachable" >&2
  exit 1
}

PATHS="$("$PAPERFUL_DIR/.venv/bin/python" - "$CURSOR" <<'PY'
import json, sys
from pathlib import Path
body = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
print("\n".join(body["paths"]))
PY
)"
mapfile -t ALL_PATHS <<<"$PATHS"
TOTAL=${#ALL_PATHS[@]}

DONE_PATHS="$("$PAPERFUL_DIR/.venv/bin/python" - "$LOG" "$FRESH" <<'PY'
import json, sys
from pathlib import Path
log, fresh = sys.argv[1:3]
done: set[str] = set()
if fresh == "0" and Path(log).is_file():
    for line in Path(log).read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if int(row.get("exit", 1)) == 0:
            p = str(row.get("path") or "").strip()
            if p:
                done.add(p)
print("\n".join(sorted(done)))
PY
)"
mapfile -t DONE_ARR <<<"$DONE_PATHS"
DONE_COUNT=0
[ -n "${DONE_ARR[0]:-}" ] && DONE_COUNT=${#DONE_ARR[@]}

if [ "$FRESH" = "1" ]; then
  : >"$LOG"
else
  echo "resume: skipping $DONE_COUNT paths with exit 0"
fi

echo "paths=$TOTAL summary=$LOG live=$LIVE_LOG fresh=$FRESH"
echo "--- $(date -u +%Y-%m-%dT%H:%M:%SZ) backfill start" >>"$LIVE_LOG"

n=0
for coll in "${ALL_PATHS[@]}"; do
  [ -n "$coll" ] || continue
  if [ "$FRESH" = "0" ]; then
    skip=false
    for done in "${DONE_ARR[@]}"; do
      [ "$done" = "$coll" ] || continue
      skip=true
      break
    done
    if $skip; then
      echo "=== skip (done) $coll"
      continue
    fi
  fi
  n=$((n + 1))
  echo "=== $n/$TOTAL $coll"
  echo "--- $(date -u +%Y-%m-%dT%H:%M:%SZ) $coll" >>"$LIVE_LOG"
  out=$(mktemp "${TMPDIR:-/tmp}/ocean-twenty-out.XXXXXX")
  set +e
  (
    cd "$PAPERFUL_DIR"
    "$PAPERFUL" twenty ocean-sync -C "$coll" --apply --yes --no-advance --format json
  ) 2>&1 | tee -a "$LIVE_LOG" >"$out"
  rc=${PIPESTATUS[0]}
  set -e
  "$PAPERFUL_DIR/.venv/bin/python" - "$out" "$coll" "$rc" "$LOG" <<'PY'
import json, sys
from pathlib import Path
out, coll, rc, log = sys.argv[1:5]
text = Path(out).read_text(encoding="utf-8", errors="replace")
blob = None
for line in reversed(text.splitlines()):
    line = line.strip()
    if line.startswith("{") and '"command"' in line:
        try:
            blob = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
summary = (blob or {}).get("summary") or {}
row = {"path": coll, "exit": int(rc), "summary": summary}
if not summary:
    row["stderr_tail"] = text[-1200:]
Path(log).open("a", encoding="utf-8").write(json.dumps(row, ensure_ascii=False) + "\n")
if summary:
    print(
        f"  exit={rc} create={summary.get('create', 0)} enrich={summary.get('enrich', 0)} "
        f"unchanged={summary.get('unchanged', 0)} ambiguous={summary.get('ambiguous', 0)} "
        f"http={summary.get('http_errors', 0)} rows={summary.get('rows', 0)} items={summary.get('items', 0)}"
    )
else:
    print(f"  exit={rc} no-summary (see live log)")
PY
  rm -f "$out"
done

echo "DONE summary=$LOG live=$LIVE_LOG"
echo "--- $(date -u +%Y-%m-%dT%H:%M:%SZ) backfill DONE" >>"$LIVE_LOG"