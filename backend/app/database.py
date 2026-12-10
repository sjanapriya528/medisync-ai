"""SQLite database connection, schema, constraints, triggers, and transaction helpers."""

from contextlib import contextmanager
import sqlite3
from typing import Iterator

SCHEMA_SQL = """
-- 1. Healthcare Facilities
CREATE TABLE IF NOT EXISTS facilities (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    facility_type TEXT NOT NULL CHECK (facility_type IN ('hospital', 'clinic', 'depot')),
    region TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    has_cold_chain INTEGER NOT NULL DEFAULT 1 CHECK (has_cold_chain IN (0, 1)),
    lead_time_days INTEGER NOT NULL CHECK (lead_time_days >= 1)
);

-- 2. Medicine Catalog
CREATE TABLE IF NOT EXISTS medicines (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    generic_name TEXT NOT NULL,
    category TEXT NOT NULL,
    unit TEXT NOT NULL,
    criticality TEXT NOT NULL CHECK (criticality IN ('V', 'E', 'N')),
    requires_cold_chain INTEGER NOT NULL DEFAULT 0 CHECK (requires_cold_chain IN (0, 1)),
    unit_cost_usd REAL NOT NULL CHECK (unit_cost_usd >= 0),
    shelf_life_days INTEGER NOT NULL CHECK (shelf_life_days > 0)
);

-- 3. Batch-Level Inventory (each batch belongs to exactly ONE facility)
CREATE TABLE IF NOT EXISTS inventory_batches (
    id TEXT PRIMARY KEY,
    facility_id TEXT NOT NULL REFERENCES facilities(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    lot_number TEXT NOT NULL,
    quantity_on_hand INTEGER NOT NULL CHECK (quantity_on_hand >= 0),
    reserved_quantity INTEGER NOT NULL DEFAULT 0 CHECK (reserved_quantity >= 0 AND reserved_quantity <= quantity_on_hand),
    received_date TEXT NOT NULL,
    expiry_date TEXT NOT NULL,
    origin_batch_id TEXT REFERENCES inventory_batches(id),
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_batches_fac_med_exp
ON inventory_batches(facility_id, medicine_id, expiry_date);

-- 4. Daily Consumption History
-- Row present with units_consumed = 0 -> Actual zero consumption
-- Absent date row -> Missing/unreported record (never auto-filled as 0)
CREATE TABLE IF NOT EXISTS consumption_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    facility_id TEXT NOT NULL REFERENCES facilities(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    consumption_date TEXT NOT NULL,
    units_consumed INTEGER NOT NULL CHECK (units_consumed >= 0),
    UNIQUE (facility_id, medicine_id, consumption_date)
);
CREATE INDEX IF NOT EXISTS idx_consumption_fac_med_date
ON consumption_history(facility_id, medicine_id, consumption_date);

-- 5. Append-Only Facility Inventory Movement Ledger
CREATE TABLE IF NOT EXISTS inventory_movements (
    id TEXT PRIMARY KEY,
    facility_id TEXT NOT NULL REFERENCES facilities(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    batch_id TEXT NOT NULL REFERENCES inventory_batches(id),
    movement_type TEXT NOT NULL CHECK (
        movement_type IN (
            'receipt', 'consumption', 'adjustment',
            'transfer_out', 'transfer_in',
            'return_receipt', 'return_quarantine',
            'quarantine_release', 'quarantine_disposal'
        )
    ),
    quantity_delta INTEGER NOT NULL,
    balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
    reference_id TEXT,
    reason TEXT NOT NULL,
    actor TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS prevent_movements_update
BEFORE UPDATE ON inventory_movements
BEGIN
    SELECT RAISE(ABORT, 'inventory_movements is append-only; updates are prohibited');
END;
CREATE TRIGGER IF NOT EXISTS prevent_movements_delete
BEFORE DELETE ON inventory_movements
BEGIN
    SELECT RAISE(ABORT, 'inventory_movements is append-only; deletes are prohibited');
END;

-- 6. Redistribution Orders (Unified physical_location & custody_state vocabulary)
CREATE TABLE IF NOT EXISTS redistribution_orders (
    id TEXT PRIMARY KEY,
    source_facility_id TEXT NOT NULL REFERENCES facilities(id),
    target_facility_id TEXT NOT NULL REFERENCES facilities(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    source_batch_id TEXT NOT NULL REFERENCES inventory_batches(id),
    destination_batch_id TEXT REFERENCES inventory_batches(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    distance_km REAL NOT NULL,
    estimated_transit_days REAL NOT NULL,
    estimated_savings_usd REAL NOT NULL,
    is_manual_override INTEGER NOT NULL DEFAULT 0 CHECK (is_manual_override IN (0, 1)),
    donor_min_protected_qty INTEGER CHECK (donor_min_protected_qty >= 0),
    override_reason TEXT,
    excess_evidence_note TEXT,
    proposed_by TEXT NOT NULL,
    approved_by TEXT,
    status TEXT NOT NULL CHECK (
        status IN (
            'proposed', 'approved', 'in_transit', 'completed',
            'rejected', 'cancelled', 'failed_delivery',
            'return_in_transit', 'returned_to_origin'
        )
    ),
    physical_location TEXT NOT NULL DEFAULT 'donor_facility' CHECK (
        physical_location IN (
            'donor_facility',
            'in_transit_outbound',
            'recipient_facility',
            'carrier_hold_failed_delivery',
            'in_transit_return',
            'donor_returned_inspected',
            'donor_quarantine'
        )
    ),
    inspection_passed INTEGER CHECK (inspection_passed IN (0, 1)),
    inspection_note TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (
        is_manual_override = 0
        OR (
            donor_min_protected_qty IS NOT NULL
            AND donor_min_protected_qty >= 0
            AND override_reason IS NOT NULL
            AND length(trim(override_reason)) > 0
            AND excess_evidence_note IS NOT NULL
            AND length(trim(excess_evidence_note)) > 0
        )
    )
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_unique_active_manual_proposal
ON redistribution_orders (source_facility_id, target_facility_id, medicine_id, source_batch_id)
WHERE is_manual_override = 1
  AND status IN ('proposed', 'approved', 'in_transit', 'failed_delivery', 'return_in_transit');

-- 7. Append-Only Off-Site Custody Events (1:1 aligned custody_state)
CREATE TABLE IF NOT EXISTS custody_events (
    id TEXT PRIMARY KEY,
    transfer_id TEXT NOT NULL REFERENCES redistribution_orders(id),
    batch_id TEXT NOT NULL REFERENCES inventory_batches(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    custody_state TEXT NOT NULL CHECK (
        custody_state IN (
            'in_transit_outbound',
            'carrier_hold_failed_delivery',
            'in_transit_return',
            'recipient_facility',
            'donor_returned_inspected',
            'donor_quarantine'
        )
    ),
    physical_location TEXT NOT NULL,
    responsible_custodian TEXT NOT NULL,
    event_notes TEXT NOT NULL,
    actor TEXT NOT NULL,
    event_timestamp TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS prevent_custody_update
BEFORE UPDATE ON custody_events
BEGIN
    SELECT RAISE(ABORT, 'custody_events is append-only; updates are prohibited');
END;
CREATE TRIGGER IF NOT EXISTS prevent_custody_delete
BEFORE DELETE ON custody_events
BEGIN
    SELECT RAISE(ABORT, 'custody_events is append-only; deletes are prohibited');
END;

-- 8. Quarantined Inventory
CREATE TABLE IF NOT EXISTS quarantined_inventory (
    id TEXT PRIMARY KEY,
    facility_id TEXT NOT NULL REFERENCES facilities(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    batch_id TEXT NOT NULL REFERENCES inventory_batches(id),
    lot_number TEXT NOT NULL,
    expiry_date TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    quarantine_location TEXT NOT NULL,
    reason TEXT NOT NULL,
    source_transfer_id TEXT REFERENCES redistribution_orders(id),
    status TEXT NOT NULL CHECK (status IN ('quarantined', 'released', 'disposed')),
    resolution_note TEXT,
    disposal_method TEXT,
    resolved_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (
        status != 'disposed'
        OR (
            disposal_method IS NOT NULL AND length(trim(disposal_method)) > 0
            AND resolution_note IS NOT NULL AND length(trim(resolution_note)) > 0
            AND resolved_by IS NOT NULL AND length(trim(resolved_by)) > 0
        )
    ),
    CHECK (
        status != 'released'
        OR (
            resolution_note IS NOT NULL AND length(trim(resolution_note)) > 0
            AND resolved_by IS NOT NULL AND length(trim(resolved_by)) > 0
        )
    )
);

-- 9. Append-Only Quarantine Audit Events + Event-Ordering Triggers
CREATE TABLE IF NOT EXISTS quarantine_events (
    id TEXT PRIMARY KEY,
    quarantine_id TEXT NOT NULL REFERENCES quarantined_inventory(id),
    event_type TEXT NOT NULL CHECK (event_type IN ('created', 'reinspected', 'released', 'disposed')),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    reason TEXT NOT NULL,
    actor TEXT NOT NULL,
    event_timestamp TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS prevent_quarantine_events_update
BEFORE UPDATE ON quarantine_events
BEGIN
    SELECT RAISE(ABORT, 'quarantine_events is append-only; updates are prohibited');
END;
CREATE TRIGGER IF NOT EXISTS prevent_quarantine_events_delete
BEFORE DELETE ON quarantine_events
BEGIN
    SELECT RAISE(ABORT, 'quarantine_events is append-only; deletes are prohibited');
END;
CREATE TRIGGER IF NOT EXISTS validate_quarantine_event_insert
BEFORE INSERT ON quarantine_events
BEGIN
    SELECT RAISE(ABORT, 'quarantine_events already has a created event for this lot')
    WHERE NEW.event_type = 'created'
      AND EXISTS (
          SELECT 1 FROM quarantine_events
          WHERE quarantine_id = NEW.quarantine_id AND event_type = 'created'
      );
    SELECT RAISE(ABORT, 'quarantine_events requires a created event first')
    WHERE NEW.event_type IN ('reinspected', 'released', 'disposed')
      AND NOT EXISTS (
          SELECT 1 FROM quarantine_events
          WHERE quarantine_id = NEW.quarantine_id AND event_type = 'created'
      );
    SELECT RAISE(ABORT, 'quarantine_events cannot append after terminal released/disposed state')
    WHERE EXISTS (
        SELECT 1 FROM quarantine_events
        WHERE quarantine_id = NEW.quarantine_id AND event_type IN ('released', 'disposed')
    );
END;

-- 10. Procurement Orders
CREATE TABLE IF NOT EXISTS procurement_orders (
    id TEXT PRIMARY KEY,
    facility_id TEXT NOT NULL REFERENCES facilities(id),
    medicine_id TEXT NOT NULL REFERENCES medicines(id),
    recommended_qty INTEGER NOT NULL CHECK (recommended_qty > 0),
    estimated_cost_usd REAL NOT NULL,
    urgency TEXT NOT NULL CHECK (urgency IN ('critical', 'high', 'normal')),
    status TEXT NOT NULL CHECK (status IN ('draft', 'approved', 'ordered', 'received', 'cancelled')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 11. Scoped Idempotency Keys
CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    actor TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    response_status INTEGER NOT NULL,
    response_body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (idempotency_key, endpoint, actor)
);
"""


def get_connection(db_path: str) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys and WAL enabled."""
    conn = sqlite3.connect(
        db_path,
        timeout=30.0,
        isolation_level=None,
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    if db_path != ":memory:":
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Initialize all tables, indexes, constraints, and triggers."""
    conn.executescript(SCHEMA_SQL)


@contextmanager
def begin_immediate(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Execute a block inside an atomic BEGIN IMMEDIATE SQLite transaction."""
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
