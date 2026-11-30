#!/usr/bin/env python3
"""One shared memory store that every provider and linked worktree reads.

The store lives at `<main worktree>/.workspace-memory/memory.sqlite3`, found
through `git rev-parse --git-common-dir`, so every linked worktree reaches the
same file. Only `init` creates it; any other command on a missing or foreign
store fails with MEMORY_UNAVAILABLE instead of starting a second one.

Memory is never Task status, QA result, approval or acceptance. Revisions are
append-only: eligibility decides what a default read returns, never what is
kept. The linked SQLite (3.45.1 when adopted) predates the WAL-reset fix, so
the store uses the rollback journal.

Source digests are compared in the caller's worktree, so a linked worktree on
another branch may see a record as source-changed. The store records its main
worktree path; after that worktree moves, reads fail with MEMORY_UNAVAILABLE
and the bodies stay in the file until an owner re-homes it by hand.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
MiB = 1024 * 1024
# Proposed initial values (SPEC-0158); the owner may change a value, never the
# accounting: every revision and conflict counts toward its tier.
TIER_QUOTA = {"short-term": 64 * MiB, "long-term": 128 * MiB, "domain": 256 * MiB}
DOMAIN_QUOTA = 64 * MiB
MAX_PAYLOAD = 256 * 1024
MAX_DB_BYTES = 1024 * MiB
STORAGE_TARGET = 4096 * MiB  # observed only; no filesystem quota enforces it
MAX_RUNTIME_FILES = 8
TIER_FIELDS = {
    "short-term": ("task_ref", "context"),
    "long-term": ("claim", "reason"),
    "domain": ("domain_id", "symptom", "cause", "resolution"),
}
ELIGIBILITY = ("candidate", "current", "needs-review", "superseded", "withdrawn")
SENSITIVITY = ("public", "internal")
# Task state and verdicts have one owner, the Task; memory must not copy them.
TASK_STATE_FIELDS = ("status", "result", "acceptance", "approval", "verdict")
STORE_DIR = ".workspace-memory"
DB_NAME = "memory.sqlite3"
BACKUP_NAME = "memory.backup.sqlite3"

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
CREATE TABLE memory(
  memory_id TEXT PRIMARY KEY, tier TEXT NOT NULL, domain_id TEXT,
  revision INTEGER NOT NULL) STRICT;
CREATE TABLE revision(
  memory_id TEXT NOT NULL, revision INTEGER NOT NULL, envelope TEXT NOT NULL,
  payload_bytes INTEGER NOT NULL, idempotency_key TEXT UNIQUE,
  PRIMARY KEY(memory_id, revision)) STRICT;
CREATE TABLE conflict(
  id INTEGER PRIMARY KEY, memory_id TEXT NOT NULL,
  expected_revision INTEGER NOT NULL, current_revision INTEGER NOT NULL,
  envelope TEXT NOT NULL, payload_bytes INTEGER NOT NULL,
  idempotency_key TEXT UNIQUE) STRICT;
CREATE TABLE usage(scope TEXT PRIMARY KEY, bytes INTEGER NOT NULL) STRICT;
"""


class StoreError(Exception):
    def __init__(self, code: str, detail: str, **data: object) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.data = data


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False
    )
    if result.returncode:
        raise StoreError("MEMORY_UNAVAILABLE", f"not a Git worktree: {cwd}")
    return result.stdout.strip()


def main_root(cwd: Path) -> Path:
    common = Path(_git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    if common.name != ".git":
        raise StoreError("MEMORY_UNAVAILABLE", f"no main worktree for {common}")
    return common.parent


def store_path(cwd: Path) -> Path:
    return main_root(cwd) / STORE_DIR / DB_NAME


def _connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.execute("PRAGMA journal_mode=DELETE")
    page_size = db.execute("PRAGMA page_size").fetchone()[0]
    db.execute(f"PRAGMA max_page_count={MAX_DB_BYTES // page_size}")
    return db


def _open(cwd: Path) -> tuple[sqlite3.Connection, str]:
    path = store_path(cwd)
    if not path.is_file():
        raise StoreError("MEMORY_UNAVAILABLE", f"no shared store at {path}")
    db = None
    try:
        db = _connect(path)
        meta = dict(db.execute("SELECT key, value FROM meta"))
        workspace_id = meta["workspace_id"]
    except (sqlite3.Error, KeyError) as error:
        if db is not None:
            db.close()
        raise StoreError("MEMORY_UNAVAILABLE", f"unreadable store: {error}") from error
    if meta.get("root") != str(path.parents[1]):
        db.close()
        raise StoreError("MEMORY_UNAVAILABLE", f"store at {path} belongs elsewhere")
    return db, workspace_id


def init_store(cwd: Path, workspace_id: str) -> dict:
    path = store_path(cwd)
    path.parent.mkdir(exist_ok=True)
    if path.exists():
        raise StoreError("MEMORY_EXISTS", f"store already exists at {path}")
    db = _connect(path)
    with db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO meta VALUES (?, ?)",
            [
                ("workspace_id", workspace_id),
                ("root", str(path.parents[1])),
                ("schema_version", str(SCHEMA_VERSION)),
            ],
        )
    db.close()
    return {"workspace_id": workspace_id, "path": str(path)}


