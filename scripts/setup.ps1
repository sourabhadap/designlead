# One-step setup for Windows (PowerShell 5.1+ or PowerShell 7, e.g. inside Windows Terminal). From the project folder:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1             core only
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -AI         also the optional Claude features
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Deploy     also the Netlify CLI for `designlead publish`
# Switches can be combined. Safe to re-run: it never overwrites designlead.toml or the database.
# No WSL or bash needed: everything runs natively in PowerShell.
param([switch]$AI, [switch]$Deploy)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Invoke-Step([string]$What, [scriptblock]$Cmd) {
    & $Cmd
    if ($LASTEXITCODE -ne 0) { Write-Host "Setup failed while trying to $What." -ForegroundColor Red; exit 1 }
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv (Python package manager from astral.sh)..."
    Invoke-Step "install uv" { powershell -NoProfile -ExecutionPolicy Bypass -c "irm https://astral.sh/uv/install.ps1 | iex" }
    # Make uv usable in this window without reopening it.
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Host "uv was installed but isn't on PATH yet. Close this window, open a new PowerShell, and run the script again."
        exit 1
    }
}

# uv downloads the right Python (see .python-version) if you don't have it.
if ($AI) { Invoke-Step "install dependencies" { uv sync --extra ai } }
else     { Invoke-Step "install dependencies" { uv sync } }
Invoke-Step "create the config and database" { uv run designlead init }

if ($Deploy) {
    if (Get-Command netlify -ErrorAction SilentlyContinue) {
        Write-Host "Netlify CLI already installed."
    } elseif (Get-Command npm -ErrorAction SilentlyContinue) {
        Write-Host "Installing the Netlify CLI..."
        Invoke-Step "install the Netlify CLI" { npm install -g netlify-cli }
    } else {
        Write-Host "To deploy the website you need Node.js (https://nodejs.org, LTS, or: winget install OpenJS.NodeJS.LTS)," -ForegroundColor Yellow
        Write-Host "then open a new PowerShell window and run: npm install -g netlify-cli" -ForegroundColor Yellow
    }
}

Write-Host ""
Write-Host "Done. Next:" -ForegroundColor Green
Write-Host "  1. Edit designlead.toml (notepad designlead.toml): [business] name, owner, whatsapp (with 91), city, portfolio_url"
Write-Host "  2. uv run designlead dashboard     # leads UI at http://localhost:8090"
Write-Host "  3. uv run designlead kit           # build your website into kit\site"
if ($Deploy) { Write-Host "  4. netlify login, then: uv run designlead publish" }
Write-Host "Guides: docs\setup.md, docs\website.md, docs\deploy.md"
