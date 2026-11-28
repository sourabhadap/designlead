"""Command line interface: `designlead --help`."""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

from . import followup, playbook
from .config import config_path, default_text, load_config
from .db import DB, STAGES
from .ingest import LeadError, ingest
from .phone import display, normalize_in
from .scoring import score_lead
from .scoring.rules import tier_for


def _db(cfg: dict) -> DB:
    return DB(cfg["business"]["db_path"])


def cmd_init(args, cfg):
    p = config_path(args.config)
    if p.exists():
        print(f"{p} already exists; leaving it alone.")
    else:
        p.write_text(default_text(), encoding="utf-8")
        print(f"Wrote {p}. Edit your studio name, owner, WhatsApp number and service areas.")
    _db(load_config(args.config)).close()
    print("Database ready.")


def cmd_serve(args, cfg):
    from .capture.server import serve

    serve(cfg)


def cmd_dashboard(args, cfg):
    from .capture.dashboard import run_dashboard

    run_dashboard(cfg, args.port)


def cmd_import(args, cfg):
    from .sources.csv_import import read_rows

    db = _db(cfg)
    created = merged = bad = 0
    for row in read_rows(args.file, preset=args.preset):
        try:
            res = ingest(db, cfg, row, source=args.source or Path(args.file).stem, origin=args.origin,
                         consent=True if args.consent else None)
        except LeadError as e:
            bad += 1
            print(f"skipped: {e}: {row.get('name') or row}", file=sys.stderr)
            continue
        created += res["created"]
        merged += not res["created"]
    print(f"imported {created} new, {merged} merged, {bad} skipped")


def cmd_osm(args, cfg):
    from .sources import osm

    cats = cfg["osm"]["category"]
    if args.role:
        cats = [c for c in cats if c.get("role") == args.role]
    print(f"Querying OpenStreetMap for {len(cats)} categories (be gentle with the public server)...")
    rows = osm.parse(osm.fetch(cfg, cats), cats, cfg["osm"].get("area", []))
    with_phone = sum(1 for r in rows if r["phone"])
    print(f"found {len(rows)} named businesses, {with_phone} with a published phone number")
    if args.dry_run:
        for r in rows[:15]:
            print(f"  {r['name']} | {r['phone'] or '-'} | {r['_source']}")
        return
    db = _db(cfg)
    created = 0
    for r in rows:
        src = r.pop("_source")
        created += ingest(db, cfg, r, source=src, origin="outbound")["created"]
    print(f"stored {created} new outbound leads")


def _ai(cfg: dict, args) -> object:
    from . import ai

    logging.basicConfig(level=logging.WARNING, format="warning: %(message)s")
    if getattr(args, "no_review", False):
        cfg.setdefault("ai", {})["review"] = False
    return ai


def _models(ai, cfg: dict, task: str) -> str:
    worker = ai.model_for(task, cfg)
    return f"{worker}, reviewed by {ai.model_for(task + '-review', cfg)}" if ai.review_enabled(cfg) else f"{worker}, no review"


