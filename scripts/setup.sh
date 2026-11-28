#!/usr/bin/env sh
# One-step setup for macOS and Linux (and WSL). From the project folder:
#   sh scripts/setup.sh            core only
#   sh scripts/setup.sh --ai       also the optional Claude features
#   sh scripts/setup.sh --deploy   also the Netlify CLI, to put the website live with `designlead publish`
# Flags can be combined. Safe to re-run: it never overwrites designlead.toml or the database.
set -e
cd "$(dirname "$0")/.."

AI=0; DEPLOY=0
for arg in "$@"; do
  case "$arg" in
    --ai) AI=1 ;;
    --deploy) DEPLOY=1 ;;
    *) echo "Unknown option: $arg (use --ai and/or --deploy)"; exit 1 ;;
  esac
done

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv (Python package manager from astral.sh)..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  PATH="$HOME/.local/bin:$PATH"
fi

# uv downloads the right Python (see .python-version) if you don't have it.
if [ "$AI" = 1 ]; then uv sync --extra ai; else uv sync; fi
uv run designlead init

if [ "$DEPLOY" = 1 ]; then
  if command -v netlify >/dev/null 2>&1; then
    echo "Netlify CLI already installed."
  elif command -v npm >/dev/null 2>&1; then
    echo "Installing the Netlify CLI..."
    npm install -g netlify-cli
  else
    echo "To deploy the website you need Node.js (https://nodejs.org, LTS) and then: npm install -g netlify-cli"
  fi
fi

echo
echo "Done. Next:"
echo "  1. Edit designlead.toml: [business] name, owner, whatsapp (with 91), city, portfolio_url"
echo "  2. uv run designlead dashboard     # leads UI at http://localhost:8090"
echo "  3. uv run designlead kit           # build your website into kit/site"
if [ "$DEPLOY" = 1 ]; then
  echo "  4. netlify login, then: uv run designlead publish"
fi
echo "Guides: docs/setup.md, docs/website.md, docs/deploy.md"
