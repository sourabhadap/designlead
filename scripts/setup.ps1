# One-step setup for Windows (PowerShell 5.1+ or PowerShell 7). From the project folder run:
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Add -AI to also install the optional Claude features.
param([switch]$AI)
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

Write-Host ""
Write-Host "Done. Try:" -ForegroundColor Green
Write-Host "  uv run designlead dashboard     # then open http://localhost:8090"
