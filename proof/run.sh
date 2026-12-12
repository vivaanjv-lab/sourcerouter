#!/usr/bin/env bash
# proof run: one question through one OpenFang agent, all raw artifacts saved.
# usage: run.sh <out_dir> <question_file>
set -u
ROOT=/home/sandbox/standing-sandbox
AGENT=${AGENT_ID:-1a1cf9b3-bf1b-4d8c-9a90-9fbd35dadb60}
OUT="$1"; QF="$2"
mkdir -p "$OUT"
cp "$QF" "$OUT/question.txt"

# clean session so history holds only this run
curl -sS -m 20 -X POST "http://127.0.0.1:4200/api/agents/$AGENT/session/reset" -o "$OUT/session_reset.json" >/dev/null 2>&1

START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
S_MS=$(date +%s%3N)
CODE=$(curl -sS -m 240 -X POST "http://127.0.0.1:4200/api/agents/$AGENT/message" \
  -H 'Content-Type: application/json' \
  --data "$(jq -nc --arg m "$(cat "$QF")" '{message:$m}')" \
  -o "$OUT/response.json" -w '%{http_code}')
E_MS=$(date +%s%3N)
END=$(date -u +%Y-%m-%dT%H:%M:%SZ)
echo "$CODE" > "$OUT/http_code.txt"
jq -n --arg s "$START" --arg e "$END" --argjson ms $((E_MS-S_MS)) '{start_utc:$s,end_utc:$e,wall_clock_seconds:($ms/1000)}' > "$OUT/timing.json"
curl -sS -m 120 "http://127.0.0.1:4200/api/agents/$AGENT/history" -o "$OUT/history.json"
curl -sS -m 60 "http://127.0.0.1:4200/api/agents/$AGENT/session" -o "$OUT/session.json"
echo "done $OUT http=$CODE"
