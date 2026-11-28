#!/usr/bin/env sh
# One-step setup for macOS and Linux. From the project folder: sh scripts/setup.sh [--ai]
set -e
cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv (Python package manager from astral.sh)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  PATH="$HOME/.local/bin:$PATH"
fi

# uv downloads the right Python (see .python-version) if you don't have it.
if [ "$1" = "--ai" ]; then uv sync --extra ai; else uv sync; fi
uv run designlead init

echo
echo "Done. Try:"
echo "  uv run designlead dashboard     # then open http://localhost:8090"