def cmd_discover(args, cfg):
    """Search the web for projects handed over recently, or soon, in your focus areas."""
    ai = _ai(cfg, args)
    areas = [a.strip() for a in (args.areas or "").split(",") if a.strip()] or \
        cfg["targeting"].get("priority_areas") or cfg["targeting"]["service_areas"][:3]
    db = _db(cfg)
    if args.kind == "partners":
        return _discover_partners(ai, args, cfg, db, areas)
    known = db.known_projects()
    print(f"Searching for projects in {', '.join(areas)} with possession between {args.months_back} months ago "
          f"and {args.months_ahead} months from now ({_models(ai, cfg, 'discover')}; skipping {len(known)} known).")
    print("This uses your own Claude login or API key and takes a few minutes...")
    res = ai.discover(cfg, areas, args.months_back, args.months_ahead, args.limit, db=db, known=known)
    found = res["kept"] if args.include_low else [f for f in res["kept"] if f["confidence"] != "low"]
    low = [f for f in res["kept"] if f not in found]
    for f in found:
        when = f"{-f['timeline']} mo ago" if f["timeline"] < 0 else f"in {f['timeline']} mo"
        print(f"  [{f['confidence']}{', reviewed' if f.get('reviewed') else ''}] {f['name']} ({f['locality']}), possession {when}")
    for d in res["dropped"]:
        print(f"  [discarded] {d['name']}: {d['discard_reason']}")
    if args.dry_run:
        print(f"{len(found)} kept, {len(res['dropped'])} discarded (runs are logged: designlead ai-usage). "
              "Run without --dry-run to save them.")
        return
    created = 0
    for f in found:
        payload = {k: v for k, v in f.items() if k not in ("confidence", "project", "reviewed")}
        created += ingest(db, cfg, payload, source=f"ai-discover:{f['confidence']}", origin="outbound")["created"]
    for d in res["dropped"] + [{**_low, "discard_reason": "low confidence"} for _low in low]:
        payload = {k: v for k, v in d.items() if k not in ("confidence", "project", "reviewed", "discard_reason")}
        r = ingest(db, cfg, payload, source="ai-discover:rejected", origin="outbound")
        if r["created"]:
            db.discard(r["id"], d["discard_reason"])
    print(f"saved {created} new builder lead(s) and {len(res['dropped']) + len(low)} discarded one(s) "
          "(browse them: designlead discarded). Next: designlead research --missing-contact 5")


def _discover_partners(ai, args, cfg, db, areas):
    """Businesses that meet flat owners first and could refer them to you for a fee or commission."""
    known = db.known_partners()
    projects = [p for p in db.known_projects()][:15]
    print(f"Searching for referral partners in {', '.join(areas)} ({_models(ai, cfg, 'partners')}; skipping {len(known)} known).")
    print("This uses your own Claude login or API key and takes a few minutes...")
    res = ai.find_partners(cfg, areas, projects, args.limit, db=db, known=known)
    found = res["kept"] if args.include_low else [f for f in res["kept"] if f["confidence"] != "low"]
    low = [f for f in res["kept"] if f not in found]
    for f in found:
        print(f"  [{f['confidence']}{', reviewed' if f.get('reviewed') else ''}] {ai.PARTNER_LABEL[f['partner_type']]}: "
              f"{f['name']} ({f['locality'] or '?'})")
    for d in res["dropped"]:
        print(f"  [discarded] {d['name']}: {d['discard_reason']}")
    if args.dry_run:
        print(f"{len(found)} kept, {len(res['dropped'])} discarded. Run without --dry-run to save them.")
        return
    created = 0
    skip = ("confidence", "reviewed", "partner_type", "discard_reason")
    for f in found:
        created += ingest(db, cfg, {k: v for k, v in f.items() if k not in skip},
                          source=f"ai-partners:{f['partner_type']}", origin="outbound")["created"]
    for d in res["dropped"] + [{**x, "discard_reason": "low confidence"} for x in low]:
        r = ingest(db, cfg, {k: v for k, v in d.items() if k not in skip}, source="ai-partners:rejected", origin="outbound")
        if r["created"]:
            db.discard(r["id"], d["discard_reason"])
    print(f"saved {created} partner(s) (dashboard: Partners filter) and {len(res['dropped']) + len(low)} discarded.")


