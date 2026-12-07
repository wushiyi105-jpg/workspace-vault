import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import domain


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False)


class StoreConflict(RuntimeError):
    pass


class Store:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("APP_DB", "data/app.db"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.secret_path = self.path.parent / "byok.key"
        self._init()

    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self):
        with self._conn() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, kind TEXT NOT NULL, payload TEXT NOT NULL, "
                "result TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
            )
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(records)")}
            if "version" not in cols:
                conn.execute("ALTER TABLE records ADD COLUMN version INTEGER NOT NULL DEFAULT 0")
            if "updated_at" not in cols:
                conn.execute("ALTER TABLE records ADD COLUMN updated_at TEXT NOT NULL DEFAULT ''")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY CHECK (id = 1), base_url TEXT NOT NULL DEFAULT '', "
                "model TEXT NOT NULL DEFAULT '', api_key_cipher TEXT NOT NULL DEFAULT '', max_output_tokens INTEGER NOT NULL DEFAULT 800, "
                "timeout_seconds INTEGER NOT NULL DEFAULT 20, budget_calls INTEGER NOT NULL DEFAULT 40, config_version INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL)"
            )
            conn.execute("INSERT OR IGNORE INTO settings (id, updated_at) VALUES (1, ?)", (now(),))
            conn.execute(
                "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, artifact_id TEXT NOT NULL, capability TEXT NOT NULL, "
                "status TEXT NOT NULL, requested_model TEXT, response_model TEXT, input_tokens INTEGER NOT NULL DEFAULT 0, "
                "output_tokens INTEGER NOT NULL DEFAULT 0, latency_ms INTEGER NOT NULL DEFAULT 0, detail TEXT NOT NULL, created_at TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS audit (id TEXT PRIMARY KEY, artifact_id TEXT, actor TEXT NOT NULL, action TEXT NOT NULL, "
                "detail TEXT NOT NULL, created_at TEXT NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS pending (id TEXT PRIMARY KEY, artifact_id TEXT NOT NULL, capability TEXT NOT NULL, "
                "actor TEXT NOT NULL, expected_version INTEGER NOT NULL, config_version INTEGER NOT NULL, status TEXT NOT NULL, "
                "created_at TEXT NOT NULL, finished_at TEXT)"
            )
        self._guard_public_records()

    def _guard_public_records(self):
        """把历史数据里“public 但未经 approved 审核”的记录隔离回 private，保留记录与历史。"""
        stamp = now()
        quarantined, backfilled = [], []
        with self._conn() as conn:
            rows = conn.execute("SELECT id, result FROM records WHERE json_extract(result, '$.visibility') = 'public'").fetchall()
            for row in rows:
                result = json.loads(row["result"])
                approval = (result.get("approval") or {}).get("status")
                if approval == "approved":
                    if not result.get("public_confirmed"):
                        result["public_confirmed"] = {"by": result.get("owner", ""), "at": stamp, "via": "migration-approved"}
                        conn.execute("UPDATE records SET result = ? WHERE id = ?", (_json(result), row["id"]))
                        backfilled.append(row["id"])
                    continue
                result["visibility"] = "private"
                result["access"] = domain.private_access(result.get("roles", {}))
                result["status"] = "quarantined"
                result["public_confirmed"] = None
                result["public_request"] = {
                    "requested": "public", "status": "pending_review", "by": result.get("actor", ""),
                    "at": stamp, "reason": "unreviewed_public_migrated",
                }
                result["quarantine"] = {"from": "public", "to": "private", "reason": "unreviewed_public", "at": stamp}
                result["summary"] = f"{result.get('project', '')}: {result.get('artifact', '')} / private"
                conn.execute("UPDATE records SET result = ?, updated_at = ? WHERE id = ?", (_json(result), stamp, row["id"]))
                quarantined.append(row["id"])
            for rid in quarantined:
                conn.execute(
                    "INSERT INTO audit (id, artifact_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (uuid.uuid4().hex[:12], rid, "system", "artifact.quarantine_public", _json({"reason": "unreviewed_public", "to": "private"}), stamp),
                )
            for rid in backfilled:
                conn.execute(
                    "INSERT INTO audit (id, artifact_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (uuid.uuid4().hex[:12], rid, "system", "artifact.public_gate_backfill", _json({"reason": "approved_public_without_confirm_flag"}), stamp),
                )
        return {"quarantined": quarantined, "backfilled": backfilled}

    def save(self, kind, payload, result):
        rid = uuid.uuid4().hex[:12]
        stamp = now()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO records (id, kind, payload, result, version, created_at, updated_at) VALUES (?, ?, ?, ?, 0, ?, ?)",
                (rid, kind, _json(payload), _json(result), stamp, stamp),
            )
        return self.get(rid)

    def update_result(self, rid, result, expected_version=None):
        with self._conn() as conn:
            if expected_version is None:
                cur = conn.execute("UPDATE records SET result = ?, version = version + 1, updated_at = ? WHERE id = ?", (_json(result), now(), rid))
            else:
                cur = conn.execute(
                    "UPDATE records SET result = ?, version = version + 1, updated_at = ? WHERE id = ? AND version = ?",
                    (_json(result), now(), rid, int(expected_version)),
                )
            if cur.rowcount != 1:
                raise StoreConflict("记录版本已变化，请刷新后重试")
        return self.get(rid)

    def get(self, rid):
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM records WHERE id = ?", (rid,)).fetchone()
        return self._row(row) if row else None

    def list(self, kind=None):
        with self._conn() as conn:
            if kind:
                rows = conn.execute("SELECT * FROM records WHERE kind = ? ORDER BY created_at DESC", (kind,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM records ORDER BY created_at DESC").fetchall()
        return [self._row(row) for row in rows]

    @staticmethod
    def _row(row):
        return {
            "id": row["id"], "kind": row["kind"], "payload": json.loads(row["payload"]),
            "result": json.loads(row["result"]), "version": int(row["version"]),
            "created_at": row["created_at"], "updated_at": row["updated_at"] or row["created_at"],
        }

    def settings(self):
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
        return dict(row) if row else {}

    def save_settings(self, values):
        with self._conn() as conn:
            conn.execute(
                "UPDATE settings SET base_url = ?, model = ?, api_key_cipher = ?, max_output_tokens = ?, timeout_seconds = ?, "
                "budget_calls = ?, config_version = config_version + 1, updated_at = ? WHERE id = 1",
                (
                    values.get("base_url", ""), values.get("model", ""), values.get("api_key_cipher", ""),
                    int(values.get("max_output_tokens", 800)), int(values.get("timeout_seconds", 20)),
                    int(values.get("budget_calls", 40)), now(),
                ),
            )
        return self.settings()

    def add_run(self, artifact_id, capability, status, detail, requested_model="", response_model="", input_tokens=0, output_tokens=0, latency_ms=0):
        rid = uuid.uuid4().hex[:12]
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO runs (id, artifact_id, capability, status, requested_model, response_model, input_tokens, output_tokens, latency_ms, detail, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (rid, artifact_id, capability, status, requested_model, response_model, input_tokens, output_tokens, latency_ms, _json(detail), now()),
            )
        return rid

    def list_runs(self, artifact_id=None):
        with self._conn() as conn:
            if artifact_id:
                rows = conn.execute("SELECT * FROM runs WHERE artifact_id = ? ORDER BY created_at DESC", (artifact_id,)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM runs ORDER BY created_at DESC").fetchall()
        return [dict(row) for row in rows]

    def audit(self, actor, action, artifact_id=None, detail=None):
        with self._conn() as conn:
            conn.execute("INSERT INTO audit (id, artifact_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?, ?)", (uuid.uuid4().hex[:12], artifact_id, actor, action, _json(detail or {}), now()))

    def list_audit(self, limit=80):
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM audit ORDER BY created_at DESC LIMIT ?", (int(limit),)).fetchall()
        return [{**dict(row), "detail": json.loads(row["detail"])} for row in rows]

    def create_pending(self, artifact_id, capability, actor, expected_version, config_version):
        token = uuid.uuid4().hex
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO pending (id, artifact_id, capability, actor, expected_version, config_version, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 'preview', ?)",
                (token, artifact_id, capability, actor, int(expected_version), int(config_version), now()),
            )
        return token

    def get_pending(self, token):
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM pending WHERE id = ?", (token,)).fetchone()
        return dict(row) if row else None

    def cancel_pending(self, token):
        with self._conn() as conn:
            cur = conn.execute("UPDATE pending SET status = 'cancelled', finished_at = ? WHERE id = ? AND status = 'preview'", (now(), token))
        return cur.rowcount == 1

    def finish_pending(self, token, record_result, run, pending_status="done"):
        with self._conn() as conn:
            pending = conn.execute("SELECT * FROM pending WHERE id = ?", (token,)).fetchone()
            if not pending or pending["status"] != "preview":
                raise StoreConflict("确认令牌已使用或已失效")
            cur = conn.execute(
                "UPDATE records SET result = ?, version = version + 1, updated_at = ? WHERE id = ? AND version = ?",
                (_json(record_result), now(), pending["artifact_id"], pending["expected_version"]),
            )
            if cur.rowcount != 1:
                raise StoreConflict("记录版本已变化，确认已取消")
            conn.execute(
                "INSERT INTO runs (id, artifact_id, capability, status, requested_model, response_model, input_tokens, output_tokens, latency_ms, detail, created_at) "
                "VALUES (?, ?, ?, 'success', ?, ?, ?, ?, ?, ?, ?)",
                (
                    uuid.uuid4().hex[:12], pending["artifact_id"], pending["capability"], run.get("requested_model", ""),
                    run.get("response_model", ""), int(run.get("input_tokens", 0)), int(run.get("output_tokens", 0)),
                    int(run.get("latency_ms", 0)), _json(run.get("detail", {})), now(),
                ),
            )
            conn.execute("UPDATE pending SET status = ?, finished_at = ? WHERE id = ?", (pending_status, now(), token))
        return self.get(pending["artifact_id"])

    def fail_pending(self, token, detail):
        with self._conn() as conn:
            row = conn.execute("SELECT artifact_id FROM pending WHERE id = ?", (token,)).fetchone()
            if row:
                conn.execute("INSERT INTO runs (id, artifact_id, capability, status, detail, created_at) SELECT ?, ?, capability, 'failed', ?, ? FROM pending WHERE id = ?", (uuid.uuid4().hex[:12], row["artifact_id"], _json(detail), now(), token))
                conn.execute("UPDATE pending SET status = 'failed', finished_at = ? WHERE id = ?", (now(), token))

    def stats(self):
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
            shared = conn.execute("SELECT COUNT(*) FROM records WHERE json_extract(result, '$.visibility') = 'public'").fetchone()[0]
            approved = conn.execute("SELECT COUNT(*) FROM records WHERE json_extract(result, '$.approval.status') = 'approved'").fetchone()[0]
            runs = conn.execute("SELECT COUNT(*) FROM runs WHERE status = 'success'").fetchone()[0]
            quarantined = conn.execute("SELECT COUNT(*) FROM records WHERE json_extract(result, '$.status') = 'quarantined'").fetchone()[0]
        return {"artifacts": total, "public": shared, "approved": approved, "model_runs": runs, "quarantined": quarantined}
