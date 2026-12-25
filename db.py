"""Database connection lifecycle, schema initialization, migrations, and helpers."""
import os
import shutil
import sqlite3
from datetime import date, timedelta

from flask import current_app, flash, g, session
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

KNOWN_TRIGGER_ERRORS = {
    "Car already booked for those dates",
    "Car is due for service",
    "Car is waiting for damage repair",
}

ALLOWED_MIGRATION_COLUMNS = {
    ("customers", "email"): "ALTER TABLE customers ADD COLUMN email TEXT NOT NULL DEFAULT ''",
    ("customers", "notes"): "ALTER TABLE customers ADD COLUMN notes TEXT NOT NULL DEFAULT ''",
    ("vehicles", "image"): "ALTER TABLE vehicles ADD COLUMN image TEXT NOT NULL DEFAULT ''",
    ("users", "active"): "ALTER TABLE users ADD COLUMN active INTEGER NOT NULL DEFAULT 1",
    ("vehicles", "repair"): "ALTER TABLE vehicles ADD COLUMN repair TEXT NOT NULL DEFAULT ''",
}


def get_db() -> sqlite3.Connection:
    """Return the per-request SQLite connection with foreign keys and busy timeout enabled."""
    if "db" not in g:
        conn = sqlite3.connect(current_app.config["DB"], timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        g.db = conn
    return g.db


def close_db(_exc=None) -> None:
    """Close the SQLite connection at the end of the request context."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query_all(sql: str, *args) -> list[sqlite3.Row]:
    """Execute a parameterised SELECT query and return all rows."""
    return get_db().execute(sql, args).fetchall()


def record_audit(action: str) -> None:
    """Write an immutable audit entry for the currently authenticated user."""
    conn = get_db()
    with conn:
        conn.execute("INSERT INTO audit(user, action) VALUES(?, ?)", (session.get("user"), action))


def save_write(sql: str, args: tuple | list, success_message: str, immediate: bool = False) -> bool:
    """Execute a parameterised write safely, flashing a user-friendly status message."""
    conn = get_db()
    try:
        if immediate:
            conn.isolation_level = None
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(sql, args)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
            finally:
                conn.isolation_level = ""
        else:
            with conn:
                conn.execute(sql, args)
        record_audit(success_message)
        flash(success_message)
        return True
    except sqlite3.IntegrityError as exc:
        message = str(exc)
        flash(message if message in KNOWN_TRIGGER_ERRORS else "Not saved: check for duplicates or invalid values")
        return False


def get_branches() -> list[str]:
    """Return sorted list of distinct branch names present in the fleet."""
    return [row[0] for row in query_all("SELECT DISTINCT branch FROM vehicles ORDER BY branch")]


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    if table_name not in {"customers", "vehicles", "users", "bookings", "returns", "maintenance", "audit"}:
        raise ValueError(f"Unsupported table: {table_name}")
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def migrate() -> None:
    """Idempotently upgrade an older database schema without losing existing rows."""
    conn = get_db()
    missing_profile_cols = [
        pair for pair in (("customers", "email"), ("customers", "notes"), ("vehicles", "image"))
        if pair[1] not in _table_columns(conn, pair[0])
    ]
    if missing_profile_cols:
        if conn.execute("SELECT COUNT(*) FROM bookings").fetchone()[0]:
            shutil.copy(current_app.config["DB"], current_app.config["DB"] + ".pre-upgrade")
        for pair in missing_profile_cols:
            conn.execute(ALLOWED_MIGRATION_COLUMNS[pair])

    conn.execute(
        """CREATE TABLE IF NOT EXISTS returns(
            booking_id INTEGER PRIMARY KEY REFERENCES bookings(id),
            returned_on TEXT NOT NULL,
            mileage INTEGER NOT NULL CHECK(mileage >= 0),
            fuel TEXT NOT NULL CHECK(fuel IN ('Full', '3/4', '1/2', '1/4', 'Empty')),
            condition TEXT NOT NULL CHECK(condition IN ('safe', 'damaged')),
            notes TEXT NOT NULL,
            late_fee REAL NOT NULL CHECK(late_fee >= 0),
            staff TEXT NOT NULL
        )"""
    )

    if "active" not in _table_columns(conn, "users"):
        conn.execute(ALLOWED_MIGRATION_COLUMNS[("users", "active")])

    if "repair" not in _table_columns(conn, "vehicles"):
        conn.execute(ALLOWED_MIGRATION_COLUMNS[("vehicles", "repair")])
        conn.execute(
            """UPDATE vehicles SET repair = COALESCE((
                SELECT CASE r.condition WHEN 'damaged' THEN r.notes ELSE '' END
                FROM returns r
                JOIN bookings b ON b.id = r.booking_id
                WHERE b.vehicle_id = vehicles.id
                ORDER BY r.returned_on DESC, r.rowid DESC
                LIMIT 1
            ), '')"""
        )

    conn.execute(
        """CREATE TRIGGER IF NOT EXISTS damage_block BEFORE INSERT ON bookings
        WHEN NEW.status = 'booked' AND EXISTS (
            SELECT 1 FROM vehicles WHERE id = NEW.vehicle_id AND repair != ''
        )
        BEGIN SELECT RAISE(ABORT, 'Car is waiting for damage repair'); END"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bookings_vehicle_status_dates ON bookings(vehicle_id, status, start, finish)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_bookings_customer ON bookings(customer_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_vehicles_branch ON vehicles(branch)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_maintenance_vehicle ON maintenance(vehicle_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_at ON audit(at DESC)")
    conn.commit()


def init_db() -> None:
    """Create tables, triggers, indexes, and minimal fictitious starter records."""
    from security import encrypt_pii

    conn = get_db()
    with open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8") as handle:
        conn.executescript(handle.read())
    migrate()

    starter_users = (
        ("manager", "manager123", "manager", None),
        ("staff", "staff123", "staff", "Dubai Marina"),
        ("sharjah_staff", "sharjah123", "staff", "Sharjah"),
    )
    for username, password, role, branch in starter_users:
        conn.execute(
            "INSERT INTO users(username, password, role, branch) VALUES(?, ?, ?, ?)",
            (username, generate_password_hash(password), role, branch),
        )

    future_service = (date.today() + timedelta(days=180)).isoformat()
    starter_vehicles = (
        ("D-1001", "Toyota Yaris", "Dubai Marina", 120, 20000, 30000, future_service),
        ("D-1002", "Nissan Patrol", "Deira", 450, 50000, 60000, future_service),
        ("S-2001", "Kia Sportage", "Sharjah", 220, 40000, 40000, future_service),
    )
    for vehicle in starter_vehicles:
        conn.execute(
            "INSERT INTO vehicles(plate, model, branch, daily_rate, mileage, service_km, service_date) "
            "VALUES(?, ?, ?, ?, ?, ?, ?)",
            vehicle,
        )

    conn.execute(
        "INSERT INTO customers(name, phone, id_no, licence_no) VALUES(?, ?, ?, ?)",
        ("Test Customer", "0500000000", encrypt_pii("TEST-ID-1"), encrypt_pii("TEST-LIC-1")),
    )
    conn.commit()