def cmd_score(args, cfg):
    db = _db(cfg)
    leads = db.list_leads()
    if not args.all and not args.ai:
        leads = [lead for lead in leads if lead["tier"] is None]
    base = {lead["id"]: score_lead(lead, cfg) for lead in leads}
    if not args.ai:
        for lead in leads:
            b = base[lead["id"]]
            db.set_score(lead["id"], b.score, b.tier, b.reason_text)
        print(f"scored {len(leads)} leads")
        return

    ai = _ai(cfg, args)
    # Only spend tokens where a human will act: open hot/warm leads (cold too with --all-tiers).
    pool = [lead for lead in leads if base[lead["id"]].tier != "partner" and lead["stage"] in ("new", "contacted")
            and (args.all_tiers or base[lead["id"]].tier in ("hot", "warm"))]
    payload = [{**lead, "score": base[lead["id"]].score, "score_reason": base[lead["id"]].reason_text} for lead in pool]
    print(f"AI-qualifying up to {len(payload)} lead(s) ({_models(ai, cfg, 'qualify')}); unchanged leads are skipped...")
    results = ai.qualify_batch(payload, cfg, db, force=args.force)
    for lead in pool:
        b, q = base[lead["id"]], results.get(lead["id"])
        if not q:
            continue
        score = round(0.4 * b.score + 0.6 * q["score"])
        flags = f" Red flags: {', '.join(q['red_flags'])}." if q["red_flags"] else ""
        tag = "AI (reviewer corrected)" if q.get("reviewed") else "AI"
        note = f"{q['reason']}{flags}\nSuggested reply: {q['first_message']}"
        db.set_score(lead["id"], score, tier_for(score, cfg), f"{b.reason_text} | {tag}: {q['reason']}", note)
    fixed = sum(1 for q in results.values() if q.get("reviewed"))
    print(f"AI-scored {len(results)} lead(s), {fixed} corrected by the reviewer; "
          f"{len(pool) - len(results)} unchanged or skipped. Cost: designlead ai-usage")


def _print_research(lead: dict, res: dict) -> None:
    tag = "  (cached; --refresh to search again)" if res["cached"] else ("  (reviewed)" if res.get("reviewed") else "")
    print(f"#{lead['id']} {lead['name']}{tag}")
    print("   " + res["briefing"].replace("\n", "\n   "))
    if res.get("contact_phone") or res.get("contact_email"):
        opts = " ".join(f"--{k} \"{res['contact_' + k]}\"" for k in ("phone", "email") if res.get("contact_" + k))
        print(f"   Check the source, then save it: designlead contact {lead['id']} {opts}")
    print()


def cmd_research(args, cfg):
    ai = _ai(cfg, args)
    db = _db(cfg)
    if args.lead_id is not None:
        leads = [db.get_lead(args.lead_id)]
        if not leads[0]:
            sys.exit(f"no lead {args.lead_id}")
    elif args.missing_contact:
        leads = [lead for lead in db.list_leads() if lead["tier"] in ("hot", "warm")
                 and lead["stage"] in ("new", "contacted")
                 and not (lead["phone"] or lead["phone_raw"] or lead["email"])][: args.missing_contact]
        if not leads:
            print("Every hot or warm lead already has a contact. Nothing to research.")
            return
    else:
        sys.exit("give a lead id, or --missing-contact N")
    print(f"Researching {len(leads)} lead(s) ({_models(ai, cfg, 'research')})...")
    results = ai.research_many(leads, cfg, db, refresh=args.refresh)
    for lead in leads:
        res = results.get(lead["id"])
        if res is None:
            print(f"#{lead['id']} {lead['name']}: no briefing produced (see warnings above).")
            continue
        if not res["cached"]:
            db.set_note(lead["id"], res["briefing"])
        _print_research(lead, res)


def cmd_ai_usage(args, cfg):
    from datetime import datetime, timedelta

    db = _db(cfg)
    since = (datetime.now() - timedelta(days=args.days)).isoformat(timespec="seconds") if args.days else None
    rows = db.ai_usage(since)
    if not rows:
        print("No AI runs yet.")
        return
    print(f"AI usage {'in the last %d days' % args.days if args.days else 'all time'} "
          "(SDK estimates; on a Claude plan this counts against your plan limits):")
    total = 0.0
    for r in rows:
        total += r["cost"] or 0
        print(f"  {r['task']:<9} {r['model']:<7} runs={r['runs']:<4} ${r['cost'] or 0:>7.3f}  "
              f"in={r['input_tokens'] or 0:>8,} out={r['output_tokens'] or 0:>7,} "
              f"cached-in={r['cache_read'] or 0:>8,} web={r['web_calls'] or 0}")
    print(f"  total ${total:.3f}")


