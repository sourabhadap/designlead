# designlead

A free, open-source lead pipeline for interior designers and architects. It finds and ranks people and businesses most likely to hire you, tells you who to call first and what to say, and keeps follow-ups organised. It costs nothing to run.

Built first for an interior design practice around Mumbai, Thane and Navi Mumbai. Everything city-specific lives in one config file.

**Status: v0.1, an early MVP.** The core pipeline and dashboard are covered by automated tests (Python 3.11+, Windows, macOS and Linux). The OpenStreetMap fetch and the Claude agents have not yet been run against the live services (see [Known limits](#known-limits)).

## The idea

Most leads are wasted on timing, not on price. A flat owner who got possession last month needs interiors now. One who got it three years ago doesn't. So designlead scores **buying signals**, not just contact details:

| Signal | Why it matters |
|---|---|
| Flat or building handed over in the last ~9 months (MahaRERA completion date) | Owners are fitting out right now |
| Builder with a possession window open | One relationship can mean many flats and sample flats |
| Starts within 3 months, budget meets your minimum, inside your service area | Real, near-term, affordable |
| New or expanding local business (clinic, cafe, salon, office) | Commercial fit-outs are bigger jobs |
| Referral partners (brokers, furniture and kitchen dealers, architects) | Cheapest source of warm leads |

Leads that you cannot contact yet are capped below "hot" and flagged, so you never chase a hot lead you can't reach.

## How it works

```
 FREE SOURCES                      CORE                          ACTION
 ────────────                      ────                          ──────
 Enquiry page (/lead)  ─┐
 CSV: Google Forms,     │      ┌────────────────────┐
   Meta export, sheet  ─┼────► │ ingest             │      designlead top
 MahaRERA table (CSV)  ─┤      │  parse + dedupe    │ ───► best leads, why, what to say
 OpenStreetMap         ─┘      │  score (rules)     │
                               │  [score --ai]      │      designlead today
                               │  schedule tasks    │ ───► calls, emails, click-to-send
                               └─────────┬──────────┘          WhatsApp links
                                         │
                                    SQLite file              designlead stats
                                                        ───► win-rate per source
```

- **Rules scorer** (always on): instant, free, explainable. Every score comes with its reasons.
- **Claude agents** (optional, via the Claude Agent SDK):
  - *Discover*: searches the web for residential projects in your areas handed over recently or soon, and returns them as cited records. Anything without a source link and a possession date is thrown away.
  - *Qualifier*: re-reads leads in batches, flags spam and fakes, and drafts a first reply. It runs with **no tools**, so text typed by a stranger can't make it do anything.
  - *Researcher*: uses web search to build a call briefing for a builder or business, including their published business contact and the page it came from.
- **Follow-ups**: a cadence per lead type. WhatsApp is **never sent automatically**. `today` gives you a pre-filled click-to-send link and you tap send. This is free, avoids number bans, and keeps a human in the loop. Wire up an automated sender later if you want one.

## Quick start

designlead uses [uv](https://docs.astral.sh/uv/) to manage Python and dependencies. You don't need Python installed first: uv downloads the version in `.python-version` (3.15). Any Python 3.11+ works.

**Windows (PowerShell, including Windows Terminal; no WSL needed)**

```powershell
git clone https://github.com/sourabhadap/designlead
cd designlead
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -Deploy
```

**macOS / Linux**

```bash
git clone https://github.com/sourabhadap/designlead && cd designlead
sh scripts/setup.sh --deploy
```

The script installs uv if it's missing, runs `uv sync`, and runs `designlead init` (which creates `designlead.toml` and the database; edit it). `--deploy` / `-Deploy` also installs the Netlify CLI for publishing your website (needs Node.js), and `--ai` / `-AI` adds the Claude features. No Git? Download the ZIP from GitHub and run the same script inside the folder.

**Guides:** [Setup](docs/setup.md) (Windows, macOS, Linux, troubleshooting) · [Your website](docs/website.md) (photos, videos, reviews, themes, preview) · [Deploy](docs/deploy.md) (Netlify, one-command updates, custom domain). Working with an AI coding agent? Start it on [AGENTS.md](AGENTS.md).

Already have uv? It's just:

```bash
uv sync
uv run designlead init
```

Every command below runs the same on Windows (PowerShell), macOS and Linux. Prefix it with `uv run` (as shown), or activate the environment once (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` elsewhere) and drop the prefix.

Try it with the bundled fake data:

```bash
uv run designlead import examples/rera_sample.csv --preset rera --source maharera
uv run designlead import examples/form_export_sample.csv --origin inbound --consent --source gform
uv run designlead top              # who to work first, why, and what to say
uv run designlead today            # tasks due, with call and WhatsApp links
uv run designlead stats
uv run designlead dashboard        # web UI at http://localhost:8090
```

Prefer pip? `python -m venv .venv`, activate it, then `pip install -e .` also works.

## Dashboard

`designlead dashboard` opens a small private web UI: ranked leads with why and what to say, a stage picker, a Discard button with quick reasons, today's tasks with Call and WhatsApp buttons, a win-rate table per source, and a Discarded tab where you can search and restore anything discarded by you or the AI reviewer. It only binds to `127.0.0.1`, has no CORS, and rejects non-localhost `Host` headers, so it stays on your machine even when `serve` is public. Change the port with `--port` or `[dashboard] port` in `designlead.toml`.

Day to day:

```bash
designlead serve                       # enquiry page + lead API on :8080
designlead osm --dry-run               # preview nearby businesses from OpenStreetMap
designlead research 12                 # AI call briefing + builder's published contact
designlead contact 12 --phone 98xxxxxxxx   # add what you found; it is rescored and scheduled
designlead stage 12 site_visit         # moving to replied/site_visit/quote/won/lost stops automation
designlead stop 98xxxxxxxx             # someone replied STOP
designlead discard 12 --reason "not a fit"   # hide a lead; it stays browsable
designlead discarded                   # list discarded leads and why
designlead restore 12                  # bring one back
designlead export leads.csv
```

## Finding leads in your area (example: Kalyan, Dombivli, Thane)

Start from the ready-made config, then fill in your studio name, WhatsApp number and portfolio link:

```bash
cp examples/kalyan-dombivli-thane.toml designlead.toml     # Windows: copy examples\kalyan-dombivli-thane.toml designlead.toml
uv sync --extra ai                                         # only needed for the AI steps
```

It sets your service area, gives leads in Kalyan, Dombivli, Thane and Palava 10 extra points, and limits the map search to that area. Then, from most to least confident:

```bash
uv run designlead discover                      # 1. AI: projects handed over in the last 9 months or due in the next 6
uv run designlead research --missing-contact 5  # 2. AI: published sales contacts for the best builder leads
uv run designlead contact 12 --phone "..."      # 3. you check the source page, then save the contact
uv run designlead osm --role partner            # 4. brokers, furniture and kitchen shops nearby: referral partners
uv run designlead score --ai                    # 5. AI re-check of open hot/warm leads, with a drafted first reply
uv run designlead dashboard                     # 6. work the list; discard what isn't a fit (it stays in the Discarded tab)
uv run designlead ai-usage                      # what the AI steps cost
```

To change the areas for one run: `designlead discover --areas "Ulhasnagar,Ambernath"`. Builders whose projects are handing over are the highest-value leads, because one relationship can mean many flats and show flats. Treat `discover` results as leads to verify: check the source link before you call.

## The free outreach kit

No budget? `designlead kit` writes a `kit/` folder with everything to bring owners to you for free:

- `site/`: your studio website, which needs **no server**: a landing page (`index.html`) whose every button leads to the enquiry form (`contact.html`). Light and dark themes follow the visitor's setting, with a toggle. Optional sections fill from your own photos (`photos/`), walkthrough videos (`videos/` or YouTube links) and real client reviews (`[[kit.review]]`). When an owner submits the form, WhatsApp opens with their details addressed to your business number; they tap send.
- `flyers.html`: a printable A4 QR flyer for each handover project `discover` found.
- `links.md`: a tracked link for each channel (Google, Instagram, Justdial, each building's resident group, each past client), so `stats` shows what works.
- `messages.md`: ready-to-post replies for resident groups, referral asks for past clients, captions, and Google Business Profile / directory copy.

```bash
uv run designlead kit                       # fill [business] in designlead.toml first
uv run designlead kit --placeholders        # local preview with labelled empty slots (never upload this build)
uv run designlead add --whatsapp "<paste>"  # an owner messaged you: log it in one step
```

**Putting changes live.** The first time, drag `kit/site` onto Netlify Drop (or let the CLI create the site). After that, one command rebuilds and deploys:

```bash
npm install -g netlify-cli        # once (or the setup script with --deploy / -Deploy)
netlify login                     # once
uv run designlead publish --draft # optional: a private preview link
uv run designlead publish         # rebuild kit/site and put it live
```

Step by step, including Windows notes and custom domains: [docs/deploy.md](docs/deploy.md).

Set `[kit] netlify_site` (your Netlify site name) so it never asks which site to use. `publish` refuses to run while the site still shows placeholder business details, and always builds without `--placeholders`.

## Reaching flat owners (with their consent)

designlead does **not** scrape private people's phone numbers, and won't. It is illegal to harvest and cold-message personal numbers under India's DPDP Act, WhatsApp bans numbers that message strangers, and cold calls convert badly for a high-trust purchase like interiors. These routes get you owners' numbers *because they asked to be contacted*:

| Route | How designlead helps |
|---|---|
| **Pay-per-lead platforms** (Justdial, Sulekha, UrbanCompany, NoBroker and similar) sell interior enquiries with the owner's number | `discover --kind partners` finds them with pricing; import what you buy with `import --origin inbound --consent` |
| **Geo-targeted lead ads** (Meta/Instagram) around projects that are handing over | `discover` tells you which projects to target; import the ad export the same way |
| **Builder tie-ups**: an interior package in their handover communication, a stall at handover, show flats | `discover` finds the projects; `research` finds the builder's sales contact |
| **Brokers, channel partners and society managers** who pass on interested buyers for a referral fee | `discover --kind partners`; the partner follow-up sequence reminds you to check in |
| **Your enquiry page** shared in society groups (with the admin's permission), on Instagram and on Google | `serve`, with `?src=` tags so `stats` shows which source wins |

```bash
uv run designlead discover --kind partners      # brokers, society managers, movers, lead marketplaces, agencies
```

## Free ways to get high-quality leads

Ranked by expected conversion. None of them need ad spend.

1. **Recently possessed flats and builders.** Open MahaRERA's public project search, filter by district and completion date, and copy the results into a CSV (columns: promoter, project, registration number, proposed completion date, location, district). Then run `designlead import file.csv --preset rera`. Builders with a window open now rank highest. Use `designlead research <id>` to find their published sales contact.
2. **Your own enquiry page.** Put the link in your Instagram bio and reels, your Google Business Profile, and with brokers and furniture dealers. Use `?src=instagram` and `?src=broker-name` on the link; `designlead stats` then shows which source wins. Anyone who fills the form has asked to be contacted.
3. **Referral partners.** `designlead osm --role partner` lists brokers, furniture and kitchen shops and architects near you. Offer a referral fee.
4. **New local businesses.** `designlead osm --role client` lists clinics, cafes, salons, offices and gyms with published contact details. Coverage in India is patchy, so expect gaps.
5. **Society and community networks.** Where you are a member and the rules allow it, share your page. Log those enquiries with the same form or CSV import.

Zero-cost hosting for the enquiry page: `designlead kit` builds a static site that sends enquiries over WhatsApp, so it needs no server; host it free on Netlify ([docs/deploy.md](docs/deploy.md)). If you'd rather collect enquiries straight into the database, run `designlead serve` on your own computer behind a free tunnel (Cloudflare Tunnel). A Google Form plus `designlead import --origin inbound --consent` also needs no server at all.

## Using Claude agents without a budget

AI is optional. Everything above works with no key.

```bash
uv sync --extra ai
uv run designlead score --ai
```

Every AI step is a **worker + reviewer** pipeline, because cheap models are good at grunt work but not at judging lead quality:

1. **Worker (Haiku)** does the searching, extracting and drafting.
2. **Reviewer (Opus, medium effort, no tools)** gets a compact digest of the worker's output, not the raw pages. It keeps, corrects or drops each item and writes up to four short follow-up tasks.
3. The worker runs those follow-ups **once**, and the reviewer checks the new results.

Projects the reviewer drops are saved as **discarded leads with the reason**, so you can browse them in the dashboard's Discarded tab and restore any it got wrong. `--no-review` skips the reviewer (cheaper, less reliable).

How cost is kept down:

- **Each model where it pays.** Haiku does the volume; Opus only reads short digests and returns short verdicts. Change either in `[ai] models` in `designlead.toml`.
- **Nothing is paid for twice.** Every run's output is stored in the database. A lead is only re-sent when its details change (or you pass `--force` / `--refresh`), and `discover` passes the agent every project you already have, including discarded ones.
- **Only leads worth it.** `score --ai` covers open hot and warm leads, not every cold row (add `--all-tiers` if you want them). Leads are scored 15 per call, and one review covers the whole run.
- **Hard limits, not hopes.** A hook stops web searches at a fixed count (6 for research, 16 for discover), turns are capped, and every run has a USD cap (`[ai] max_budget_usd`).
- **Lean context.** Short custom system prompts instead of Claude Code's default, no CLAUDE.md, no MCP servers or plugins, only the tools a step needs, structured JSON output, and no extended thinking for the worker.
- **Every run is logged** with model, tokens, web calls and cost: `designlead ai-usage`.

- Each person must use **their own** credentials: their own `ANTHROPIC_API_KEY`, or their own Claude login via Claude Code. Anthropic's docs say third-party products should not offer other people claude.ai logins or plan limits unless approved, so don't build a shared hosted service on one person's subscription. Check Anthropic's current terms before relying on plan-based use.
- Costs and limits depend on your plan or API usage. Start with `score --ai` on your top leads only.
- If the AI step fails, designlead falls back to the rules score and prints a warning. If the main model is busy, it falls back to Sonnet.

## Compliance and ethics

Not legal advice. Check the rules that apply to you.

- **Consent first.** The enquiry page needs an explicit, unticked-by-default consent box. WhatsApp marketing in India expects documented opt-in, a working STOP, and no pre-ticked boxes under the DPDP Act. Each lead stores whether and how they consented.
- **Sourced leads are call/email only.** Anything from OpenStreetMap, MahaRERA or a purchased list is stored as `outbound`, and the code refuses to queue WhatsApp for anyone who hasn't opted in.
- **Business contacts only.** Do not collect private individuals' numbers from the web. The researcher agent is told to return business contacts only.
- **Respect the sources.** Be gentle with OpenStreetMap's public servers and read MahaRERA's terms before automating anything on it.
- **Keep data private.** `designlead.db` and `designlead.toml` are git-ignored. Never commit leads.

## Known limits

- **AI results can be wrong.** `discover` and `research` cite a source for every project and contact; check it before you call. Low-confidence projects are hidden unless you pass `--include-low`.
- **OpenStreetMap coverage in India is thin.** In a live test around Thane, Dombivli and Kalyan, about 1 in 8 businesses listed a phone number. The public servers are often busy; designlead retries and then tries a mirror.
- **MahaRERA is manual.** There is no official bulk API, so the importer reads a CSV you export or copy yourself. An automated scraper would be a welcome contribution, subject to the site's terms.
- **No login on the server.** `serve` only accepts enquiries; you read results through the CLI or the local-only dashboard. Don't expose the database file.
- **Phones:** only Indian mobiles are WhatsApp-capable here. Landlines are kept for call tasks.
- **Scoring is a starting guess.** The weights are sensible defaults, not trained on your data. Use `designlead stats` to see which sources actually win, then tune `designlead.toml`.

## Roadmap

- Assisted MahaRERA importer
- Optional opt-in WhatsApp sender (Cloud API adapter), kept behind an explicit flag
- Meta/Google Ads lead webhooks for when there is a budget
- Source weights learned from your won/lost history
- Hindi and Marathi templates

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Run `uv sync && uv run pytest` before sending changes.

## License

MIT