def _digest(root: Path, relative: str) -> str | None:
    try:
        return hashlib.sha256((root / relative).read_bytes()).hexdigest()
    except OSError:
        return None


def _with_source_status(root: Path, text: str) -> dict:
    """Mark a stored envelope current, changed or unavailable against its sources."""
    envelope = json.loads(text)
    digests = [_digest(root, ref["path"]) for ref in envelope["source_refs"]]
    if None in digests:
        envelope["source_status"] = "unavailable"
    elif digests == [ref["sha256"] for ref in envelope["source_refs"]]:
        envelope["source_status"] = "current"
    else:
        envelope["source_status"] = "changed"
    return envelope


def _validate(tier: str, body: dict, eligibility: str, sensitivity: str) -> None:
    if tier not in TIER_FIELDS:
        raise StoreError("MEMORY_SCHEMA", f"unknown tier {tier!r}")
    if not isinstance(body, dict):
        raise StoreError("MEMORY_SCHEMA", "body must be a JSON object")
    missing = [f for f in TIER_FIELDS[tier] if not isinstance(body.get(f), str)]
    if missing:
        raise StoreError("MEMORY_SCHEMA", f"{tier} body lacks text fields {missing}")
    copied = sorted(set(body) & set(TASK_STATE_FIELDS))
    if copied:
        raise StoreError("MEMORY_SCHEMA", f"Task state belongs to the Task: {copied}")
    if eligibility not in ELIGIBILITY or sensitivity not in SENSITIVITY:
        raise StoreError("MEMORY_SCHEMA", "unknown eligibility or sensitivity")


def _usage(db: sqlite3.Connection, scope: str) -> int:
    row = db.execute("SELECT bytes FROM usage WHERE scope = ?", (scope,)).fetchone()
    return row[0] if row else 0


def _fits(db: sqlite3.Connection, tier: str, domain: str | None, size: int) -> bool:
    if _usage(db, f"tier:{tier}") + size > TIER_QUOTA[tier]:
        return False
    return not domain or _usage(db, f"domain:{domain}") + size <= DOMAIN_QUOTA


def _charge(db: sqlite3.Connection, tier: str, domain: str | None, size: int) -> None:
    for scope in [f"tier:{tier}"] + ([f"domain:{domain}"] if domain else []):
        db.execute(
            "INSERT INTO usage VALUES (?, ?) "
            "ON CONFLICT(scope) DO UPDATE SET bytes = bytes + excluded.bytes",
            (scope, size),
        )