def cmd_contact(args, cfg):
    """Add a business contact you found (e.g. from the builder's own website), then rescore and schedule."""
    db = _db(cfg)
    lead = db.get_lead(args.lead_id)
    if not lead:
        sys.exit(f"no lead {args.lead_id}")
    if not (args.phone or args.email):
        sys.exit("give --phone and/or --email")
    db.set_contact(lead["id"], normalize_in(args.phone), args.phone, (args.email or "").lower() or None)
    lead = db.get_lead(lead["id"])
    s = score_lead(lead, cfg)
    db.set_score(lead["id"], s.score, s.tier, s.reason_text)
    new = followup.schedule(db, cfg, lead["id"]) if not db.has_tasks(lead["id"]) else []
    print(f"lead {lead['id']} is now {s.tier} ({s.score}); {len(new)} follow-up task(s) scheduled")


def cmd_leads(args, cfg):
    for lead in _db(cfg).list_leads(tier=args.tier, stage=args.stage):
        print(f"#{lead['id']:<4} {lead['tier'] or '-':<7} {lead['score'] if lead['score'] is not None else '-':>3}  "
              f"{(lead['name'] or '?')[:28]:<28} {display(lead['phone']):<16} {lead['stage']:<10} {lead['source'] or ''}")


def cmd_top(args, cfg):
    """The best leads to work right now, with why and what to say."""
    db = _db(cfg)
    pool = [
        lead for lead in db.list_leads()
        if lead["tier"] in ("hot", "warm") and lead["stage"] in ("new", "contacted")
        and not db.is_opted_out(lead["phone"])
    ]
    if not pool:
        print("No hot or warm leads waiting. Import or capture more (designlead import / osm / serve).")
        return
    for lead in pool[: args.n]:
        contact = display(lead["phone"]) if lead["phone"] else (lead["phone_raw"] or lead["email"] or "no contact yet")
        flag = "" if (lead["phone"] or lead["phone_raw"] or lead["email"]) else "  <- NEEDS CONTACT: designlead research"
        print(f"#{lead['id']} [{lead['tier'].upper()} {lead['score']}] {lead['name'] or '?'}  |  {contact}{flag}")
        print(f"   where : {lead['locality'] or lead['city'] or '?'}   source: {lead['source']}")
        print(f"   why   : {lead['score_reason']}")
        print(f"   angle : {playbook.angle(lead)}")
        if lead["ai_note"]:
            print(f"   AI    : {lead['ai_note'].splitlines()[0]}")
        print()


def cmd_today(args, cfg):
    tasks = followup.due(_db(cfg))
    if not tasks:
        print("Nothing due. Nice.")
        return
    for t in tasks:
        print(f"[task {t['id']}] {t['channel'].upper():<8} {t['name'] or '?'} ({display(t['phone'])}) tier={t['tier']}")
        print(f"    {t['body']}")
        if t.get("link"):
            print(f"    {t['link']}")
        print()
    print(f"{len(tasks)} due. After you act on one: designlead done <task id>")


def cmd_done(args, cfg):
    db = _db(cfg)
    for tid in args.task_ids:
        print(f"task {tid}: {'done' if db.set_task_status(tid, 'done') else 'not found'}")


def cmd_stage(args, cfg):
    db = _db(cfg)
    if not db.get_lead(args.lead_id):
        sys.exit(f"no lead {args.lead_id}")
    cancelled = followup.mark_stage(db, args.lead_id, args.stage)
    print(f"lead {args.lead_id} -> {args.stage}" + (f" ({cancelled} automated follow-ups cancelled)" if cancelled else ""))


def cmd_kit(args, cfg):
    from . import kit

    res = kit.build(cfg, _db(cfg), args.out, args.base_url, placeholders=args.placeholders)
    print(f"Wrote the free outreach kit to {res['out']}/ ({res['projects']} project flyer(s), {res['photos']} photo(s), "
          f"{res['videos']} video(s), {res['reviews']} review(s)). Start with {res['out']}/README.md")
    if args.placeholders:
        print("PREVIEW ONLY: empty sections show labelled placeholders. Run designlead kit again without "
              "--placeholders before you upload the site.")
    if res["missing"]:
        print("Still to fill in designlead.toml, then run designlead kit again: " + ", ".join(res["missing"]))


