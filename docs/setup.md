# Setup

designlead runs natively on **Windows, macOS and Linux**. You need about 10 minutes and no Python knowledge:
[uv](https://docs.astral.sh/uv/) installs the right Python for you.

## Windows

Use **PowerShell**. Windows Terminal opens PowerShell by default, so that works too.

> **Do I need WSL or Linux commands?** No. Windows Terminal is a window for shells; its default shell, PowerShell,
> is not Linux, so commands like `cp`, `sh` or `export` won't work there. You don't need them: every designlead
> command (`uv`, `designlead`, `npm`, `netlify`) runs natively in PowerShell. WSL (Ubuntu inside Windows) also
> works; inside WSL follow the macOS/Linux steps instead.

1. Get the code. With Git (`winget install Git.Git`):

   ```powershell
   git clone https://github.com/sourabhadap/designlead
   cd designlead
   ```

   Without Git: on GitHub click **Code > Download ZIP**, unzip it, then open PowerShell in that folder
   (in File Explorer, right-click the folder > **Open in Terminal**).

2. Run the setup script. It installs uv if needed, installs designlead and creates your config:

   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Deploy
   ```

   Add `-AI` for the optional Claude features. `-Deploy` installs the Netlify CLI for publishing your website; it
   needs Node.js, and the script tells you if it's missing (`winget install OpenJS.NodeJS.LTS`, then open a new
   PowerShell window and run the script again).

3. Edit your details:

   ```powershell
   notepad designlead.toml
   ```

## macOS and Linux (and WSL)

```bash
git clone https://github.com/sourabhadap/designlead
cd designlead
sh scripts/setup.sh --deploy
```

Add `--ai` for the Claude features. For `--deploy` you need Node.js (`brew install node` on macOS, or your package
manager / https://nodejs.org). Then edit `designlead.toml` in any editor.

## Already have uv?

```bash
uv sync                      # add --extra ai for the Claude features
uv run designlead init       # creates designlead.toml and designlead.db; never overwrites them
```

## Fill in designlead.toml

The minimum for the website and the outreach kit:

```toml
[business]
name = "Your Studio"
owner = "Your Name"
whatsapp = "919876543210"     # digits with country code (91 for India), no + or spaces
city = "Dombivli"
portfolio_url = "https://instagram.com/your_studio"

[targeting]
service_areas = ["dombivli", "kalyan", "thane"]
priority_areas = ["dombivli", "kalyan"]   # shown on the website as the areas you serve
```

Every other setting, with its default and an explanation, is in `src/designlead/defaults/profile.toml`. A ready
config for Kalyan, Dombivli and Thane is in `examples/kalyan-dombivli-thane.toml`
(copy it: `Copy-Item examples\kalyan-dombivli-thane.toml designlead.toml` on Windows,
`cp examples/kalyan-dombivli-thane.toml designlead.toml` elsewhere).

## Check it works

```bash
uv run pytest -q             # the test suite (installed by uv sync)
uv run designlead dashboard  # leads UI at http://localhost:8090
uv run designlead kit        # builds your website into kit/site
```

Next: [make the website yours](website.md), then [put it live](deploy.md).

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv` not found right after installing it | Close the terminal, open a new one, run the script again. |
| PowerShell says running scripts is disabled | Use the exact command above (`-ExecutionPolicy Bypass` applies to that one run only). |
| `designlead` not found | Prefix commands with `uv run`, or activate the environment: `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate`. |
| Odd characters in Windows output | Use Windows Terminal, or run `chcp 65001` once in the old console. |
| Port 8090 already in use | `uv run designlead dashboard --port 8091` |
| AI commands stopped working after re-running setup | `uv sync` without `--extra ai` removes the Claude packages. Run the script again with `--ai` / `-AI`, or `uv sync --extra ai`. |
