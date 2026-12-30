#!/data/data/com.termux/files/usr/bin/bash
# bridge_bot_termux.sh — Phase 2 (hash dedup)
# Usage: bridge_bot_termux.sh [--watch] [--force]

set -u

MODE="--once"
FORCE=0
POLL_INTERVAL=2
STATE_FILE="$HOME/.bridge_bot_state"

for arg in "$@"; do
  case "$arg" in
    --watch) MODE="--watch" ;;
    --once)  MODE="--once" ;;
    --force) FORCE=1 ;;
    *) echo "[bot] unknown arg: $arg" >&2 ;;
  esac
done

read_clipboard() { termux-clipboard-get 2>/dev/null || true; }
write_clipboard() { printf '%s' "$1" | termux-clipboard-set 2>/dev/null || true; }

extract_block() {
  local content="$1"
  printf '%s' "$content" | awk '
    /^<<<RUN(:[A-Za-z0-9_-]+)?>>>$/ { inblock=1; buf=""; next }
    /^<<<END>>>$/ { if (inblock) { last=buf; inblock=0 } ; next }
    { if (inblock) buf = buf $0 "\n" }
    END {
      if (last != "") { printf "%s", last; exit 0 }
      exit 1
    }
  '
}

hash_block() {
  local b="$1"
  while [ "${b%$'\n'}" != "$b" ]; do b="${b%$'\n'}"; done
  printf '%s' "$b" | sha256sum | awk '{print $1}'
}

read_last_hash() {
  if [ -f "$STATE_FILE" ]; then
    cat "$STATE_FILE" 2>/dev/null || true
  fi
}

write_last_hash() {
  printf '%s' "$1" > "$STATE_FILE"
}

run_block() {
  local block="$1"
  local tmpfile errfile
  tmpfile="$(mktemp "${TMPDIR:-${PREFIX:-/tmp}/tmp}/bridge_bot.XXXXXX")"
  errfile="$(mktemp "${TMPDIR:-$PREFIX/tmp}/bridge_bot_err.XXXXXX")"
  printf '%s' "$block" > "$tmpfile"

  local stdout stderr exitcode
  stdout="$(bash "$tmpfile" 2>"$errfile")"
  exitcode=$?
  stderr="$(cat "$errfile" 2>/dev/null || true)"
  rm -f "$errfile" "$tmpfile"

  {
    printf 'EXIT: %d\n' "$exitcode"
    printf -- '--- STDOUT ---\n'
    printf '%s' "$stdout"
    printf '\n'
    printf -- '--- STDERR ---\n'
    printf '%s' "$stderr"
    printf '\n'
  }
}

run_once() {
  local content block output h last_h
  content="$(read_clipboard)"
  if ! block="$(extract_block "$content")"; then
    echo "[bot] no block found"
    return 0
  fi
  h="$(hash_block "$block")"
  last_h="$(read_last_hash)"
  if [ "$h" = "$last_h" ] && [ "$FORCE" != "1" ]; then
    echo "[bot] already executed (hash: ${h:0:8}...). Use --force to re-run."
    return 0
  fi
  echo "[bot] block found (hash: ${h:0:8}...), executing..."
  output="$(run_block "$block")"
  write_last_hash "$h"
  write_clipboard "$output"
  echo "[bot] done. output written to clipboard."
}

if [ "$MODE" = "--watch" ]; then
  echo "[bot] watching clipboard every ${POLL_INTERVAL}s (Ctrl+C to stop)"
  while true; do
    run_once
    sleep "$POLL_INTERVAL"
  done
else
  run_once
fi
