# Your studio website

`uv run designlead kit` builds a complete static website into `kit/site/`. It needs no server and no database:

| File | What it is |
|---|---|
| `index.html` | Landing page: hero with a drawn floor plan and material palette, services, photos, videos, process, reviews, your note, and a final call to action. Every button leads to `contact.html`. |
| `contact.html` | The enquiry form. Submitting it opens WhatsApp with the visitor's details addressed to your number; they tap send. Includes a privacy note. |
| `img/`, `videos/` | Copies of your own photos and clips (only when you add some). |

Both pages have a **light theme** (warm beige and mocha) and a **dark theme** (espresso and latte). Each visitor sees
the one matching their phone or computer setting, and the moon/sun button in the header switches it (remembered
on that device).

The rest of `kit/` (flyers, tracked links, message templates) is your outreach kit; see `kit/README.md`.

## Add your content

Each section appears only when it has real content, so the live site never shows empty boxes.

### Photos

Put 4 to 12 photos of **your own finished work** (`.jpg`, `.png`, `.webp`) in a `photos/` folder next to
`designlead.toml`. They are shown in name order, so name them `01-living.jpg`, `02-kitchen.jpg`... The first and
every fifth photo are shown large. Resize to about 1600px wide first so the site loads fast on phones.

### Videos

- Your own clips: `.mp4` (or `.webm`) files in a `videos/` folder, up to 6. Keep each under about 20 MB
  (phone video exported at 720p or 1080p, 15 to 45 seconds).
- Or YouTube (including Shorts): add links in `designlead.toml`. They use YouTube's privacy-enhanced embed.

```toml
[kit]
youtube = [
  "https://youtu.be/XXXXXXXXXXX",
  { url = "https://www.youtube.com/shorts/XXXXXXXXXXX", title = "3 BHK, Palava" },
]
```

### Client reviews

Only real reviews, copied word for word, with the client's permission to show their name (first name and initial
is fine). Showing made-up reviews is illegal under India's consumer protection rules and destroys trust when
spotted. Good sources: your Google reviews, and thank-you messages on WhatsApp (ask first).

```toml
[kit]
reviews_url = "https://g.page/r/your-google-review-link"   # optional "Read all reviews" button

[[kit.review]]
name = "Meera S."
area = "Palava"
project = "2 BHK, full interior"
rating = 5                 # optional, 1 to 5
source = "Google"          # optional: where the review was posted
text = "What the client actually wrote."

[[kit.review]]
name = "..."
text = "..."
```

`[[kit.review]]` blocks can repeat. Put them after the `[kit]` settings.

### Words on the page

The services, process steps and the owner's note are in `src/designlead/web/landing.html`; the form page is
`src/designlead/web/index.html`. Edit the text there so it matches what your studio actually offers, then rebuild.
Your name, studio name, city, areas and Instagram link come from `designlead.toml` automatically.

## Preview before going live

```bash
uv run designlead kit --placeholders
```

This builds a **preview only** version with labelled empty slots for photos, videos and reviews, and a banner
saying not to upload it. Use it to see the layout, then build the real site with `uv run designlead kit`
(`designlead publish` always builds the real one).

To look at the site through a local web server (closest to the real thing):

```bash
uv run python -m http.server 8765 --bind 127.0.0.1 --directory kit/site
```

Open http://127.0.0.1:8765, and check it on your phone's screen size too (browser dev tools > device toolbar).
Press Ctrl+C to stop the server.

Or open a preview link on Netlify without touching the live site: `uv run designlead publish --draft`.

## Tracking where enquiries come from

Every link in `kit/links.md` and every flyer QR code adds `?src=...` to your site address, for example
`https://your-site.netlify.app/?src=instagram`. The landing page passes it on to the form, and the WhatsApp message
ends with `Ref: instagram`. Paste the message into `uv run designlead add --whatsapp "..."` and the lead is saved
with its source, so `uv run designlead stats` shows which channel brings clients.

## Changing the look (for developers)

Colours and fonts are design tokens at the top of `src/designlead/web/site.css`, shared by both pages: the light
theme in `:root`, the dark theme under `prefers-color-scheme: dark` and `[data-theme="dark"]`. Change the tokens,
not individual colours, so both themes stay consistent. Fonts are Bodoni Moda (headings) and Hanken Grotesk (text)
from Google Fonts.
