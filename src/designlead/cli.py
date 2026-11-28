"""Command line interface: `designlead --help`."""

from __future__ import annotations

import argparse
import csv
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
    rows = osm.parse(osm.fetch(cfg, cats), cats)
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


def cmd_score(args, cfg):
    db = _db(cfg)
    leads = db.list_leads()
    if not args.all:
        leads = [lead for lead in leads if lead["tier"] is None or args.ai]
    use_ai = args.ai
    if use_ai:
        from . import ai

    done = 0
    for lead in leads:
        base = score_lead(lead, cfg)
        score, tier, reason, note = base.score, base.tier, base.reason_text, None
        if use_ai and base.tier != "partner":
            q = ai.qualify({**lead, "score": base.score, "score_reason": base.reason_text}, cfg)
            if q:
                score = round(0.4 * base.score + 0.6 * q["score"])
                tier = tier_for(score, cfg)
                reason = f"{base.reason_text} | AI: {q['reason']}"
                flags = f" Red flags: {', '.join(q['red_flags'])}." if q["red_flags"] else ""
                note = f"{q['reason']}{flags}\nSuggested reply: {q['first_message']}"
        db.set_score(lead["id"], score, tier, reason, note)
        done += 1
    print(f"scored {done} leads{' (with AI)' if use_ai else ''}")


def cmd_research(args, cfg):
    from . import ai

    db = _db(cfg)
    lead = db.get_lead(args.lead_id)
    if not lead:
        sys.exit(f"no lead {args.lead_id}")
    note = ai.research(lead, cfg)
    if note:
        db.set_note(lead["id"], note)
    print(note or "No briefing produced (see warnings above).")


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


def cmd_stop(args, cfg):
    phone = normalize_in(args.phone)
    if not phone:
        sys.exit("that is not a valid Indian mobile number")
    _db(cfg).add_optout(phone)
    print(f"{display(phone)} opted out; all pending messages cancelled.")


def cmd_stats(args, cfg):
    s = _db(cfg).stats()
    print(f"total leads: {s['total']}  (opted out: {s['opted_out']})")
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

    s = sub.add_parser("score", help="(re)score leads")
    s.add_argument("--ai", action="store_true", help="refine with Claude (needs your own Claude login or API key)")
    s.add_argument("--all", action="store_true", help="rescore everything, not just unscored leads")
    s.set_defaults(fn=cmd_score)

    s = sub.add_parser("research", help="AI call briefing for one lead (web search)")
    s.add_argument("lead_id", type=int)
    s.set_defaults(fn=cmd_research)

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
