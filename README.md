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
  - *Qualifier*: re-reads each lead, flags spam and fakes, and drafts a first reply. It runs with **no tools**, so text typed by a stranger can't make it do anything.
  - *Researcher*: uses web search to build a call briefing for a builder or business, including their published business contact.
- **Follow-ups**: a cadence per lead type. WhatsApp is **never sent automatically**. `today` gives you a pre-filled click-to-send link and you tap send. This is free, avoids number bans, and keeps a human in the loop. Wire up an automated sender later if you want one.

## Quick start

designlead uses [uv](https://docs.astral.sh/uv/) to manage Python and dependencies. You don't need Python installed first: uv downloads the version in `.python-version` (3.15). Any Python 3.11+ works.

**Windows (PowerShell)**

```powershell
git clone https://github.com/sourabhadap/designlead; cd designlead
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

**macOS / Linux**

```bash
git clone https://github.com/sourabhadap/designlead && cd designlead
sh scripts/setup.sh
```

The script installs uv if it's missing, runs `uv sync`, and runs `designlead init` (which creates `designlead.toml` and the database; edit it). No Git? Download the ZIP from GitHub and run the same script inside the folder.

Already have uv? It's just:

```bash
uv sync
uv run designlead init
```

Every command below runs the same on Windows, macOS and Linux. Prefix it with `uv run` (as shown), or activate the environment once (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` elsewhere) and drop the prefix.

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

`designlead dashboard` opens a small private web UI: ranked leads with why and what to say, a stage picker, today's tasks with Call and WhatsApp buttons, and a win-rate table per source. It only binds to `127.0.0.1`, has no CORS, and rejects non-localhost `Host` headers, so it stays on your machine even when `serve` is public. Change the port with `--port` or `[dashboard] port` in `designlead.toml`.

Day to day:

```bash
designlead serve                       # enquiry page + lead API on :8080
designlead osm --dry-run               # preview nearby businesses from OpenStreetMap
designlead research 12                 # AI call briefing + builder's published contact
designlead contact 12 --phone 98xxxxxxxx   # add what you found; it is rescored and scheduled
designlead stage 12 site_visit         # moving to replied/site_visit/quote/won/lost stops automation
designlead stop 98xxxxxxxx             # someone replied STOP
designlead export leads.csv
```

## Free ways to get high-quality leads

Ranked by expected conversion. None of them need ad spend.

1. **Recently possessed flats and builders.** Open MahaRERA's public project search, filter by district and completion date, and copy the results into a CSV (columns: promoter, project, registration number, proposed completion date, location, district). Then run `designlead import file.csv --preset rera`. Builders with a window open now rank highest. Use `designlead research <id>` to find their published sales contact.
2. **Your own enquiry page.** Put the link in your Instagram bio and reels, your Google Business Profile, and with brokers and furniture dealers. Use `?src=instagram` and `?src=broker-name` on the link; `designlead stats` then shows which source wins. Anyone who fills the form has asked to be contacted.
3. **Referral partners.** `designlead osm --role partner` lists brokers, furniture and kitchen shops and architects near you. Offer a referral fee.
4. **New local businesses.** `designlead osm --role client` lists clinics, cafes, salons, offices and gyms with published contact details. Coverage in India is patchy, so expect gaps.
5. **Society and community networks.** Where you are a member and the rules allow it, share your page. Log those enquiries with the same form or CSV import.

Zero-cost hosting for the enquiry page: run `designlead serve` on your own computer behind a free tunnel (Cloudflare Tunnel), or host `src/designlead/web/index.html` free on GitHub Pages and set `window.DESIGNLEAD_API` to your server. A Google Form plus `designlead import --origin inbound --consent` needs no server at all.

## Using Claude agents without a budget

AI is optional. Everything above works with no key.

```bash
uv sync --extra ai
uv run designlead score --ai
```

- Each person must use **their own** credentials: their own `ANTHROPIC_API_KEY`, or their own Claude login via Claude Code. Anthropic's docs say third-party products should not offer other people claude.ai logins or plan limits unless approved, so don't build a shared hosted service on one person's subscription. Check Anthropic's current terms before relying on plan-based use.
- Costs and limits depend on your plan or API usage. Start with `score --ai` on your top leads only.
- If the AI step fails, designlead falls back to the rules score and prints a warning.

## Compliance and ethics

Not legal advice. Check the rules that apply to you.

- **Consent first.** The enquiry page needs an explicit, unticked-by-default consent box. WhatsApp marketing in India expects documented opt-in, a working STOP, and no pre-ticked boxes under the DPDP Act. Each lead stores whether and how they consented.
- **Sourced leads are call/email only.** Anything from OpenStreetMap, MahaRERA or a purchased list is stored as `outbound`, and the code refuses to queue WhatsApp for anyone who hasn't opted in.
- **Business contacts only.** Do not collect private individuals' numbers from the web. The researcher agent is told to return business contacts only.
- **Respect the sources.** Be gentle with OpenStreetMap's public servers and read MahaRERA's terms before automating anything on it.
- **Keep data private.** `designlead.db` and `designlead.toml` are git-ignored. Never commit leads.

## Known limits

- **Not yet run live:** the OpenStreetMap fetch, the Claude agents and the real MahaRERA site. They are covered by unit tests with sample data and mocks. Please report what breaks.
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
