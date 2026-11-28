"""SQLite storage. One file, no server, no cost."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  dedupe_key TEXT NOT NULL UNIQUE,
  name TEXT, phone TEXT, phone_raw TEXT, email TEXT,
  city TEXT, locality TEXT,
  property_type TEXT, bhk INTEGER, project_scope TEXT,
  budget_lakh REAL, timeline_months INTEGER,
  message TEXT, source TEXT,
  origin TEXT NOT NULL DEFAULT 'inbound',
  consent INTEGER NOT NULL DEFAULT 0,
  score INTEGER, tier TEXT, score_reason TEXT, ai_note TEXT,
  stage TEXT NOT NULL DEFAULT 'new',
  notes TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lead_id INTEGER NOT NULL REFERENCES leads(id),
  due_date TEXT NOT NULL,
  step TEXT NOT NULL,
  channel TEXT NOT NULL,
  body TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS optout (phone TEXT PRIMARY KEY, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lead_id INTEGER, at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(status, due_date);
"""

LEAD_FIELDS = (
    "name", "phone", "phone_raw", "email", "city", "locality", "property_type", "bhk",
    "project_scope", "budget_lakh", "timeline_months", "message", "source", "origin",
    "consent", "notes",
)
STAGES = ("new", "contacted", "replied", "site_visit", "quote", "won", "lost")


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class DB:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    # --- leads -------------------------------------------------------------
    def upsert_lead(self, fields: dict, dedupe_key: str) -> tuple[int, bool]:
        """Insert a lead, or merge into the existing one. Returns (id, created)."""
        row = self.conn.execute("SELECT * FROM leads WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
        if row is None:
            cols = [f for f in LEAD_FIELDS if f in fields]
            sql = f"INSERT INTO leads (created_at, dedupe_key, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})"
            cur = self.conn.execute(sql, [now(), dedupe_key, *[fields[c] for c in cols]])
            self.conn.commit()
            return cur.lastrowid, True
        updates = {}
        for f in LEAD_FIELDS:
            if f in ("origin", "consent", "source"):
                continue
            if row[f] in (None, "") and fields.get(f) not in (None, ""):
                updates[f] = fields[f]
        if fields.get("consent") and not row["consent"]:
            updates["consent"] = 1  # they have since opted in
            updates["origin"] = "inbound"
        if updates:
            sets = ", ".join(f"{k} = ?" for k in updates)
            self.conn.execute(f"UPDATE leads SET {sets} WHERE id = ?", [*updates.values(), row["id"]])
        self.conn.commit()
        return row["id"], False

    def find_by_key(self, dedupe_key: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM leads WHERE dedupe_key = ?", (dedupe_key,)).fetchone()
        return dict(row) if row else None

    def get_lead(self, lead_id: int) -> dict | None:
        row = self.conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return dict(row) if row else None

    def list_leads(self, tier: str | None = None, stage: str | None = None) -> list[dict]:
        sql, args = "SELECT * FROM leads WHERE 1=1", []
        if tier:
            sql += " AND tier = ?"
            args.append(tier)
        if stage:
            sql += " AND stage = ?"
            args.append(stage)
        sql += " ORDER BY COALESCE(score, -1) DESC, id DESC"
        return [dict(r) for r in self.conn.execute(sql, args)]

    def set_score(self, lead_id: int, score: int, tier: str, reason: str, ai_note: str | None = None) -> None:
        self.conn.execute(
            "UPDATE leads SET score = ?, tier = ?, score_reason = ?, ai_note = COALESCE(?, ai_note) WHERE id = ?",
            (score, tier, reason, ai_note, lead_id),
        )
        self.conn.commit()

    def set_stage(self, lead_id: int, stage: str) -> None:
        if stage not in STAGES:
            raise ValueError(f"stage must be one of {', '.join(STAGES)}")
        self.conn.execute("UPDATE leads SET stage = ? WHERE id = ?", (stage, lead_id))
        self.add_event(lead_id, "stage", stage)
        self.conn.commit()

    def set_contact(self, lead_id: int, phone: str | None, phone_raw: str | None, email: str | None) -> None:
        self.conn.execute(
            "UPDATE leads SET phone = COALESCE(?, phone), phone_raw = COALESCE(?, phone_raw), "
            "email = COALESCE(?, email) WHERE id = ?",
            (phone, phone_raw, email, lead_id),
        )
        self.conn.commit()

    def set_note(self, lead_id: int, ai_note: str) -> None:
        self.conn.execute("UPDATE leads SET ai_note = ? WHERE id = ?", (ai_note, lead_id))
        self.conn.commit()

    # --- tasks -------------------------------------------------------------
    def add_task(self, lead_id: int, due_date: str, step: str, channel: str, body: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO tasks (lead_id, due_date, step, channel, body, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (lead_id, due_date, step, channel, body, now()),
        )
        self.conn.commit()
        return cur.lastrowid

    def has_tasks(self, lead_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM tasks WHERE lead_id = ? LIMIT 1", (lead_id,)).fetchone() is not None

    def pending_tasks(self, lead_id: int | None = None) -> list[dict]:
        sql = "SELECT * FROM tasks WHERE status = 'pending'"
        args: list = []
        if lead_id is not None:
            sql += " AND lead_id = ?"
            args.append(lead_id)
        return [dict(r) for r in self.conn.execute(sql + " ORDER BY due_date, id", args)]

    def due_tasks(self, today: str) -> list[dict]:
        sql = (
            "SELECT t.*, l.name, l.phone, l.phone_raw, l.tier, l.consent, l.stage "
            "FROM tasks t JOIN leads l ON l.id = t.lead_id "
            "WHERE t.status = 'pending' AND t.due_date <= ? ORDER BY t.due_date, t.id"
        )
        return [dict(r) for r in self.conn.execute(sql, (today,))]

    def set_task_status(self, task_id: int, status: str) -> bool:
        cur = self.conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        self.conn.commit()
        return cur.rowcount > 0

    def cancel_pending(self, lead_id: int) -> int:
        cur = self.conn.execute(
            "UPDATE tasks SET status = 'skipped' WHERE lead_id = ? AND status = 'pending'", (lead_id,)
        )
        self.conn.commit()
        return cur.rowcount

    # --- opt-out -----------------------------------------------------------
    def add_optout(self, phone: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO optout (phone, at) VALUES (?, ?)", (phone, now()))
        self.conn.execute(
            "UPDATE tasks SET status = 'skipped' WHERE status = 'pending' AND lead_id IN "
            "(SELECT id FROM leads WHERE phone = ?)",
            (phone,),
        )
        self.conn.commit()

    def is_opted_out(self, phone: str | None) -> bool:
        if not phone:
            return False
        return self.conn.execute("SELECT 1 FROM optout WHERE phone = ?", (phone,)).fetchone() is not None

    # --- events / stats ----------------------------------------------------
    def add_event(self, lead_id: int | None, kind: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO events (lead_id, at, kind, detail) VALUES (?, ?, ?, ?)", (lead_id, now(), kind, detail)
        )
        self.conn.commit()

    def stats(self) -> dict:
        q = self.conn.execute
        return {
            "total": q("SELECT COUNT(*) FROM leads").fetchone()[0],
            "by_tier": {r[0] or "unscored": r[1] for r in q("SELECT tier, COUNT(*) FROM leads GROUP BY tier")},
            "by_stage": {r[0]: r[1] for r in q("SELECT stage, COUNT(*) FROM leads GROUP BY stage")},
            "by_source": [
                {"source": r[0] or "unknown", "leads": r[1], "won": r[2]}
                for r in q(
                    "SELECT source, COUNT(*), SUM(stage = 'won') FROM leads GROUP BY source ORDER BY COUNT(*) DESC"
                )
            ],
            "opted_out": q("SELECT COUNT(*) FROM optout").fetchone()[0],
        }
