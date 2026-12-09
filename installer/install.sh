#!/usr/bin/env bash
# Job Hunter Lite installer for macOS and Linux. Run from the extracted folder:   ./install.sh
# Installs into ONE folder (default ~/.job-hunter-lite; set JOBHUNTER_LITE_HOME to change it), keeps your own data on
# every re-run (app/.as, app/.env, app/cv, app/outputs, app/digests, app/inbox), then opens the app in your browser.
# Python comes from uv (https://docs.astral.sh/uv), not from the system. Nothing needs administrator rights, except
# optional browser libraries on some Linux distributions (step 5 says so).
# Copyright (c) 2026 Conor Corcoran (HI AI Design). Apache License 2.0: see app/LICENSE.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
JH="${JOBHUNTER_LITE_HOME:-$HOME/.job-hunter-lite}"
APP="$JH/app"; VENV="$JH/venv"; PY="$VENV/bin/python"
CODE_DIRS="asx career pipeline workflows skills skills-for-your-ai web examples docs"
CODE_FILES="launch.pyw daily_jobs_mcp.py product.json requirements.lock requirements.txt LICENSE NOTICE TRADEMARKS.md THIRD-PARTY-NOTICES.md README.md"
ok()   { printf '  \033[32m[ok]\033[0m %s\n' "$1"; }
step() { printf '\n%s\n' "$1"; }
fail() { printf '\n  \033[31m[!!] %s\033[0m\n       %s\n' "$1" "$2" >&2; exit 1; }

echo; echo "  Job Hunter Lite $(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$SRC/app/product.json" 2>/dev/null) - setup"

step "[1/6] Checking this computer"
[ -f "$SRC/app/product.json" ] || fail "Some files are missing next to this script." "Extract the whole download again, then run ./install.sh from the extracted folder."
case "$(uname -s)" in Darwin) OS=mac ;; Linux) OS=linux ;; *) fail "This system is not supported." "Use macOS or Linux here; on Windows use the Windows download." ;; esac
FREE_GB=$(df -Pk "$(dirname "$JH")" | awk 'NR==2 {printf "%.1f", $4/1048576}')
awk "BEGIN{exit !($FREE_GB < 2.5)}" && [ ! -x "$PY" ] && fail "Not enough free disk space." "Job Hunter Lite needs about 2.5 GB free while installing; $FREE_GB GB is free."
ok "$OS, $FREE_GB GB free, install folder $JH"

step "[2/6] uv (installs a private Python)"
if ! command -v uv >/dev/null 2>&1; then
  [ -x "$HOME/.local/bin/uv" ] && export PATH="$HOME/.local/bin:$PATH"
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "  uv is not installed. It is a small, free tool from Astral that installs a private Python for Job Hunter Lite."
  echo "  Official installer: curl -LsSf https://astral.sh/uv/install.sh | sh   (see https://docs.astral.sh/uv)"
  read -r -p "  Install uv now with that command? [y/N] " a
  [ "${a:-}" = "y" ] || [ "${a:-}" = "Y" ] || fail "uv is needed." "Install it with the command above, then run ./install.sh again."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
ok "uv $(uv --version | awk '{print $2}')"

step "[3/6] Copying Job Hunter Lite into its folder (your data there is kept)"
mkdir -p "$APP" "$APP/cv"   # cv/ = where Upload your CV keeps your CV and master CV
for d in $CODE_DIRS; do rm -rf "${APP:?}/$d"; cp -R "$SRC/app/$d" "$APP/$d"; done
for f in $CODE_FILES; do cp "$SRC/app/$f" "$APP/$f"; done
ok "app files in $APP"

step "[4/6] Python and packages (the first time: 3 to 8 minutes)"
export UV_PYTHON_INSTALL_DIR="$JH/python" UV_CACHE_DIR="$JH/cache" UV_PYTHON_PREFERENCE=only-managed UV_NO_CONFIG=1
export PLAYWRIGHT_BROWSERS_PATH="$JH/browsers" CRAWL4_AI_BASE_DIRECTORY="$JH/crawl4ai" ASX_ROOT="$APP" PYTHONIOENCODING=utf-8
mkdir -p "$CRAWL4_AI_BASE_DIRECTORY"
[ -x "$PY" ] || { uv python install 3.12 >/dev/null && uv venv "$VENV" --python 3.12 >/dev/null; } || fail "Python could not be installed." "Check the internet connection and run ./install.sh again."
uv pip sync "$APP/requirements.lock" --python "$PY" >/dev/null || fail "The packages could not be installed." "Check the internet connection and run ./install.sh again; it resumes where it stopped."
ok "Python $("$PY" -c 'import sys; print(sys.version.split()[0])') and pinned packages"

step "[5/6] Built-in browser (reads careers pages)"
"$PY" -m playwright install --only-shell chromium >/dev/null || fail "The built-in browser could not be downloaded." "Check the internet connection (cdn.playwright.dev) and run ./install.sh again."
( cd "$APP" && "$PY" -m workflows.daily_jobs selftest ) || {
  [ "$OS" = linux ] && fail "The built-in browser does not start." "Some Linux systems need extra libraries: run   sudo \"$PY\" -m playwright install-deps chromium   then ./install.sh again."
  fail "The built-in browser does not start." "Run ./install.sh again. If it still fails, see $APP/.as/app.log"; }
[ -f "$APP/.as/memory.db" ] || ( cd "$APP" && "$PY" -m workflows.daily_jobs init >/dev/null )
uv cache clean >/dev/null 2>&1 || true
ok "browser works"

step "[6/6] Start command"
cat > "$JH/start.sh" <<EOF
#!/usr/bin/env bash
# Starts Job Hunter Lite and opens it in your browser.
export PLAYWRIGHT_BROWSERS_PATH="$JH/browsers" CRAWL4_AI_BASE_DIRECTORY="$JH/crawl4ai" ASX_ROOT="$APP" PYTHONIOENCODING=utf-8
cd "$APP" && exec "$PY" launch.pyw
EOF
chmod +x "$JH/start.sh"
if [ "$OS" = linux ] && [ -d "$HOME/.local/share/applications" ]; then
  printf '[Desktop Entry]\nType=Application\nName=Job Hunter Lite\nComment=Your job matches, ranked against your master CV\nExec=%s\nTerminal=false\nCategories=Office;\n' "$JH/start.sh" > "$HOME/.local/share/applications/job-hunter-lite.desktop"
  ok "app menu entry: Job Hunter Lite"
fi
if [ "$OS" = mac ]; then
  printf '#!/usr/bin/env bash\nexec "%s"\n' "$JH/start.sh" > "$HOME/Desktop/Job Hunter Lite.command" && chmod +x "$HOME/Desktop/Job Hunter Lite.command"
  ok "desktop launcher: Job Hunter Lite.command"
fi
ok "start any time with: $JH/start.sh"

echo; printf '  \033[32mJob Hunter Lite is ready. Opening it in your browser...\033[0m\n'
[ "${JOBHUNTER_LITE_NO_LAUNCH:-0}" = 1 ] || "$JH/start.sh"
