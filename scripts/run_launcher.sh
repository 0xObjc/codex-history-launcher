#!/bin/zsh
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$PROJECT_ROOT/logs"
LOG_PATH="$LOG_DIR/launcher.log"

CODEX_HOME="$HOME/.codex"
FIX_SCRIPT="$CODEX_HOME/scripts/fix_app_history.py"
export PATH="$HOME/.pyenv/shims:$HOME/.pyenv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
PYTHON_BIN=""

mkdir -p "$LOG_DIR"

timestamp() {
  date '+%Y-%m-%d %H:%M:%S'
}

log() {
  printf '[%s] %s\n' "$(timestamp)" "$*" | tee -a "$LOG_PATH"
}

python_supports_websockets() {
  local bin="$1"
  "$bin" - <<'PY' >/dev/null 2>&1
import websockets
PY
}

resolve_python() {
  local candidate
  local candidates=(
    "${PYTHON_BIN:-}"
    "$HOME/.pyenv/shims/python3"
    "$HOME/.pyenv/versions/3.13.4/bin/python3"
    "/opt/homebrew/bin/python3"
    "/usr/local/bin/python3"
    "/usr/bin/python3"
  )

  for candidate in "${candidates[@]}"; do
    [[ -n "$candidate" ]] || continue
    if [[ -x "$candidate" ]] && python_supports_websockets "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done

  if command -v python3 >/dev/null 2>&1; then
    candidate="$(command -v python3)"
    if python_supports_websockets "$candidate"; then
      printf '%s\n' "$candidate"
      return 0
    fi
  fi

  return 1
}

fail() {
  log "ERROR: $*"
  ERROR_MESSAGE="$*" osascript <<'OSA'
display dialog (system attribute "ERROR_MESSAGE") buttons {"OK"} default button "OK" with title "Codex History Launcher" with icon stop
OSA
  exit 1
}

: > "$LOG_PATH"

log "launcher start"

if [[ ! -d /Applications/Codex.app ]]; then
  fail "/Applications/Codex.app not found"
fi

if [[ ! -f "$FIX_SCRIPT" ]]; then
  fail "Missing fix script: $FIX_SCRIPT"
fi

if ! PYTHON_BIN="$(resolve_python)"; then
  fail "No Python with websockets found. Expected pyenv or another Python with websockets installed."
fi

log "using python: $PYTHON_BIN"
log "running history fix script"
if ! "$PYTHON_BIN" -X utf8 "$FIX_SCRIPT" >>"$LOG_PATH" 2>&1; then
  tail_output="$(tail -n 40 "$LOG_PATH" 2>/dev/null || true)"
  osascript <<OSA
display dialog "Codex history fix failed.\n\nSee log:\n$LOG_PATH\n\nLast output:\n$tail_output" buttons {"OK"} default button "OK" with title "Codex History Launcher" with icon stop
OSA
  exit 1
fi

log "history fix succeeded"
osascript <<OSA
display notification "Codex 历史记录补丁已注入" with title "Codex History Launcher"
OSA

exit 0