def cmd_publish(args, cfg):
    """Rebuild the website and upload it to Netlify in one step."""
    import subprocess

    from . import kit

    res = kit.build(cfg, _db(cfg), args.out)
    blocking = [m for m in res["missing"] if not m.startswith("[kit] base_url")]
    if blocking:
        sys.exit("Not publishing: the site still has placeholder details. Fill in designlead.toml first: " + ", ".join(blocking))
    site_dir = Path(args.out) / "site"
    print(f"Built {site_dir}/ ({res['photos']} photo(s), {res['videos']} video(s), {res['reviews']} review(s)).")
    site = args.site or str(cfg.get("kit", {}).get("netlify_site") or "")
    cmd = kit.netlify_command(site_dir, site, draft=args.draft, message=args.message or "designlead publish")
    if cmd is None:
        sys.exit("The Netlify CLI is not installed. Install it once with:\n  npm install -g netlify-cli\n"
                 "then sign in with:  netlify login")
    if not site:
        print("No [kit] netlify_site set, so Netlify will ask which site to use (pick your existing one).")
    print(("Uploading a draft preview" if args.draft else "Publishing live") + " to Netlify...")
    code = subprocess.call(cmd)
    if code:
        sys.exit(f"Netlify deploy failed (exit {code}). If it says you are not logged in, run: netlify login")


def cmd_add(args, cfg):
    """Log an enquiry that reached you (WhatsApp, a call, a walk-in)."""
    from . import kit

    payload = kit.parse_whatsapp(args.whatsapp) if args.whatsapp else {}
    for k in ("name", "phone", "locality", "message"):
        if getattr(args, k):
            payload[k] = getattr(args, k)
    source = args.source or payload.pop("source", None) or ("whatsapp" if args.whatsapp else "manual")
    consent = bool(args.whatsapp) or args.consent  # they messaged you themselves
    try:
        res = ingest(_db(cfg), cfg, payload, source=source, origin="inbound", consent=consent)
    except LeadError as e:
        sys.exit(f"could not add: {e}")
    verb = "added" if res["created"] else "merged into existing lead"
    print(f"{verb} #{res['id']} ({res['tier']}, score {res['score']}, source {source}); {res['tasks']} follow-up(s) scheduled")


def cmd_discard(args, cfg):
    db = _db(cfg)
    for lid in args.lead_ids:
        if not db.get_lead(lid):
            print(f"no lead {lid}")
            continue
        cancelled = db.discard(lid, args.reason or "")
        print(f"lead {lid} discarded" + (f" ({cancelled} follow-ups cancelled)" if cancelled else ""))


def cmd_restore(args, cfg):
    db = _db(cfg)
    for lid in args.lead_ids:
        lead = db.get_lead(lid)
        if not lead:
            print(f"no lead {lid}")
            continue
        db.restore(lid)
        if not db.pending_tasks(lid):
            followup.schedule(db, cfg, lid)
        print(f"lead {lid} restored")


def cmd_discarded(args, cfg):
    leads = _db(cfg).list_leads(discarded=True)
    if not leads:
        print("No discarded leads.")
        return
    for lead in leads:
        print(f"#{lead['id']:<4} {lead['discarded_at'][:10]}  {(lead['name'] or '?')[:40]:<40} {lead['discard_reason'] or ''}")


def cmd_stop(args, cfg):
    phone = normalize_in(args.phone)
    if not phone:
        sys.exit("that is not a valid Indian mobile number")
    _db(cfg).add_optout(phone)
    print(f"{display(phone)} opted out; all pending messages cancelled.")


def cmd_stats(args, cfg):
    s = _db(cfg).stats()
    print(f"total leads: {s['total']}  (discarded: {s['discarded']}, opted out: {s['opted_out']})")
    print("by tier :", s["by_tier"])
    print("by stage:", s["by_stage"])
    print("by source:")
    for r in s["by_source"]:
        won = r["won"] or 0
        print(f"  {r['source']:<28} leads={r['leads']:<4} won={won:<3} win-rate={won / r['leads']:.0%}")


