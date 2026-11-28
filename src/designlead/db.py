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
  notes TEXT,
  discarded_at TEXT, discard_reason TEXT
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
-- Every Claude run: what it cost and what it returned (so nothing paid for is ever lost).
CREATE TABLE IF NOT EXISTS ai_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL, task TEXT NOT NULL, model TEXT, status TEXT,
  cost_usd REAL NOT NULL DEFAULT 0,
  input_tokens INTEGER, output_tokens INTEGER, cache_read_tokens INTEGER, cache_write_tokens INTEGER,
  turns INTEGER, duration_ms INTEGER, web_calls INTEGER, input_hash TEXT, output TEXT
);
-- Latest AI result per lead and task, keyed by a hash of the input: unchanged leads are not re-sent.
CREATE TABLE IF NOT EXISTS ai_results (
  lead_id INTEGER NOT NULL, task TEXT NOT NULL, input_hash TEXT NOT NULL, run_id INTEGER,
  output TEXT NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY (lead_id, task)
);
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
        self._migrate()

    def _migrate(self) -> None:
        """Add columns introduced after a database was created."""
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(leads)")}
        for col in ("discarded_at", "discard_reason"):
            if col not in cols:
                self.conn.execute(f"ALTER TABLE leads ADD COLUMN {col} TEXT")
        self.conn.commit()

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

    def list_leads(self, tier: str | None = None, stage: str | None = None, discarded: bool = False) -> list[dict]:
        """Active leads by default; discarded=True lists only the discarded ones."""
        sql = "SELECT * FROM leads WHERE discarded_at IS " + ("NOT NULL" if discarded else "NULL")
        args: list = []
        if tier:
            sql += " AND tier = ?"
            args.append(tier)
        if stage:
            sql += " AND stage = ?"
            args.append(stage)
        sql += " ORDER BY discarded_at DESC, id DESC" if discarded else " ORDER BY COALESCE(score, -1) DESC, id DESC"
        return [dict(r) for r in self.conn.execute(sql, args)]

    def discard(self, lead_id: int, reason: str = "") -> int:
        """Hide a lead from every working list and stop its follow-ups. Returns cancelled task count."""
        self.conn.execute("UPDATE leads SET discarded_at = ?, discard_reason = ? WHERE id = ?",
                          (now(), (reason or "").strip()[:300] or None, lead_id))
        self.add_event(lead_id, "discarded", reason or "")
        return self.cancel_pending(lead_id)

    def restore(self, lead_id: int) -> None:
        self.conn.execute("UPDATE leads SET discarded_at = NULL, discard_reason = NULL WHERE id = ?", (lead_id,))
        self.add_event(lead_id, "restored", "")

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
            "WHERE t.status = 'pending' AND t.due_date <= ? AND l.discarded_at IS NULL ORDER BY t.due_date, t.id"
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

    # --- AI runs and cache -------------------------------------------------
    def log_ai_run(self, task: str, model: str, status: str, cost_usd: float, input_tokens: int,
                   output_tokens: int, cache_read: int, cache_write: int, turns: int, duration_ms: int,
                   web_calls: int, input_hash: str, output: str) -> int:
        cur = self.conn.execute(
            "INSERT INTO ai_runs (at, task, model, status, cost_usd, input_tokens, output_tokens, cache_read_tokens, "
            "cache_write_tokens, turns, duration_ms, web_calls, input_hash, output) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (now(), task, model, status, cost_usd, input_tokens, output_tokens, cache_read, cache_write,
             turns, duration_ms, web_calls, input_hash, output),
        )
        self.conn.commit()
        return cur.lastrowid

    def ai_result_hash(self, lead_id: int, task: str) -> str | None:
        row = self.conn.execute("SELECT input_hash FROM ai_results WHERE lead_id = ? AND task = ?",
                                (lead_id, task)).fetchone()
        return row[0] if row else None

    def get_ai_result(self, lead_id: int, task: str) -> str | None:
        row = self.conn.execute("SELECT output FROM ai_results WHERE lead_id = ? AND task = ?",
                                (lead_id, task)).fetchone()
        return row[0] if row else None

    def put_ai_result(self, lead_id: int, task: str, input_hash: str, run_id: int | None, output: str) -> None:
        self.conn.execute(
            "INSERT INTO ai_results (lead_id, task, input_hash, run_id, output, at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(lead_id, task) DO UPDATE SET input_hash = excluded.input_hash, run_id = excluded.run_id, "
            "output = excluded.output, at = excluded.at",
            (lead_id, task, input_hash, run_id, output, now()),
        )
        self.conn.commit()

    def ai_usage(self, since: str | None = None) -> list[dict]:
        sql = ("SELECT task, model, COUNT(*) AS runs, SUM(cost_usd) AS cost, SUM(input_tokens) AS input_tokens, "
               "SUM(output_tokens) AS output_tokens, SUM(cache_read_tokens) AS cache_read, SUM(web_calls) AS web_calls "
               "FROM ai_runs" + (" WHERE at >= ?" if since else "") + " GROUP BY task, model ORDER BY cost DESC")
        return [dict(r) for r in self.conn.execute(sql, (since,) if since else ())]

    def known_partners(self) -> list[str]:
        rows = self.conn.execute("SELECT notes FROM leads WHERE notes LIKE 'partner: %'")
        return [r[0][len("partner: "):] for r in rows]

    def known_projects(self) -> list[str]:
        """Project names already stored (from discover), so the agent can skip them."""
        rows = self.conn.execute("SELECT notes FROM leads WHERE notes LIKE 'project: %'")
        return [r[0][len("project: "):] for r in rows]

    # --- events / stats ----------------------------------------------------
    def add_event(self, lead_id: int | None, kind: str, detail: str = "") -> None:
        self.conn.execute(
            "INSERT INTO events (lead_id, at, kind, detail) VALUES (?, ?, ?, ?)", (lead_id, now(), kind, detail)
        )
        self.conn.commit()

    def stats(self) -> dict:
        q = self.conn.execute
        active = "discarded_at IS NULL"
        return {
            "total": q(f"SELECT COUNT(*) FROM leads WHERE {active}").fetchone()[0],
            "discarded": q("SELECT COUNT(*) FROM leads WHERE discarded_at IS NOT NULL").fetchone()[0],
            "by_tier": {r[0] or "unscored": r[1] for r in q(f"SELECT tier, COUNT(*) FROM leads WHERE {active} GROUP BY tier")},
            "by_stage": {r[0]: r[1] for r in q(f"SELECT stage, COUNT(*) FROM leads WHERE {active} GROUP BY stage")},
            "by_source": [
                {"source": r[0] or "unknown", "leads": r[1], "won": r[2]}
                for r in q(
                    "SELECT source, COUNT(*), SUM(stage = 'won') FROM leads GROUP BY source ORDER BY COUNT(*) DESC"
                )
            ],
            "opted_out": q("SELECT COUNT(*) FROM optout").fetchone()[0],
        }
