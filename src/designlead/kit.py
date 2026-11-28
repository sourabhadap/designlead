"""The free outreach kit: everything needed to bring flat owners to you without spending money.

`designlead kit` writes a folder with:
  site/             the studio website, no server needed: host it free (Netlify Drop, GitHub Pages)
    index.html      landing page; every button leads to contact.html and keeps the ?src= tracking
    contact.html    the enquiry form in WhatsApp mode
    img/            your own project photos, copied from [kit] photos_dir (default: photos/)
  links.md          one tracked link per channel and per project, so `stats` shows what actually works
  flyers.html       a printable A4 QR flyer for each handover project (print to PDF from the browser)
  messages.md       ready-to-post texts: resident-group replies, referral asks, captions, listing copy
  README.md         the step-by-step plan for the week

Every owner who arrives through the kit contacted you themselves, with their consent.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from urllib.parse import quote

import shutil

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

Photos: put 4 to 12 of your own finished-project photos in a `photos/` folder next to `designlead.toml`
(or set `[kit] photos_dir`) and run `designlead kit` again; they appear as a gallery on the landing page.
Use only photos of your own work.

Free hosting, pick one:
- **Netlify Drop**: open app.netlify.com/drop and drag the whole `site` folder onto the page. You get a link instantly.
- **GitHub Pages**: create a new repository, upload everything inside `site`, then Settings > Pages > Deploy from branch.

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


def _photos(cfg: dict, site: Path) -> str:
    """Copy the studio's own project photos into site/img and return the gallery section (empty without photos)."""
    folder = Path(cfg.get("kit", {}).get("photos_dir") or "photos")
    files = sorted(p for p in folder.glob("*") if p.is_file() and p.suffix.lower() in PHOTO_TYPES) if folder.is_dir() else []
    if not files:
        return ""
    img = site / "img"
    if img.exists():
        shutil.rmtree(img)
    img.mkdir(parents=True)
    alt = html.escape(f"Interior by {cfg['business']['name']}")
    figures = []
    for i, p in enumerate(files[:12], 1):
        name = f"work-{i:02d}{p.suffix.lower()}"
        shutil.copyfile(p, img / name)
        figures.append(f'<figure><img src="img/{name}" alt="{alt}" loading="lazy"></figure>')
    return ('<section id="work"><div class="wrap"><div class="head"><h2>Recent homes</h2>'
            '<p>A few spaces we have designed and delivered.</p></div>'
            f'<div class="gallery">{"".join(figures)}</div></div></section>')


def build(cfg: dict, db: DB, out: str | Path = "kit", base_url: str | None = None) -> dict:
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
    gallery = _photos(cfg, site)
    (site / "index.html").write_text(render_landing_page(cfg, contact="contact.html", gallery=gallery), encoding="utf-8")
    (site / "contact.html").write_text(render_enquiry_page(cfg, mode="whatsapp", home="index.html"), encoding="utf-8")
    (out / "flyers.html").write_text(_flyers(cfg, base, items), encoding="utf-8")
    (out / "links.md").write_text(_links(cfg, base, items), encoding="utf-8")
    (out / "messages.md").write_text(_messages(cfg, base, items), encoding="utf-8")
    (out / "README.md").write_text(_readme(cfg, base, missing), encoding="utf-8")
    return {"out": str(out), "projects": len(items), "missing": missing, "base": base, "photos": gallery.count("<figure>")}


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
