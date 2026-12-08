from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class KatStore:
    """SQLite-backed state store for repositories, drafts, audit logs, and tips."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    full_name TEXT PRIMARY KEY,
                    owner TEXT NOT NULL,
                    name TEXT NOT NULL,
                    score INTEGER NOT NULL DEFAULT 0,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo_full_name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    pr_url TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tips (
                    tip_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'usd',
                    repo_full_name TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'succeeded',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )

    def upsert_repository(
        self,
        full_name: str,
        owner: str,
        name: str,
        score: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = _utc_now()
        meta_json = json.dumps(metadata or {})
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO repositories (full_name, owner, name, score, metadata_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(full_name) DO UPDATE SET
                    owner = excluded.owner,
                    name = excluded.name,
                    score = excluded.score,
                    metadata_json = excluded.metadata_json,
                    updated_at = excluded.updated_at
                """,
                (full_name, owner, name, score, meta_json, now),
            )

    def get_repository(self, full_name: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM repositories WHERE full_name = ?",
                (full_name,),
            ).fetchone()
        return self._row_to_repo(row) if row else None

    def list_repositories(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM repositories ORDER BY full_name ASC"
            ).fetchall()
        return [self._row_to_repo(r) for r in rows]

    def create_draft(
        self,
        repo_full_name: str,
        kind: str,
        title: str,
        body: str,
        status: str = "pending",
    ) -> int:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO drafts (repo_full_name, kind, title, body, status, pr_url, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, '', ?, ?)
                """,
                (repo_full_name, kind, title, body, status, now, now),
            )
            return int(cur.lastrowid)

    def get_draft(self, draft_id: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM drafts WHERE id = ?",
                (draft_id,),
            ).fetchone()
        return dict(row) if row else None

    def list_drafts(
        self,
        repo_full_name: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if repo_full_name is not None:
            clauses.append("repo_full_name = ?")
            params.append(repo_full_name)
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM drafts {where} ORDER BY id DESC",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def update_draft_status(
        self,
        draft_id: int,
        status: str,
        pr_url: str | None = None,
    ) -> bool:
        now = _utc_now()
        with self._connect() as conn:
            if pr_url is not None:
                cur = conn.execute(
                    "UPDATE drafts SET status = ?, pr_url = ?, updated_at = ? WHERE id = ?",
                    (status, pr_url, now, draft_id),
                )
            else:
                cur = conn.execute(
                    "UPDATE drafts SET status = ?, updated_at = ? WHERE id = ?",
                    (status, now, draft_id),
                )
            return cur.rowcount > 0

    def append_audit(
        self,
        action: str,
        target: str,
        details: dict[str, Any] | None = None,
    ) -> int:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_log (action, target, details_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (action, target, json.dumps(details or {}), now),
            )
            return int(cur.lastrowid)

    def list_audit_log(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["details"] = json.loads(item.pop("details_json", "{}"))
            result.append(item)
        return result

    def upsert_tip(
        self,
        tip_id: str,
        source: str,
        amount_cents: int,
        currency: str = "usd",
        repo_full_name: str = "",
        status: str = "succeeded",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tips (tip_id, source, amount_cents, currency, repo_full_name, status, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tip_id) DO UPDATE SET
                    source = excluded.source,
                    amount_cents = excluded.amount_cents,
                    currency = excluded.currency,
                    repo_full_name = excluded.repo_full_name,
                    status = excluded.status,
                    metadata_json = excluded.metadata_json
                """,
                (
                    tip_id,
                    source,
                    amount_cents,
                    currency,
                    repo_full_name,
                    status,
                    json.dumps(metadata or {}),
                    now,
                ),
            )

    def list_tips(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM tips ORDER BY created_at DESC"
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["metadata"] = json.loads(item.pop("metadata_json", "{}"))
            result.append(item)
        return result

    @staticmethod
    def _row_to_repo(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json", "{}"))
        return item
