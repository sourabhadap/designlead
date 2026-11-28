# Put the website live (free, on Netlify)

The site in `kit/site` is static HTML, so it can be hosted free. These steps use [Netlify](https://www.netlify.com);
the free plan is enough for a studio site (check Netlify's current plan terms for your use).

Only `kit/site` goes online. Your dashboard, database and `designlead.toml` stay on your computer: the dashboard has
no login and the database holds your clients' details.

## First time (about 10 minutes)

1. Build the site:

   ```bash
   uv run designlead kit
   ```

2. Create a free Netlify account and open https://app.netlify.com/drop. Drag the whole **`kit/site` folder**
   (not a single file) onto the page. You get a live address like `random-name-123.netlify.app`.

3. In Netlify open **Site configuration > Change site name** and pick a name, e.g. `yourstudio`. Your site is now
   `https://yourstudio.netlify.app`.

4. Tell designlead the address and the site name, in `designlead.toml`:

   ```toml
   [kit]
   base_url = "https://yourstudio.netlify.app"
   netlify_site = "yourstudio"
   ```

5. Rebuild so every tracked link and flyer QR code points at the live site, and upload again (next section).
   Print flyers only after this step.

## Every update after that: one command

Install the Netlify CLI and sign in, once per computer. On Windows, use PowerShell; no WSL needed.

```bash
npm install -g netlify-cli
```

```bash
netlify login
```

(`scripts/setup.sh --deploy` or `scripts\setup.ps1 -Deploy` does the install for you. It needs Node.js:
https://nodejs.org, `brew install node`, or `winget install OpenJS.NodeJS.LTS`.)

Then, whenever you change photos, videos, reviews, text or settings:

```bash
uv run designlead publish --draft     # optional: a private preview link to check first
uv run designlead publish             # rebuild kit/site and put it live
```

`publish` rebuilds the site from `designlead.toml`, `photos/` and `videos/`, then runs `netlify deploy --prod` on
`kit/site`. It refuses to run while the site still has placeholder business details, and never includes preview
placeholders. Add `--message "new kitchen photos"` to label the deploy in Netlify's history; any deploy can be
rolled back from the Netlify dashboard (**Deploys > pick one > Publish deploy**).

Without `[kit] netlify_site`, the CLI asks which site to use the first time; pick your existing site.

## Your own domain (optional)

Buy a domain (about Rs 600 to 900 a year for `.in`), then in Netlify **Domain management > Add a domain** and
follow the DNS steps; HTTPS is free and automatic. Then set `base_url` to the new address and publish again.

## Why not deploy on every git push?

Netlify can deploy automatically from a GitHub repository, but this site is built from private files that are kept
out of the public repo on purpose: `designlead.toml`, your photos and videos, and your lead database (for the
flyers). Publishing from your own computer with `designlead publish` keeps them private and needs no extra setup.
If you want push-to-deploy anyway, put the contents of `kit/site` (not this repo) in a separate private repository
and connect that to Netlify.

## Troubleshooting

| Problem | Fix |
|---|---|
| `The Netlify CLI is not installed` | `npm install -g netlify-cli`, then open a new terminal. |
| `npm` not found | Install Node.js LTS (see above), then open a new terminal. |
| Not logged in / unauthorized | `netlify login` |
| It deployed to the wrong site | Set `[kit] netlify_site` to your site's name (Netlify: **Site configuration > Site details**), or pass `--site yourstudio`. |
| `Not publishing: the site still has placeholder details` | Fill in `[business]` in `designlead.toml`. |
| Windows: `running scripts is disabled` when running `netlify` | Run it as `netlify.cmd`, or once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| WhatsApp doesn't open from the form | `[business] whatsapp` must be digits with the country code, e.g. `919876543210`. |
| Old version still showing | Hard-refresh the page (Ctrl+Shift+R / Cmd+Shift+R); Netlify switches instantly. |