def cmd_export(args, cfg):
    leads = _db(cfg).list_leads()
    if not leads:
        sys.exit("no leads to export")
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(leads[0].keys()))
        w.writeheader()
        w.writerows(leads)
    print(f"wrote {len(leads)} leads to {args.out}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="designlead", description="Free lead pipeline for interior designers.")
    p.add_argument("--config", help="path to designlead.toml (default ./designlead.toml)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create designlead.toml and the database").set_defaults(fn=cmd_init)
    sub.add_parser("serve", help="run the enquiry page + lead API").set_defaults(fn=cmd_serve)

    s = sub.add_parser("dashboard", help="private local web UI for leads, today's tasks and stats")
    s.add_argument("--port", type=int, help="default 8090 (or [dashboard] port in designlead.toml)")
    s.set_defaults(fn=cmd_dashboard)

    s = sub.add_parser("import", help="import leads from a CSV file")
    s.add_argument("file")
    s.add_argument("--preset", choices=["rera"], help="column layout of the file")
    s.add_argument("--origin", choices=["inbound", "outbound"], default="outbound")
    s.add_argument("--consent", action="store_true",
                   help="I confirm everyone in this file asked to be contacted (e.g. my own form export)")
    s.add_argument("--source", help="label for reporting (default: file name)")
    s.set_defaults(fn=cmd_import)

    s = sub.add_parser("osm", help="find local businesses on OpenStreetMap")
    s.add_argument("--role", choices=["client", "partner"])
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_osm)

    s = sub.add_parser("discover", help="AI web search: projects handing over in your areas, or partners who can refer flat owners")
    s.add_argument("--kind", choices=["projects", "partners"], default="projects",
                   help="projects: handovers in your area (default); partners: brokers, society managers, movers, "
                        "lead marketplaces and agencies that can refer flat owners for a fee")
    s.add_argument("--areas", help="comma-separated, e.g. 'Kalyan,Dombivli,Thane' (default: priority_areas)")
    s.add_argument("--months-back", type=int, default=9, help="possession up to this many months ago (default 9)")
    s.add_argument("--months-ahead", type=int, default=6, help="possession up to this many months ahead (default 6)")
    s.add_argument("--limit", type=int, default=10)
    s.add_argument("--include-low", action="store_true", help="also keep low-confidence results")
    s.add_argument("--dry-run", action="store_true", help="show results without saving")
    s.add_argument("--no-review", action="store_true", help="skip the reviewer step (cheaper, less reliable)")
    s.set_defaults(fn=cmd_discover)

    s = sub.add_parser("score", help="(re)score leads")
    s.add_argument("--ai", action="store_true", help="refine open hot/warm leads with Claude (batched, cached)")
    s.add_argument("--all", action="store_true", help="rescore everything, not just unscored leads")
    s.add_argument("--all-tiers", action="store_true", help="with --ai, include cold leads too")
    s.add_argument("--force", action="store_true", help="with --ai, ignore the cache and re-send unchanged leads")
    s.add_argument("--no-review", action="store_true", help="with --ai, skip the reviewer step")
    s.set_defaults(fn=cmd_score)

    s = sub.add_parser("research", help="AI call briefing + published contact (web search, cached)")
    s.add_argument("lead_id", type=int, nargs="?")
    s.add_argument("--missing-contact", type=int, metavar="N", help="research the top N hot/warm leads with no contact")
    s.add_argument("--refresh", action="store_true", help="search again even if a briefing is cached")
    s.add_argument("--no-review", action="store_true", help="skip the reviewer step")
    s.set_defaults(fn=cmd_research)

    s = sub.add_parser("ai-usage", help="what the AI runs have cost, by task and model")
    s.add_argument("--days", type=int, default=30, help="look back this many days (0 = all time)")
    s.set_defaults(fn=cmd_ai_usage)

    s = sub.add_parser("contact", help="add a phone/email you found for a lead, then rescore")
    s.add_argument("lead_id", type=int)
    s.add_argument("--phone")
    s.add_argument("--email")
    s.set_defaults(fn=cmd_contact)

    s = sub.add_parser("leads", help="list leads")
    s.add_argument("--tier", choices=["hot", "warm", "cold", "partner"])
    s.add_argument("--stage", choices=STAGES)
    s.set_defaults(fn=cmd_leads)

    s = sub.add_parser("top", help="best leads to work right now, with why and what to say")
    s.add_argument("-n", type=int, default=10)
    s.set_defaults(fn=cmd_top)

    sub.add_parser("today", help="what to send/call today, with click-to-send links").set_defaults(fn=cmd_today)

    s = sub.add_parser("done", help="mark tasks done")
    s.add_argument("task_ids", type=int, nargs="+")
    s.set_defaults(fn=cmd_done)

    s = sub.add_parser("stage", help="move a lead (replied/site_visit/quote/won/lost stop automation)")
    s.add_argument("lead_id", type=int)
    s.add_argument("stage", choices=STAGES)
    s.set_defaults(fn=cmd_stage)

    s = sub.add_parser("stop", help="record an opt-out (someone replied STOP)")
    s.add_argument("phone")
    s.set_defaults(fn=cmd_stop)

    s = sub.add_parser("kit", help="free outreach kit: hosted enquiry page, tracked links, QR flyers, messages")
    s.add_argument("--out", default="kit", help="folder to write (default ./kit)")
    s.add_argument("--placeholders", action="store_true",
                   help="preview the site layout with labelled empty slots for photos, videos and reviews (never upload this build)")
    s.add_argument("--base-url", help="where you host kit/site/index.html (or set [kit] base_url)")
    s.set_defaults(fn=cmd_kit)

    s = sub.add_parser("publish", help="rebuild the website and put it live on Netlify (needs: npm install -g netlify-cli)")
    s.add_argument("--out", default="kit", help="kit folder to build into (default ./kit)")
    s.add_argument("--site", help="Netlify site name or ID (or set [kit] netlify_site)")
    s.add_argument("--draft", action="store_true", help="upload to a private preview link instead of the live site")
    s.add_argument("--message", help="a note for this deploy, shown in Netlify's deploy list")
    s.set_defaults(fn=cmd_publish)

    s = sub.add_parser("add", help="log an enquiry that reached you, e.g. paste a WhatsApp message")
    s.add_argument("--whatsapp", metavar="TEXT", help="paste the message the kit's page sent you")
    s.add_argument("--name")
    s.add_argument("--phone")
    s.add_argument("--locality")
    s.add_argument("--message")
    s.add_argument("--source", help="where it came from, e.g. ref-mehta or flyer-runwal")
    s.add_argument("--consent", action="store_true", help="they asked to be contacted (implied with --whatsapp)")
    s.set_defaults(fn=cmd_add)

    s = sub.add_parser("discard", help="hide leads that aren't a fit (they stay browsable and can be restored)")
    s.add_argument("lead_ids", type=int, nargs="+")
    s.add_argument("--reason", help="why, e.g. 'not a fit' or 'duplicate'")
    s.set_defaults(fn=cmd_discard)

    s = sub.add_parser("restore", help="bring discarded leads back")
    s.add_argument("lead_ids", type=int, nargs="+")
    s.set_defaults(fn=cmd_restore)

    sub.add_parser("discarded", help="list discarded leads and why").set_defaults(fn=cmd_discarded)

    sub.add_parser("stats", help="funnel and source report").set_defaults(fn=cmd_stats)

    s = sub.add_parser("export", help="export all leads to CSV")
    s.add_argument("out")
    s.set_defaults(fn=cmd_export)
    return p


def _safe_console() -> None:
    """Windows consoles and redirected output may not be UTF-8; never crash printing a lead's name."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(errors="replace")


def main(argv: list[str] | None = None) -> None:
    _safe_console()
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    try:
        args.fn(args, cfg)
    except Exception as e:  # friendly message for expected failures, traceback with DESIGNLEAD_DEBUG
        import os

        if os.environ.get("DESIGNLEAD_DEBUG"):
            raise
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
