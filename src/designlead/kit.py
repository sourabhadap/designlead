"""The free outreach kit: everything needed to bring flat owners to you without spending money.

`designlead kit` writes a folder with:
  site/             the studio website (light and dark themes), no server needed: host it free (Netlify Drop)
    index.html      landing page; every button leads to contact.html and keeps the ?src= tracking
    contact.html    the enquiry form in WhatsApp mode
    img/, videos/   your own photos and clips, from [kit] photos_dir / videos_dir (default photos/, videos/)
  links.md          one tracked link per channel and per project, so `stats` shows what actually works
  flyers.html       a printable A4 QR flyer for each handover project (print to PDF from the browser)
  messages.md       ready-to-post texts: resident-group replies, referral asks, captions, listing copy
  README.md         the step-by-step plan for the week

Every owner who arrives through the kit contacted you themselves, with their consent.
"""

from __future__ import annotations

import html
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

from .capture.server import render_enquiry_page, render_landing_page
from .db import DB

QR_LIB = "https://cdnjs.cloudflare.com/ajax/libs/qrcode-generator/1.4.4/qrcode.min.js"

CHANNELS = [
    ("google", "Google Business Profile: website button and posts"),
    ("instagram", "Instagram bio link"),
    ("wa-status", "Your WhatsApp Status and business profile"),
    ("justdial", "Justdial free listing: website field"),
    ("sulekha", "Sulekha free listing: website field"),
    ("facebook", "Facebook page and posts"),
    ("shop-referral", "Furniture, kitchen and tile shops that refer owners to you"),
]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "x"


def link(base: str, src: str) -> str:
    return f"{base.rstrip('/')}/?src={quote(src)}"


def projects(db: DB) -> list[dict]:
    """Active handover projects found by `discover` (or imported), newest possession first."""
    rows = db.conn.execute(
        "SELECT name, locality, city, notes, timeline_months FROM leads WHERE discarded_at IS NULL "
        "AND project_scope = 'builder' AND notes LIKE 'project: %' ORDER BY timeline_months"
    ).fetchall()
    out = []
    for r in rows:
        name = r["notes"][len("project: "):]
        out.append({"project": name, "where": r["locality"] or r["city"] or "", "slug": slug(name),
                    "months": r["timeline_months"]})
    return out