def put(
    cwd: Path,
    *,
    memory_id: str,
    tier: str,
    owner: str,
    body: dict,
    sources: list[str],
    expected_revision: int,
    eligibility: str = "candidate",
    sensitivity: str = "internal",
    idempotency_key: str | None = None,
) -> dict:
    """Write one revision, or a conflict row, in one transaction."""
    _validate(tier, body, eligibility, sensitivity)
    worktree = Path(_git(cwd, "rev-parse", "--show-toplevel"))
    source_refs = [{"path": s, "sha256": _digest(worktree, s)} for s in sources]
    if any(ref["sha256"] is None for ref in source_refs):
        raise StoreError("MEMORY_SCHEMA", "every source must be a readable file")
    domain = body.get("domain_id") if tier == "domain" else None
    db, workspace_id = _open(cwd)
    try:
        db.execute("BEGIN IMMEDIATE")
        if idempotency_key:
            done = db.execute(
                "SELECT memory_id, revision FROM revision WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if done:
                db.execute("ROLLBACK")
                return {"memory_id": done[0], "revision": done[1], "replayed": True}
            lost = db.execute(
                "SELECT expected_revision, current_revision FROM conflict"
                " WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if lost:
                raise StoreError(
                    "MEMORY_CONFLICT",
                    "this write was already stored as a conflict",
                    stored=True,
                    replayed=True,
                    expected_revision=lost[0],
                    current_revision=lost[1],
                )
        row = db.execute(
            "SELECT tier, revision FROM memory WHERE memory_id = ?", (memory_id,)
        ).fetchone()
        if row and row[0] != tier:
            raise StoreError("MEMORY_SCHEMA", "a memory keeps its tier")
        current = row[1] if row else 0
        envelope = {
            "schema_version": SCHEMA_VERSION,
            "workspace_id": workspace_id,
            "memory_id": memory_id,
            "tier": tier,
            "revision": current + 1,
            "owner": owner,
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source_refs": source_refs,
            "eligibility": eligibility,
            "sensitivity": sensitivity,
            "body": body,
        }
        payload = json.dumps(envelope, sort_keys=True, ensure_ascii=False)
        size = len(payload.encode("utf-8"))
        if size > MAX_PAYLOAD:
            raise StoreError(
                "MEMORY_PAYLOAD_TOO_LARGE", f"{size} > {MAX_PAYLOAD} bytes"
            )
        fits = _fits(db, tier, domain, size)
        if expected_revision != current:
            if fits:
                db.execute(
                    "INSERT INTO conflict(memory_id, expected_revision,"
                    " current_revision, envelope, payload_bytes, idempotency_key)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        memory_id,
                        expected_revision,
                        current,
                        payload,
                        size,
                        idempotency_key,
                    ),
                )
                _charge(db, tier, domain, size)
                db.execute("COMMIT")
            raise StoreError(
                "MEMORY_CONFLICT",
                "expected revision is stale",
                stored=fits,
                expected_revision=expected_revision,
                current_revision=current,
            )
        if not fits:
            raise StoreError("MEMORY_CAPACITY_EXCEEDED", f"{tier} quota reached")
        db.execute(
            "INSERT INTO revision VALUES (?, ?, ?, ?, ?)",
            (memory_id, current + 1, payload, size, idempotency_key),
        )
        db.execute(
            "INSERT INTO memory VALUES (?, ?, ?, ?) ON CONFLICT(memory_id)"
            " DO UPDATE SET revision = excluded.revision",
            (memory_id, tier, domain, current + 1),
        )
        _charge(db, tier, domain, size)
        db.execute("COMMIT")
        return {"memory_id": memory_id, "revision": current + 1, "bytes": size}
    except sqlite3.OperationalError as error:
        text = str(error)
        code = (
            "MEMORY_BUSY"
            if "locked" in text
            else "MEMORY_STORAGE_FULL"
            if "full" in text
            else "MEMORY_STORAGE"
        )
        raise StoreError(code, str(error)) from error
    finally:
        if db.in_transaction:
            db.execute("ROLLBACK")
        db.close()


def read(cwd: Path, memory_id: str | None = None, history: bool = False) -> dict:
    """Return current eligible memories, or every revision marked as history."""
    db, workspace_id = _open(cwd)
    worktree = Path(_git(cwd, "rev-parse", "--show-toplevel"))
    # Static SQL: `:id IS NULL` selects every memory when no id is given.
    args = {"id": memory_id}
    try:
        if history:
            rows = db.execute(
                "SELECT envelope FROM revision WHERE :id IS NULL OR memory_id = :id"
                " ORDER BY memory_id, revision",
                args,
            ).fetchall()
            conflicts = db.execute(
                "SELECT envelope FROM conflict WHERE :id IS NULL OR memory_id = :id"
                " ORDER BY id",
                args,
            ).fetchall()
            return {
                "workspace_id": workspace_id,
                "history": True,
                "memories": [_with_source_status(worktree, r[0]) for r in rows],
                "conflicts": [_with_source_status(worktree, c[0]) for c in conflicts],
            }
        rows = db.execute(
            "SELECT r.envelope FROM revision r JOIN memory m"
            " ON m.memory_id = r.memory_id AND m.revision = r.revision"
            " WHERE :id IS NULL OR m.memory_id = :id ORDER BY r.memory_id",
            args,
        ).fetchall()
    finally:
        db.close()
    current, excluded = [], []
    for (text,) in rows:
        envelope = json.loads(text)
        reason = None
        if envelope["eligibility"] != "current":
            reason = envelope["eligibility"]
        elif any(
            _digest(worktree, ref["path"]) != ref["sha256"]
            for ref in envelope["source_refs"]
        ):
            reason = "source-changed"
        if reason:
            excluded.append({"memory_id": envelope["memory_id"], "reason": reason})
        else:
            current.append(envelope)
    return {"workspace_id": workspace_id, "memories": current, "excluded": excluded}


def _verify_backup(path: Path, expected: int) -> None:
    with sqlite3.connect(path) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("backup integrity check failed")
        if db.execute("SELECT count(*) FROM revision").fetchone()[0] != expected:
            raise sqlite3.DatabaseError("backup lost a revision")


def backup(cwd: Path) -> dict:
    """Refresh the one fixed backup; on any failure keep the previous one."""
    db, workspace_id = _open(cwd)
    target = store_path(cwd).with_name(BACKUP_NAME)
    temporary = target.with_name(BACKUP_NAME + ".tmp")
    try:
        expected = db.execute("SELECT count(*) FROM revision").fetchone()[0]
        temporary.unlink(missing_ok=True)
        copy = sqlite3.connect(temporary)
        try:
            db.backup(copy)
        finally:
            copy.close()
        _verify_backup(temporary, expected)
        os.replace(temporary, target)
    except (OSError, sqlite3.Error) as error:
        temporary.unlink(missing_ok=True)
        raise StoreError("MEMORY_BACKUP_FAILED", str(error)) from error
    finally:
        db.close()
    return {"workspace_id": workspace_id, "backup": str(target), "revisions": expected}


def usage(cwd: Path) -> dict:
    db, workspace_id = _open(cwd)
    try:
        rows = dict(db.execute("SELECT scope, bytes FROM usage"))
    finally:
        db.close()
    files = [p for p in store_path(cwd).parent.iterdir() if p.is_file()]
    physical = sum(p.stat().st_size for p in files)
    return {
        "workspace_id": workspace_id,
        "logical": {tier: rows.get(f"tier:{tier}", 0) for tier in TIER_QUOTA},
        "quota": TIER_QUOTA,
        "physical_bytes": physical,
        "physical_target": STORAGE_TARGET,
        "physical_limit_enforced": False,
        "runtime_files": len(files),
    }


def _cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init").add_argument("--workspace-id", required=True)
    write = commands.add_parser("put")
    write.add_argument("--memory-id", required=True)
    write.add_argument("--tier", required=True, choices=TIER_FIELDS)
    write.add_argument("--owner", required=True)
    write.add_argument("--body-json", required=True)
    write.add_argument("--source", action="append", default=[])
    write.add_argument("--expected-revision", type=int, required=True)
    write.add_argument("--eligibility", default="candidate", choices=ELIGIBILITY)
    write.add_argument("--sensitivity", default="internal", choices=SENSITIVITY)
    write.add_argument("--idempotency-key")
    query = commands.add_parser("read")
    query.add_argument("--memory-id")
    query.add_argument("--history", action="store_true")
    commands.add_parser("backup")
    commands.add_parser("usage")
    args = parser.parse_args(argv)
    cwd = Path.cwd()
    try:
        if args.command == "init":
            result = init_store(cwd, args.workspace_id)
        elif args.command == "put":
            result = put(
                cwd,
                memory_id=args.memory_id,
                tier=args.tier,
                owner=args.owner,
                body=json.loads(args.body_json),
                sources=args.source,
                expected_revision=args.expected_revision,
                eligibility=args.eligibility,
                sensitivity=args.sensitivity,
                idempotency_key=args.idempotency_key,
            )
        elif args.command == "read":
            result = read(cwd, args.memory_id, args.history)
        else:
            result = backup(cwd) if args.command == "backup" else usage(cwd)
    except StoreError as error:
        print(json.dumps({"code": error.code, "error": str(error), **error.data}))
        return 1
    except (ValueError, AttributeError, TypeError) as error:
        print(json.dumps({"code": "MEMORY_SCHEMA", "error": str(error)}))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
