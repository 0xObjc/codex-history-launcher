#!/bin/zsh
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="Codex History Launcher"
APP_PATH="$PROJECT_ROOT/dist/$APP_NAME.app"
RUNNER_PATH="$PROJECT_ROOT/scripts/run_launcher.sh"
APPLESCRIPT_PATH="$PROJECT_ROOT/scripts/launcher.applescript"

mkdir -p "$PROJECT_ROOT/dist"
chmod +x "$RUNNER_PATH"

cat > "$APPLESCRIPT_PATH" <<OSA
set projectRoot to POSIX path of "$(cd "$PROJECT_ROOT" && pwd)"
set runnerPath to projectRoot & "/scripts/run_launcher.sh"
do shell script "/bin/zsh -lic " & quoted form of runnerPath
OSA

rm -rf "$APP_PATH"
osacompile -o "$APP_PATH" "$APPLESCRIPT_PATH"

defaults write "$APP_PATH/Contents/Info" LSUIElement -bool false >/dev/null 2>&1 || true

echo "built: $APP_PATH"