def _flyers(cfg: dict, base: str, items: list[dict]) -> str:
    b = cfg["business"]
    wa = "".join(c for c in str(b["whatsapp"]) if c.isdigit())
    phone = f"+{wa[:2]} {wa[2:7]} {wa[7:]}" if len(wa) == 12 else (wa or "")
    pages = []
    for it in items:
        url = link(base, f"flyer-{it['slug']}")
        handed = it["months"] is not None and it["months"] <= 0
        head = f"New home in {it['project']}?" if handed else f"Getting possession at {it['project']} soon?"
        pages.append(f"""
<section class="page">
  <p class="for">For owners at {html.escape(it['project'])}{', ' + html.escape(it['where']) if it['where'] else ''}</p>
  <h1>{html.escape(head)}</h1>
  <p class="offer">Free 3D layout and cost estimate for your flat.</p>
  <ul>
    <li>Plans made for your building's exact floor layout</li>
    <li>Modular kitchen, wardrobes and full-home interiors</li>
    <li>Fixed quote before any work starts</li>
  </ul>
  <div class="qr-row">
    <div class="qr" data-url="{html.escape(url)}"></div>
    <div><p class="scan">Scan to book a free visit</p><p class="or">{'or WhatsApp ' + html.escape(phone) if phone else 'or message us on WhatsApp'}</p>
    <p class="url">{html.escape(url)}</p></div>
  </div>
  <p class="studio">{html.escape(b['name'])}<span>{html.escape(b['owner'])} · {html.escape(b['portfolio_url'])}</span></p>
</section>""")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Flyers for {html.escape(b['name'])}</title>
<style>
  @page {{ size: A4; margin: 0; }}
  :root {{ --ink: #23282c; --muted: #5d666c; --accent: #2f6b57; --paper: #ffffff; }}
  body {{ margin: 0; background: #e8eae6; color: var(--ink); font: 16px/1.45 -apple-system, "Segoe UI", Roboto, Arial, sans-serif; }}
  .page {{ width: 210mm; height: 297mm; box-sizing: border-box; padding: 22mm 20mm; margin: 12px auto; background: var(--paper);
          display: flex; flex-direction: column; page-break-after: always; break-after: page; }}
  .for {{ color: var(--accent); font-weight: 700; font-size: 18px; margin: 0 0 10mm; }}
  h1 {{ font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif; font-size: 46px; line-height: 1.08;
        margin: 0 0 8mm; letter-spacing: -.01em; }}
  .offer {{ font-size: 26px; margin: 0 0 8mm; }}
  ul {{ font-size: 19px; color: var(--muted); padding-left: 1.1em; margin: 0 0 auto; }}
  li {{ margin-bottom: 3mm; }}
  .qr-row {{ display: flex; gap: 10mm; align-items: center; border-top: 2px solid var(--ink); padding-top: 10mm; }}
  .qr svg, .qr img {{ width: 62mm; height: 62mm; display: block; }}
  .scan {{ font-size: 28px; font-weight: 700; margin: 0 0 3mm; }}
  .or {{ font-size: 20px; margin: 0 0 4mm; }}
  .url {{ font-size: 12px; color: var(--muted); word-break: break-all; margin: 0; }}
  .studio {{ margin: 10mm 0 0; font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif; font-size: 24px; font-weight: 600; }}
  .studio span {{ display: block; font: 14px -apple-system, "Segoe UI", Roboto, Arial, sans-serif; color: var(--muted); margin-top: 2mm; }}
  .hint {{ max-width: 210mm; margin: 16px auto 0; font-size: 14px; color: #444; }}
  @media print {{ body {{ background: none; }} .page {{ margin: 0; }} .hint {{ display: none; }} }}
</style></head><body>
<p class="hint">Print this page (Ctrl+P or Cmd+P), or save it as a PDF and print at a local shop. One flyer per project.
Ask the society secretary or security desk before putting one up.</p>
{''.join(pages) or '<p class="hint">No projects yet. Run designlead discover first.</p>'}
<script src="{QR_LIB}"></script>
<script>
  document.querySelectorAll(".qr").forEach((el) => {{
    const qr = qrcode(0, "M"); qr.addData(el.dataset.url); qr.make();
    el.innerHTML = qr.createSvgTag({{ cellSize: 6, margin: 0, scalable: true }});
  }});
</script>
</body></html>
"""


def _links(cfg: dict, base: str, items: list[dict]) -> str:
    rows = ["# Tracked links", "",
            "Use a different link in each place. Every enquiry carries its `src`, so `designlead stats` and the",
            "dashboard's Sources tab show which channel and which building bring clients.", "",
            "## Channels", "", "| Where | Link |", "|---|---|"]
    rows += [f"| {label} | {link(base, src)} |" for src, label in CHANNELS]
    rows += ["", "## Per project", "", "| Project | Resident group / post | Flyer (QR) |", "|---|---|---|"]
    rows += [f"| {it['project']} ({it['where']}) | {link(base, 'group-' + it['slug'])} | {link(base, 'flyer-' + it['slug'])} |"
             for it in items]
    rows += ["", "## Past-client referrals", "",
             "Give each past client their own link, so you know who to thank:", "",
             f"`{link(base, 'ref-CLIENTNAME')}` (replace CLIENTNAME, e.g. `ref-mehta`)", ""]
    return "\n".join(rows)


def _messages(cfg: dict, base: str, items: list[dict]) -> str:
    b = cfg["business"]
    areas = ", ".join(a.title() for a in cfg["targeting"].get("priority_areas", [])) or b["city"]
    first = items[0]["project"] if items else "your building"
    out = [f"# Ready-to-post messages for {b['name']}", "",
           "Copy, adjust a word or two so it sounds like you, and post. Keep it helpful rather than salesy:",
           "people reply to a neighbour, not an advert.", "",
           "## Reply when someone in a resident group asks for an interior designer", "",
           "```",
           f"Hi! I'm {b['owner']} from {b['name']}. We've done several flats around {areas}.",
           f"Happy to share a free 3D layout for your flat. Here are some of our projects: {b['portfolio_url']}",
           f"Or book a free visit here: {link(base, 'group-' + (items[0]['slug'] if items else 'general'))}",
           "```", "",
           "Use that project's own group link from links.md, so you can see which building replies.", "",
           "## Introduction post (only where the group admin allows it)", "",
           "```",
           f"Congratulations on the new homes! I'm {b['owner']}, an interior designer working in {areas}.",
           f"For owners in {first}: a free 3D layout and fixed estimate for your flat, no obligation.",
           "Tips on kitchens, storage and what to finalise first are always free too. Just ask.",
           f"{link(base, 'group-' + (items[0]['slug'] if items else 'general'))}",
           "```", "",
           "## Ask past clients for referrals (WhatsApp)", "",
           "```",
           f"Hi NAME, hope you're enjoying the home! A small request: if anyone you know has just got",
           f"possession, I'd love to help. They get a free 3D layout, and you get a thank-you gift from us",
           f"once they sign. Here's a link you can forward: {link(base, 'ref-NAME')}",
           "```", "",
           "## Instagram and WhatsApp Status captions", ""]
    for it in items[:6]:
        out += ["```", f"Fresh 2BHK ideas for {it['project']} owners. Storage-first kitchen, wardrobes that use",
                f"every inch, and a fixed quote before work starts. Free 3D layout: link in bio.",
                f"#{slug(it['where']).replace('-', '')} #interiordesign #{slug(it['project']).replace('-', '')} #newhome",
                "```", ""]
    out += ["## Google Business Profile (business.google.com, free)", "",
            f"- Category: Interior designer. Service areas: {areas}.",
            f"- Website button: {link(base, 'google')}",
            "- Add 15-20 photos of finished work, each named by building and area (e.g. 'Palava 2BHK kitchen').",
            "- Ask every past client for a Google review; reply to every review.",
            "- Post one project photo a week with the building name in the text.", "",
            "## Free directory listings (Justdial, Sulekha, IndiaMART)", "",
            "Business description to paste:", "", "```",
            f"{b['name']}: interior design for new flats in {areas}. Full-home interiors, modular kitchens and",
            "wardrobes, with a free 3D layout and a fixed quote before work starts.",
            "```", "",
            "Put the matching tracked link from links.md in each listing's website field.", ""]
    return "\n".join(out)


def _readme(cfg: dict, base: str, missing: list[str]) -> str:
    warn = ""
    if missing:
        warn = ("> **Fill these in `designlead.toml` under `[business]` and run `designlead kit` again:** "
                + ", ".join(missing) + "\n\n")
    return f"""# Your free outreach kit

{warn}Everything here is free. Owners who come through it contacted you themselves, so they are expecting your call.

## 1. Put your website online (10 minutes, free)

The `site` folder is your studio website and needs no server: `index.html` is the landing page, and every button
leads to `contact.html`, the enquiry form. When an owner submits it, WhatsApp opens with their details addressed
to you; they tap send and you have their number.

Make it yours (each section appears only once it has content):
- **Photos**: 4 to 12 of your own finished-project photos in a `photos/` folder next to `designlead.toml`.
- **Videos**: walkthrough clips (mp4) in a `videos/` folder, or YouTube links under `[kit] youtube`.
- **Reviews**: real client reviews, word for word and with their permission, under `[[kit.review]]`.
Use only your own work and real reviews; made-up ones break consumer law and lose trust fast.

To see where everything will go, run `designlead kit --placeholders` and open `site/index.html`. That
build shows labelled empty slots and must not be uploaded: run `designlead kit` again before you deploy.

The site follows each visitor's light or dark setting, and the moon/sun button switches it.

Free hosting, pick one:
- **Netlify Drop**: open app.netlify.com/drop and drag the whole `site` folder onto the page. You get a link instantly.
- **GitHub Pages**: create a new repository, upload everything inside `site`, then Settings > Pages > Deploy from branch.

**One-command updates (recommended once the site exists):** install the free Netlify CLI and sign in once,

```bash
npm install -g netlify-cli
netlify login
```

then every change goes live with `designlead publish`, which rebuilds the site and uploads it. Put your site
name under `[kit] netlify_site` so it never asks; `designlead publish --draft` gives a private preview link first.

Then set your link in `designlead.toml` and regenerate, so every link and QR code points to it:

```toml
[kit]
base_url = "https://your-site.netlify.app"
```

Current base: `{base}`

## 2. This week

1. Google Business Profile and free directory listings, with the copy in `messages.md`.
2. Message past clients for referrals (`messages.md`), each with their own link from `links.md`.
3. Join the resident groups for the projects in `links.md`, and reply whenever someone asks for a designer.
4. Print `flyers.html` and, with permission, put one up in each building's lobby or lift.

## 3. When an owner messages you on WhatsApp

Paste their message into designlead; it reads the details and the `Ref:` line:

```bash
designlead add --whatsapp "<paste the whole message>"
```

They land in the dashboard as an inbound lead with consent, scored and with follow-ups scheduled.
"""


PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp", ".avif"}
VIDEO_TYPES = {".mp4", ".webm", ".m4v"}
_YT = re.compile(r"(?:youtu\.be/|youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/))([A-Za-z0-9_-]{11})")
_PLAY = ('<svg viewBox="0 0 44 44" aria-hidden="true"><circle cx="22" cy="22" r="21" fill="none" stroke="currentColor"/>'
         '<path d="M18 15v14l11-7z" fill="currentColor"/></svg>')


def _section(sid: str, title: str, lede: str, body: str) -> str:
    return (f'<section id="{sid}"><div class="wrap"><div class="head"><h2>{title}</h2><p>{lede}</p></div>'
            f'{body}</div></section>')


def _copy_media(folder: Path, types: set[str], dest: Path, prefix: str, limit: int) -> list[str]:
    """Copy your own files into the site under neutral names; returns the published names."""
    files = sorted(p for p in folder.glob("*") if p.is_file() and p.suffix.lower() in types)[:limit] if folder.is_dir() else []
    if dest.exists():
        shutil.rmtree(dest)
    if not files:
        return []
    dest.mkdir(parents=True)
    names = []
    for i, p in enumerate(files, 1):
        names.append(f"{prefix}-{i:02d}{p.suffix.lower()}")
        shutil.copyfile(p, dest / names[-1])
    return names


def _photos(cfg: dict, site: Path, placeholders: bool = False) -> str:
    """Gallery from the studio's own project photos ([kit] photos_dir, default photos/). Empty without photos."""
    names = _copy_media(Path(cfg.get("kit", {}).get("photos_dir") or "photos"), PHOTO_TYPES, site / "img", "work", 12)
    alt = html.escape(f"Interior by {cfg['business']['name']}")
    figures = "".join(f'<figure><img src="img/{n}" alt="{alt}" loading="lazy"></figure>' for n in names)
    if not names and placeholders:
        figures = ('<figure class="ph"><div class="ph-box"><span>Photo of your finished work</span>'
                   '<small>Add 4 to 12 photos to photos/</small></div></figure>') * 5
    if not figures:
        return ""
    return _section("work", "Recent homes", "A few spaces we have designed and delivered.", f'<div class="gallery">{figures}</div>')


def youtube_id(url: str) -> str | None:
    m = _YT.search(str(url or ""))
    return m.group(1) if m else None


def _videos(cfg: dict, site: Path, placeholders: bool) -> str:
    """Walkthrough videos: your own files ([kit] videos_dir, default videos/) and YouTube links ([kit] youtube)."""
    k = cfg.get("kit", {})
    items = []
    for n in _copy_media(Path(k.get("videos_dir") or "videos"), VIDEO_TYPES, site / "videos", "home", 6):
        items.append(f'<figure class="vid"><video src="videos/{n}#t=0.1" controls preload="metadata" playsinline></video></figure>')
    for entry in k.get("youtube") or []:
        url, title = (entry.get("url"), entry.get("title")) if isinstance(entry, dict) else (entry, "")
        vid = youtube_id(url)
        if not vid:
            continue
        cap = f"<figcaption>{html.escape(str(title))}</figcaption>" if title else ""
        items.append(f'<figure class="vid"><iframe src="https://www.youtube-nocookie.com/embed/{vid}" loading="lazy" '
                     f'title="{html.escape(str(title) or "Home walkthrough")}" allow="encrypted-media; picture-in-picture; fullscreen" '
                     f'allowfullscreen></iframe>{cap}</figure>')
    if not items and placeholders:
        items = [f'<figure class="vid ph"><div class="ph-box">{_PLAY}<span>Client home walkthrough</span>'
                 '<small>Add .mp4 files to videos/ or YouTube links under [kit] youtube</small></div></figure>'] * 3
    if not items:
        return ""
    return _section("videos", "Walk through our homes", "Short films of finished spaces, shot at handover.",
                    f'<div class="videos">{"".join(items[:6])}</div>')


def _reviews(cfg: dict, placeholders: bool) -> str:
    """Reviews from real clients only, entered under [[kit.review]] in designlead.toml."""
    k = cfg.get("kit", {})
    cards = []
    for r in k.get("review") or []:
        text, name = str(r.get("text") or "").strip(), str(r.get("name") or "").strip()
        if not text or not name:
            continue
        rating = r.get("rating")
        stars = ""
        if isinstance(rating, int) and 1 <= rating <= 5:
            stars = f'<div class="stars" aria-label="{rating} out of 5">{"&#9733;" * rating}</div>'
        meta = ", ".join(html.escape(str(r[x])) for x in ("area", "project") if r.get(x))
        via = f" (on {html.escape(str(r['source']))})" if r.get("source") else ""
        cards.append(f'<figure class="review">{stars}<blockquote>{html.escape(text[:600])}</blockquote>'
                     f'<figcaption><strong>{html.escape(name)}</strong>{meta}{via}</figcaption></figure>')
    if not cards and placeholders:
        cards = ['<figure class="review ph"><div class="stars">&#9733;&#9733;&#9733;&#9733;&#9733;</div>'
                 '<blockquote>A real review from one of your clients goes here, in their own words.</blockquote>'
                 '<figcaption><strong>Client name</strong>Area, project<br>'
                 '<small>Add it under [[kit.review]] in designlead.toml</small></figcaption></figure>'] * 3
    if not cards:
        return ""
    more = ""
    url = str(k.get("reviews_url") or "")
    if url.lower().startswith(("https://", "http://")):
        more = f'<div class="all"><a class="pill" href="{html.escape(url)}" target="_blank" rel="noopener">Read all reviews</a></div>'
    return _section("reviews", "What our clients say", "Families we have designed for, in their own words.",
                    f'<div class="reviews">{"".join(cards)}</div>{more}')


def build(cfg: dict, db: DB, out: str | Path = "kit", base_url: str | None = None, placeholders: bool = False) -> dict:
    out = Path(out)
    (out / "site").mkdir(parents=True, exist_ok=True)
    b = cfg["business"]
    base = (base_url or cfg.get("kit", {}).get("base_url") or "https://YOUR-SITE.netlify.app").rstrip("/")
    missing = [k for k, bad in (("name", "Your Studio"), ("owner", "Your Name"), ("whatsapp", ""),
                                ("portfolio_url", "https://instagram.com/your_studio")) if str(b.get(k) or "") == bad]
    if "YOUR-SITE" in base:
        missing.append("[kit] base_url (after you host site/index.html)")
    items = projects(db)
    site = out / "site"
    sections = {"GALLERY": _photos(cfg, site, placeholders), "VIDEOS": _videos(cfg, site, placeholders), "REVIEWS": _reviews(cfg, placeholders)}
    if placeholders:
        sections["PREVIEW_BANNER"] = ('<div class="preview-banner">Preview with placeholders. Do not upload this build: '
                                     'run designlead kit without --placeholders first.</div>')
    (site / "index.html").write_text(render_landing_page(cfg, contact="contact.html", sections=sections), encoding="utf-8")
    (site / "contact.html").write_text(render_enquiry_page(cfg, mode="whatsapp", home="index.html"), encoding="utf-8")
    (out / "flyers.html").write_text(_flyers(cfg, base, items), encoding="utf-8")
    (out / "links.md").write_text(_links(cfg, base, items), encoding="utf-8")
    (out / "messages.md").write_text(_messages(cfg, base, items), encoding="utf-8")
    (out / "README.md").write_text(_readme(cfg, base, missing), encoding="utf-8")
    return {"out": str(out), "projects": len(items), "missing": missing, "base": base, "photos": sections["GALLERY"].count("<img"),
            "videos": sections["VIDEOS"].count('class="vid"') if not placeholders else 0,
            "reviews": sections["REVIEWS"].count('class="review"') if not placeholders else 0}


# ---------------------------------------------------------------------------------------------- publish

def netlify_command(site_dir: str | Path, site: str = "", draft: bool = False, message: str = "") -> list[str] | None:
    """The Netlify CLI call that uploads site_dir: live (--prod) by default, or a draft preview URL.
    None when the CLI is not installed (npm install -g netlify-cli)."""
    # On Windows npm installs netlify.cmd (plus a bash script and a .ps1 that can't be launched directly): use the .cmd.
    exe = (shutil.which("netlify.cmd") if sys.platform == "win32" else None) or shutil.which("netlify")
    if not exe:
        return None
    cmd = [exe, "deploy", "--dir", str(site_dir)]
    if not draft:
        cmd.append("--prod")
    if site:
        cmd += ["--site", site]
    if message:
        cmd += ["--message", message[:200]]
    return cmd


# ---------------------------------------------------------------------------------------------- WhatsApp in

_FIELDS = {"name": "name", "phone": "phone", "area": "locality", "property": "property_type", "scope": "project_scope",
           "budget": "budget", "start": "timeline", "note": "message", "ref": "source"}
_PROPERTY = {"flat / apartment": "apartment", "villa / bungalow": "villa", "office": "office",
             "shop / showroom": "retail", "clinic": "clinic", "restaurant / cafe": "restaurant"}
_SCOPE = {"full interior": "full", "some rooms": "partial", "kitchen / wardrobe only": "room", "commercial fit-out": "commercial"}


def parse_whatsapp(text: str) -> dict:
    """Read the message the kit's enquiry page sends ('Name: ...' lines). Unknown lines are kept as the note."""
    out: dict = {}
    extra = []
    for line in (text or "").splitlines():
        key, sep, value = line.partition(":")
        k = _FIELDS.get(key.strip().lower()) if sep else None
        if k and value.strip():
            out[k] = value.strip()
        elif line.strip() and not line.lower().startswith("hi, i'd like"):
            extra.append(line.strip())
    if "property_type" in out:
        prop, _, bhk = out["property_type"].partition(",")
        out["property_type"] = _PROPERTY.get(prop.strip().lower(), prop.strip().lower())
        if bhk.strip():
            out["bhk"] = bhk.strip()
    if "project_scope" in out:
        out["project_scope"] = _SCOPE.get(out["project_scope"].lower(), out["project_scope"].lower())
    if "locality" in out and "," in out["locality"]:
        out["locality"], out["city"] = [x.strip() for x in out["locality"].split(",", 1)]
    for k in ("budget", "timeline"):
        if out.get(k, "").lower().startswith("not sure"):
            out.pop(k)
    if extra:
        out["message"] = (out.get("message", "") + " " + " ".join(extra)).strip()
    return out
