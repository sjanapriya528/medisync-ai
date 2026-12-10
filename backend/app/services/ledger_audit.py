"""Audit, state-transition maps, ID generation, and scoped idempotency helpers."""

from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from typing import Any
import uuid

from fastapi import HTTPException, status

ALLOWED_TRANSFER_TRANSITIONS: dict[str, set[str]] = {
    "proposed": {"approved", "rejected"},
    "approved": {"cancelled", "in_transit"},
    "in_transit": {"completed", "failed_delivery"},
    "failed_delivery": {"return_in_transit"},
    "return_in_transit": {"returned_to_origin"},
    "completed": set(),
    "rejected": set(),
    "cancelled": set(),
    "returned_to_origin": set(),
}

ALLOWED_PO_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"approved", "cancelled"},
    "approved": {"ordered", "cancelled"},
    "ordered": {"received", "cancelled"},
    "received": set(),
    "cancelled": set(),
}


def now_iso() -> str:
    """Return current UTC timestamp formatted in ISO-8601."""
    return datetime.now(timezone.utc).replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix: str) -> str:
    """Generate a short prefixed unique identifier."""
    return f"{prefix}-{uuid.uuid4().hex[:10].upper()}"


def hash_payload(payload: dict[str, Any]) -> str:
    """Compute canonical SHA-256 hash for request payload verification."""
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_idempotency(
    conn: sqlite3.Connection,
    idempotency_key: str | None,
    endpoint: str,
    actor: str,
    request_hash: str,
) -> dict[str, Any] | None:
    """Return cached response if (idempotency_key, endpoint, actor) matches, or raise 409 on hash mismatch."""
    if not idempotency_key:
        return None
    row = conn.execute(
        """
        SELECT request_hash, response_status, response_body
        FROM idempotency_keys
        WHERE idempotency_key = ? AND endpoint = ? AND actor = ?
        """,
        (idempotency_key, endpoint, actor),
    ).fetchone()
    if not row:
        return None
    if row["request_hash"] != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key reused with a different request payload.",
        )
    return json.loads(row["response_body"])


def save_idempotency(
    conn: sqlite3.Connection,
    idempotency_key: str | None,
    endpoint: str,
    actor: str,
    request_hash: str,
    response_status: int,
    response_obj: dict[str, Any],
    now_str: str,
) -> None:
    """Persist scoped idempotency response inside the active transaction."""
    if not idempotency_key:
        return
    conn.execute(
        """
        INSERT INTO idempotency_keys (
            idempotency_key, endpoint, actor, request_hash, response_status, response_body, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            idempotency_key,
            endpoint,
            actor,
            request_hash,
            response_status,
            json.dumps(response_obj),
            now_str,
        ),
    )
